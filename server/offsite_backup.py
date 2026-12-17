#!/usr/bin/env python3
"""了科小站异地备份接入点脚本（仅标准库）。

设计目标：
- 默认安全：未显式配置异地目标时拒绝执行；默认/--check/--dry-run 绝不联网、
  不上传、不调用外部命令、不修改或删除任何文件。
- 只读校验：选择本地最新的 YYYY-MM-DD.db 备份，检查文件/目录权限、size、mtime、
  SHA-256，并以 SQLite 只读 URI 执行 PRAGMA integrity_check；列出将同步的文件、
  元数据与计划命令，供主人审查后再决定是否正式接入。
- 预留后端：通过配置文件中的命令模板（shlex 拆分、shell=False、参数列表执行）
  对接 rclone / restic / rsync / ossutil / coscli 等外部命令；仅显式 --execute
  且配置完整时才真正调用外部命令。凭据不写入配置文件，只引用外部 0600 文件路径，
  脚本不打印其内容。
- 本轮不配置任何真实目标，不执行上传；测试不得触网。
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import os
import re
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

# 与 backup.py 同目录；直接运行脚本或测试注入 sys.path 后可导入
from backup import default_backup_dir, integrity_check, list_backups

DEFAULT_CONFIG_PATH = Path("/etc/ustl-helper-offsite-backup.conf")
EXAMPLE_CONFIG_NAME = "offsite-backup.example.conf"
DEFAULT_TIMEOUT = 900

ALLOWED_BACKENDS = ("rclone", "restic", "rsync", "ossutil", "coscli", "custom")
ALLOWED_KEYS = (
    "OFFSITE_BACKEND",
    "OFFSITE_TARGET",
    "OFFSITE_COMMAND",
    "OFFSITE_ENV_FILE",
    "OFFSITE_TIMEOUT",
)
PLACEHOLDERS = ("backup_file", "backup_name", "target", "sha256", "size")
PLACEHOLDER_RE = re.compile(r"\{([^{}]*)\}")
SHELL_OPERATOR_TOKENS = {";", "&&", "||", "|", ">", ">>", "<", "2>", "&"}
PLACEHOLDER_MARKERS = ("CHANGE_ME", "REPLACE_ME", "TODO", "YOUR_")
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class ConfigError(RuntimeError):
    """配置缺失、非法或含占位符/凭据。"""


class CheckError(RuntimeError):
    """本地备份或凭据文件只读检查失败。"""


class ExecuteError(RuntimeError):
    """显式 --execute 时外部命令调用失败。"""


@dataclasses.dataclass(frozen=True)
class OffsiteConfig:
    path: Path
    backend: str
    target: str
    command_template: str
    env_file: Path | None
    timeout: int


def resolve_config_path(cli_path: Path | None) -> Path:
    """配置路径优先级：--config > USTL_OFFSITE_CONFIG > 生产默认值。"""
    if cli_path is not None:
        return Path(cli_path).expanduser()
    if value := os.getenv("USTL_OFFSITE_CONFIG"):
        return Path(value).expanduser()
    return DEFAULT_CONFIG_PATH


def _strip_optional_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _looks_like_placeholder(value: str) -> bool:
    upper = value.upper()
    if any(marker in upper for marker in PLACEHOLDER_MARKERS):
        return True
    if "<" in value or ">" in value:
        return True
    return False


def _reject_embedded_userinfo(value: str, label: str) -> None:
    """拒绝在目标 URL 中内嵌 username:password@，避免凭据进入配置/输出。"""
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/\s]*@", value):
        raise ConfigError(
            f"{label} 不得内嵌用户名/密码等凭据；请把凭据放入 OFFSITE_ENV_FILE 指向的 0600 文件"
        )


def _validate_target(target: str) -> str:
    if not target:
        raise ConfigError(
            "未显式配置异地备份目标：请在配置文件中填写 OFFSITE_TARGET；"
            "未配置前拒绝执行（不联网、不上传）"
        )
    if _looks_like_placeholder(target):
        raise ConfigError(
            "OFFSITE_TARGET 仍是示例占位符；请由主人填写真实目标后再启用"
        )
    if any(ch.isspace() for ch in target) or "\x00" in target:
        raise ConfigError("OFFSITE_TARGET 不能包含空白或 NUL 字符")
    if "{" in target or "}" in target:
        raise ConfigError("OFFSITE_TARGET 不能包含花括号占位符")
    _reject_embedded_userinfo(target, "OFFSITE_TARGET")
    return target


def _validate_command_template(template: str) -> list[str]:
    if not template.strip():
        raise ConfigError("未配置 OFFSITE_COMMAND 命令模板；未配置前拒绝执行")
    if any(ch in template for ch in ("\x00", "\n", "\r", "`")):
        raise ConfigError("OFFSITE_COMMAND 不能包含 NUL、换行或反引号")
    _reject_embedded_userinfo(template, "OFFSITE_COMMAND")
    try:
        tokens = shlex.split(template)
    except ValueError as exc:
        raise ConfigError(f"OFFSITE_COMMAND 引号不匹配: {exc}") from exc
    if not tokens:
        raise ConfigError("OFFSITE_COMMAND 为空")
    if "{" in tokens[0] or "}" in tokens[0]:
        raise ConfigError("OFFSITE_COMMAND 第一个参数必须是可执行文件名，不能是占位符")

    found: set[str] = set()
    for token in tokens:
        if token in SHELL_OPERATOR_TOKENS or "$(" in token:
            raise ConfigError(
                "命令模板不经过 shell，请使用参数列表形式（不支持管道/重定向/命令替换）: "
                f"{token!r}"
            )
        pieces = PLACEHOLDER_RE.split(token)
        # split 结果中偶数位是字面量，奇数位是花括号内的占位符名
        for index, piece in enumerate(pieces):
            if index % 2 == 0:
                if "{" in piece or "}" in piece:
                    raise ConfigError(f"命令模板存在未闭合或非法花括号: {token!r}")
            else:
                if piece not in PLACEHOLDERS:
                    raise ConfigError(
                        f"不支持的占位符 {{{piece}}}；仅支持 "
                        + ", ".join("{" + name + "}" for name in PLACEHOLDERS)
                    )
                found.add(piece)

    if "backup_file" not in found:
        raise ConfigError("OFFSITE_COMMAND 必须包含占位符 {backup_file}")
    if "target" not in found:
        raise ConfigError("OFFSITE_COMMAND 必须包含占位符 {target}")
    return tokens


def load_config(path: Path) -> OffsiteConfig:
    """解析 KEY=VALUE 配置文件；不执行任何 shell，不读取凭据文件内容。"""
    if path.is_symlink():
        raise ConfigError(f"配置文件不能是符号链接: {path}")
    if not path.exists():
        raise ConfigError(
            f"未配置异地备份目标：找不到配置文件 {path}。本脚本默认拒绝执行，"
            "不会联网或上传。请主人参考 server/offsite-backup.example.conf "
            "创建配置文件（权限 0600）并显式填写 OFFSITE_TARGET 与命令模板。"
        )
    if not path.is_file():
        raise ConfigError(f"配置文件不是普通文件: {path}")
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件状态 {path}: {exc}") from exc
    if mode & 0o077:
        raise ConfigError(
            f"配置文件权限过宽: {path} 为 {mode:04o}，要求 0600 或更严格"
        )
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"无法读取配置文件 {path}: {exc}") from exc

    values: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ConfigError(f"配置文件第 {lineno} 行格式错误（应为 KEY=VALUE）")
        key, value = line.split("=", 1)
        key = key.strip().upper()
        value = _strip_optional_quotes(value.strip())
        if key not in ALLOWED_KEYS:
            if any(word in key for word in ("SECRET", "TOKEN", "PASSWORD", "KEY", "CREDENTIAL")):
                raise ConfigError(
                    f"配置文件不得写入凭据（发现键 {key}）；请把凭据放入 "
                    "OFFSITE_ENV_FILE 指向的 0600 文件，不要提交到仓库"
                )
            raise ConfigError(
                f"未知配置项 {key}（第 {lineno} 行）；支持: "
                + ", ".join(ALLOWED_KEYS)
            )
        if key in values:
            raise ConfigError(f"配置项重复: {key}（第 {lineno} 行）")
        values[key] = value

    backend = values.get("OFFSITE_BACKEND", "").strip().lower()
    if not backend:
        raise ConfigError("缺少 OFFSITE_BACKEND（可选: " + ", ".join(ALLOWED_BACKENDS) + "）")
    if backend not in ALLOWED_BACKENDS:
        raise ConfigError(
            f"不支持的 OFFSITE_BACKEND: {backend!r}；可选: " + ", ".join(ALLOWED_BACKENDS)
        )

    target = _validate_target(values.get("OFFSITE_TARGET", "").strip())
    command_template = values.get("OFFSITE_COMMAND", "").strip()
    _validate_command_template(command_template)

    env_file: Path | None = None
    if raw_env := values.get("OFFSITE_ENV_FILE", "").strip():
        candidate = Path(raw_env).expanduser()
        if not candidate.is_absolute():
            raise ConfigError("OFFSITE_ENV_FILE 必须使用绝对路径（建议 /etc/ 下 0600 文件）")
        env_file = candidate

    timeout = DEFAULT_TIMEOUT
    if raw_timeout := values.get("OFFSITE_TIMEOUT", "").strip():
        try:
            timeout = int(raw_timeout)
        except ValueError as exc:
            raise ConfigError(f"OFFSITE_TIMEOUT 不是整数: {raw_timeout!r}") from exc
        if timeout < 1 or timeout > 86400:
            raise ConfigError(f"OFFSITE_TIMEOUT 必须在 1..86400 秒之间: {timeout}")

    return OffsiteConfig(
        path=path,
        backend=backend,
        target=target,
        command_template=command_template,
        env_file=env_file,
        timeout=timeout,
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_env_file(env_file: Path | None) -> tuple[Path, str] | None:
    """只检查凭据文件元数据与权限，不读取、不打印内容。"""
    if env_file is None:
        return None
    if env_file.is_symlink():
        raise CheckError(f"凭据文件不能是符号链接: {env_file}")
    if not env_file.is_file():
        raise CheckError(f"凭据文件不存在或不是普通文件: {env_file}")
    try:
        st = env_file.stat()
    except OSError as exc:
        raise CheckError(f"无法读取凭据文件状态 {env_file}: {exc}") from exc
    mode = stat.S_IMODE(st.st_mode)
    if mode & 0o077:
        raise CheckError(
            f"凭据文件权限过宽: {env_file} 为 {mode:04o}，要求 0600 或更严格"
        )
    if not os.access(env_file, os.R_OK):
        raise CheckError(f"当前用户无法读取凭据文件: {env_file}（未读取其内容）")
    return env_file, f"{mode:04o}"


def load_env_file(env_file: Path | None) -> dict[str, str]:
    """仅 --execute 时读取凭据/环境变量文件；内容不写入日志或输出。"""
    if env_file is None:
        return {}
    check_env_file(env_file)
    try:
        text = env_file.read_text(encoding="utf-8")
    except OSError as exc:
        raise ExecuteError(f"无法读取凭据文件 {env_file}: {exc}") from exc
    env: dict[str, str] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ExecuteError(f"凭据文件第 {lineno} 行格式错误（应为 KEY=VALUE）")
        key, value = line.split("=", 1)
        key = key.strip()
        if not ENV_NAME_RE.fullmatch(key):
            raise ExecuteError(f"凭据文件第 {lineno} 行变量名非法")
        env[key] = _strip_optional_quotes(value.strip())
    return env


def select_backup(
    backup_file: Path | None, backup_dir: Path | None
) -> tuple[Path, Path, list[Path]]:
    """返回选中的备份、备份目录与目录内有效日期备份列表。"""
    folder = Path(backup_dir) if backup_dir is not None else default_backup_dir()
    available = list_backups(folder)
    if backup_file is not None:
        chosen = Path(backup_file)
        if chosen.is_symlink():
            raise CheckError(f"备份文件不能是符号链接: {chosen}")
        if not chosen.is_file():
            raise CheckError(f"备份文件不存在或不是普通文件: {chosen}")
        return chosen, folder, available
    if not available:
        raise CheckError(f"备份目录中没有 YYYY-MM-DD.db 格式的备份: {folder}")
    return available[-1], folder, available


def inspect_backup(path: Path, backup_dir: Path) -> dict:
    """只读检查备份文件：权限、size、mtime、SHA-256、PRAGMA integrity_check。"""
    if path.is_symlink():
        raise CheckError(f"备份文件不能是符号链接: {path}")
    if not path.is_file():
        raise CheckError(f"备份文件不存在或不是普通文件: {path}")
    try:
        st = path.stat()
    except OSError as exc:
        raise CheckError(f"无法读取备份文件状态 {path}: {exc}") from exc
    mode = stat.S_IMODE(st.st_mode)
    if mode & 0o077:
        raise CheckError(
            f"备份文件权限过宽: {path} 为 {mode:04o}，要求 0600 或更严格"
        )
    if st.st_size <= 0:
        raise CheckError(f"备份文件为空: {path}")

    dir_warning = None
    dir_mode = None
    try:
        dir_st = backup_dir.stat()
        if not stat.S_ISDIR(dir_st.st_mode):
            dir_warning = f"备份目录不是目录: {backup_dir}"
        else:
            dir_mode = stat.S_IMODE(dir_st.st_mode)
            if dir_mode & 0o077:
                dir_warning = (
                    f"备份目录权限较宽: {backup_dir} 为 {dir_mode:04o}，建议 0700"
                )
    except OSError as exc:
        dir_warning = f"无法读取备份目录状态 {backup_dir}: {exc}"

    try:
        sha256 = _sha256(path)
    except OSError as exc:
        raise CheckError(f"计算备份 SHA-256 失败 {path}: {exc}") from exc

    errors = integrity_check(path)
    if errors != ["ok"]:
        detail = "; ".join(errors[:5])
        raise CheckError(f"备份完整性校验失败: {detail}")

    try:
        st_after = path.stat()
    except OSError as exc:
        raise CheckError(f"只读检查后无法读取备份文件状态 {path}: {exc}") from exc
    if (
        st_after.st_size,
        st_after.st_mtime_ns,
        st_after.st_ino,
    ) != (st.st_size, st.st_mtime_ns, st.st_ino):
        raise CheckError("备份文件在只读检查过程中发生变化")

    mtime = dt.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")
    return {
        "path": path,
        "name": path.name,
        "size": st.st_size,
        "mtime": mtime,
        "mtime_epoch": st.st_mtime,
        "mode": f"{mode:04o}",
        "sha256": sha256,
        "integrity": "ok",
        "dir": backup_dir,
        "dir_mode": f"{dir_mode:04o}" if dir_mode is not None else None,
        "dir_warning": dir_warning,
    }


def render_command(config: OffsiteConfig, backup: dict) -> list[str]:
    """把命令模板渲染为参数列表（shell=False），不执行。"""
    substitutions = {
        "backup_file": str(Path(backup["path"]).resolve()),
        "backup_name": backup["name"],
        "target": config.target,
        "sha256": backup["sha256"],
        "size": str(backup["size"]),
    }
    argv: list[str] = []
    for token in shlex.split(config.command_template):
        rendered = token
        for name, value in substitutions.items():
            rendered = rendered.replace("{" + name + "}", value)
        argv.append(rendered)
    if not argv or not argv[0]:
        raise ConfigError("OFFSITE_COMMAND 渲染后缺少可执行文件名")
    if any(not arg or "\x00" in arg for arg in argv):
        raise ConfigError("OFFSITE_COMMAND 渲染后包含空参数或 NUL 字符")
    return argv


def run_check(
    config_path: Path | None = None,
    backup_file: Path | None = None,
    backup_dir: Path | None = None,
    *,
    out=None,
) -> dict:
    """只读检查模式：不联网、不调用外部命令、不修改或删除文件。"""
    if out is None:
        out = sys.stdout

    def emit(line: str) -> None:
        print(line, file=out)

    cfg = load_config(resolve_config_path(config_path))
    emit("[offsite] 模式: check/dry-run（只读；不联网；不调用外部命令）")
    emit(f"[offsite] 配置: {cfg.path}（后端={cfg.backend}，目标={cfg.target}）")

    chosen, folder, available = select_backup(backup_file, backup_dir)
    info = inspect_backup(chosen, folder)
    env_info = check_env_file(cfg.env_file)
    argv = render_command(cfg, info)
    executable = shutil.which(argv[0])

    emit(f"[offsite] 备份: {chosen}")
    emit(f"  size: {info['size']} 字节")
    emit(f"  mtime: {info['mtime']}")
    emit(f"  mode: {info['mode']}")
    emit(f"  sha256: {info['sha256']}")
    emit(f"  integrity_check: {info['integrity']}（只读打开）")
    if info["dir_mode"]:
        emit(f"  备份目录权限: {info['dir_mode']}")
    emit(
        f"[offsite] 将同步的文件: {info['name']}"
        f"（目录内有效日期备份 {len(available)} 份，仅选中最新一份，不删除本地备份）"
    )
    emit(f"[offsite] 计划命令（未执行）: {shlex.join(argv)}")
    if executable:
        emit(f"[offsite] 可执行文件: {argv[0]} -> {executable}")
    else:
        emit(
            f"[offsite] 可执行文件: {argv[0]} 未在 PATH 中找到"
            "（--check 仅提示；--execute 会失败）"
        )
    if env_info is not None:
        env_path, env_mode = env_info
        emit(f"[offsite] 凭据文件: {env_path}（权限 {env_mode}，不读取不打印内容）")
    else:
        emit("[offsite] 凭据文件: 未配置 OFFSITE_ENV_FILE（后端若需要凭据，请在正式接入前配置）")
    if info["dir_warning"]:
        emit(f"[offsite] 警告: {info['dir_warning']}")
    emit("[offsite] 检查通过：备份完整可读；未上传；未修改或删除任何文件")

    return {
        "mode": "check",
        "config": cfg,
        "backup": info,
        "available_count": len(available),
        "argv": argv,
        "executable": executable,
        "env_file": env_info,
    }


def run_execute(
    config_path: Path | None = None,
    backup_file: Path | None = None,
    backup_dir: Path | None = None,
    *,
    out=None,
) -> dict:
    """显式 --execute：仅在此路径调用外部上传命令（shell=False）。"""
    if out is None:
        out = sys.stdout

    def emit(line: str) -> None:
        print(line, file=out)

    cfg = load_config(resolve_config_path(config_path))
    chosen, folder, available = select_backup(backup_file, backup_dir)
    info = inspect_backup(chosen, folder)
    argv = render_command(cfg, info)
    executable = shutil.which(argv[0])
    if not executable:
        raise ExecuteError(
            f"找不到外部命令可执行文件: {argv[0]}（请先安装对应后端 CLI 或修正模板）"
        )
    extra_env = load_env_file(cfg.env_file)
    emit(f"[offsite] 模式: execute（已显式指定，将调用外部命令）")
    emit(f"[offsite] 配置: {cfg.path}（后端={cfg.backend}，目标={cfg.target}）")
    emit(
        f"[offsite] 备份: {chosen}（{info['size']} 字节，"
        f"mode {info['mode']}，sha256 {info['sha256']}，integrity_check=ok）"
    )
    emit(f"[offsite] 执行命令: {shlex.join(argv)}")
    if cfg.env_file is not None:
        emit(
            f"[offsite] 凭据文件: {cfg.env_file}（权限 0600，"
            f"注入 {len(extra_env)} 个环境变量，内容不打印）"
        )
    env = os.environ.copy()
    env.update(extra_env)
    try:
        completed = subprocess.run(
            argv,
            env=env,
            shell=False,
            check=False,
            timeout=cfg.timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExecuteError(f"调用外部命令失败: {type(exc).__name__}: {exc}") from exc
    if completed.returncode != 0:
        raise ExecuteError(f"外部备份命令失败，退出码 {completed.returncode}")
    emit(
        "[offsite] 外部命令执行完成；未删除本地备份。远端保留/对象锁由主人配置后端的策略决定。"
    )
    return {
        "mode": "execute",
        "config": cfg,
        "backup": info,
        "available_count": len(available),
        "argv": argv,
        "returncode": completed.returncode,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "了科小站异地备份接入点检查（默认只读、不联网、不上传；"
            "未配置目标时拒绝执行）"
        )
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--check",
        "--dry-run",
        dest="check",
        action="store_true",
        help="只读检查配置与本地最新备份并打印计划命令（默认模式）",
    )
    mode_group.add_argument(
        "--execute",
        action="store_true",
        help="显式调用配置的外部上传命令（仅配置完整时允许；本轮未启用）",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help=(
            f"配置文件路径（默认 {DEFAULT_CONFIG_PATH}，"
            "可用 USTL_OFFSITE_CONFIG 覆盖）"
        ),
    )
    parser.add_argument(
        "--backup",
        type=Path,
        default=None,
        help="指定要检查/同步的备份文件；省略时选择备份目录内最新合法日期备份",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="备份目录（默认 /var/backups/ustl-helper，可用 USTL_BACKUP_DIR 覆盖）",
    )
    args = parser.parse_args(argv)

    try:
        if args.execute:
            run_execute(
                config_path=args.config,
                backup_file=args.backup,
                backup_dir=args.backup_dir,
            )
        else:
            run_check(
                config_path=args.config,
                backup_file=args.backup,
                backup_dir=args.backup_dir,
            )
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2
    except (CheckError, ExecuteError, OSError, sqlite3.Error) as exc:
        prefix = "异地备份执行失败" if args.execute else "异地备份检查失败"
        print(f"{prefix}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
