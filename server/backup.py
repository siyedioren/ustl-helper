#!/usr/bin/env python3
"""每日 SQLite 备份。

默认行为与生产路径保持不变：把 /var/lib/ustl-helper/campus.db 备份到
/var/backups/ustl-helper/YYYY-MM-DD.db，保留最近 7 个日期备份。
本地演练和测试可用命令行参数或环境变量覆盖路径与保留数量。
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

DEFAULT_DB = Path("/var/lib/ustl-helper/campus.db")
DEFAULT_BACKUP_DIR = Path("/var/backups/ustl-helper")
DEFAULT_KEEP = 7
DEFAULT_MIN_FREE_BYTES = 1 << 30  # 额外预留 1 GiB

BACKUP_NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.db$")
TEMP_NAME_RE = re.compile(r"^\.\d{4}-\d{2}-\d{2}\.db\..*\.tmp(?:-journal|-wal|-shm)?$")
LOCK_NAME = ".backup.lock"
# 必需的核心表（与 server/app.py init() 对齐）；后续新增表（如 exams）不作必需项，以兼容旧备份
EXPECTED_TABLES = ("sessions", "records", "reports", "posts", "photos", "visits", "managers")


class BackupError(RuntimeError):
    """备份失败，调用方应保留已有备份并返回非零退出码。"""


def default_db_path() -> Path:
    """数据库路径：--db > USTL_DB > USTL_DATA/campus.db > 生产默认值。"""
    if value := os.getenv("USTL_DB"):
        return Path(value).expanduser()
    if value := os.getenv("USTL_DATA"):
        return Path(value).expanduser() / "campus.db"
    return DEFAULT_DB


def default_backup_dir() -> Path:
    """备份目录路径：--backup-dir > USTL_BACKUP_DIR > 生产默认值。"""
    if value := os.getenv("USTL_BACKUP_DIR"):
        return Path(value).expanduser()
    return DEFAULT_BACKUP_DIR


def default_keep() -> int:
    """保留份数：--keep > USTL_BACKUP_KEEP > 7。"""
    raw = os.getenv("USTL_BACKUP_KEEP")
    if raw is None or not raw.strip():
        return DEFAULT_KEEP
    try:
        keep = int(raw)
    except ValueError as exc:
        raise BackupError(f"USTL_BACKUP_KEEP 不是整数: {raw!r}") from exc
    if keep < 1:
        raise BackupError(f"保留份数必须 >= 1: {keep}")
    return keep


def is_backup_name(name: str) -> bool:
    """只接受真实存在的 ISO 日期文件名 YYYY-MM-DD.db。"""
    if not BACKUP_NAME_RE.fullmatch(name):
        return False
    try:
        dt.date.fromisoformat(name[:-3])
    except ValueError:
        return False
    return True


def list_backups(folder: Path) -> list[Path]:
    """按日期升序返回备份目录内的有效日期备份文件。"""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(
        (
            path
            for path in folder.iterdir()
            if path.is_file() and not path.is_symlink() and is_backup_name(path.name)
        ),
        key=lambda path: path.name,
    )


def _readonly_uri(path: Path) -> str:
    return Path(path).expanduser().resolve().as_uri() + "?mode=ro"


def integrity_check(path: Path) -> list[str]:
    """以只读方式运行 PRAGMA integrity_check，返回结果行列表。

    正常时返回 ["ok"]。无法打开或数据库损坏时返回错误信息，不抛出异常，
    便于备份脚本和恢复演练脚本以一致方式判断。
    """
    conn = None
    try:
        conn = sqlite3.connect(_readonly_uri(path), uri=True, timeout=30)
        rows = conn.execute("PRAGMA integrity_check").fetchall()
        return [str(row[0]) for row in rows]
    except (sqlite3.Error, OSError) as exc:
        return [f"{type(exc).__name__}: {exc}"]
    finally:
        if conn is not None:
            conn.close()


def _fsync_file(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _fsync_dir(path: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _remove_temp(path: Path | None) -> None:
    if path is None:
        return
    for candidate in (
        path,
        Path(str(path) + "-journal"),
        Path(str(path) + "-wal"),
        Path(str(path) + "-shm"),
    ):
        try:
            candidate.unlink()
        except OSError:
            pass


def _cleanup_stale_temp(folder: Path) -> None:
    """持有备份锁时清理上次异常退出遗留的临时文件。"""
    try:
        entries = list(folder.iterdir())
    except OSError:
        return
    for path in entries:
        if TEMP_NAME_RE.fullmatch(path.name) and path.is_file() and not path.is_symlink():
            try:
                path.unlink()
            except OSError:
                pass


def _prune_backups(folder: Path, keep: int, protect: Path | None = None) -> list[Path]:
    """按文件名日期保留最新 keep 份；绝不删除刚生成的 protect 备份。"""
    candidates = list_backups(folder)
    keep_set = set(candidates[-keep:])
    if protect is not None:
        keep_set.add(protect)
    removed: list[Path] = []
    for path in candidates:
        if path in keep_set:
            continue
        try:
            path.unlink()
        except OSError as exc:
            raise BackupError(f"清理旧备份失败 {path}: {exc}") from exc
        removed.append(path)
    return removed


def backup(
    db_path: Path | None = None,
    backup_dir: Path | None = None,
    keep: int | None = None,
    *,
    min_free_margin: int = DEFAULT_MIN_FREE_BYTES,
    today: dt.date | None = None,
) -> dict:
    """创建一份原子、已校验的 SQLite 备份并执行保留策略。

    任一步骤失败都会抛出 BackupError，临时文件被清理，已有备份（包括当天
    之前已成功的备份）保持不变。返回备份信息字典。
    """
    db_path = Path(db_path) if db_path is not None else DEFAULT_DB
    folder = Path(backup_dir) if backup_dir is not None else DEFAULT_BACKUP_DIR
    keep = default_keep() if keep is None else int(keep)
    day = today if today is not None else dt.date.today()
    if keep < 1:
        raise BackupError(f"保留份数必须 >= 1: {keep}")
    if min_free_margin < 0:
        raise BackupError(f"磁盘余量不能为负: {min_free_margin}")

    if not db_path.is_file():
        raise BackupError(f"数据库不存在或不是普通文件: {db_path}")

    target = folder / f"{day.isoformat()}.db"
    try:
        if db_path.resolve() == target.resolve():
            raise BackupError("备份目标不能覆盖源数据库")
    except OSError as exc:
        raise BackupError(f"无法解析数据库路径: {exc}") from exc

    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(folder, 0o700)
    except OSError as exc:
        raise BackupError(f"无法创建或设置备份目录 {folder}: {exc}") from exc

    lock_path = folder / LOCK_NAME
    try:
        lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise BackupError(f"无法打开备份锁 {lock_path}: {exc}") from exc

    try:
        try:
            os.chmod(lock_path, 0o600)
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupError("已有另一个备份进程在运行") from exc
        except OSError as exc:
            raise BackupError(f"无法锁定备份目录: {exc}") from exc

        _cleanup_stale_temp(folder)

        try:
            source_size = db_path.stat().st_size
            free = shutil.disk_usage(folder).free
        except OSError as exc:
            raise BackupError(f"无法读取数据库大小或备份分区空间: {exc}") from exc
        required = source_size + min_free_margin
        if free < required:
            raise BackupError(
                f"备份分区空间不足: 需要至少 {required} 字节"
                f"（源库 {source_size} + 余量 {min_free_margin}），可用 {free}"
            )

        try:
            temp_fd, temp_name = tempfile.mkstemp(
                prefix=f".{day.isoformat()}.db.", suffix=".tmp", dir=folder
            )
            os.close(temp_fd)
        except OSError as exc:
            raise BackupError(f"无法创建临时备份文件: {exc}") from exc
        temp_path = Path(temp_name)

        published = False
        try:
            os.chmod(temp_path, 0o600)
            src = None
            dest = None
            try:
                src = sqlite3.connect(_readonly_uri(db_path), uri=True, timeout=30)
                dest = sqlite3.connect(str(temp_path), timeout=30)
                src.backup(dest)
                # 归一化为单文件回滚日志模式，避免备份依赖 -wal/-shm 伴随文件
                mode_row = dest.execute("PRAGMA journal_mode=DELETE").fetchone()
                if mode_row is not None and str(mode_row[0]).lower() != "delete":
                    raise BackupError(f"无法设置备份日志模式: {mode_row[0]}")
                tables = {
                    row[0]
                    for row in dest.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                missing = [table for table in EXPECTED_TABLES if table not in tables]
                if missing:
                    raise BackupError("源数据库缺少预期数据表: " + ", ".join(missing))
            except sqlite3.Error as exc:
                raise BackupError(f"SQLite 备份失败: {exc}") from exc
            finally:
                if dest is not None:
                    dest.close()
                if src is not None:
                    src.close()

            _fsync_file(temp_path)
            errors = integrity_check(temp_path)
            if errors != ["ok"]:
                detail = "; ".join(errors[:5])
                raise BackupError(f"备份完整性校验失败: {detail}")
            os.chmod(temp_path, 0o600)

            # 原子替换：失败时旧备份仍完整保留
            os.replace(temp_path, target)
            published = True
            temp_path = None
            _fsync_dir(folder)
        finally:
            if not published:
                _remove_temp(temp_path)

        removed = _prune_backups(folder, keep, protect=target)
    finally:
        os.close(lock_fd)

    return {
        "target": target,
        "source": db_path,
        "size": target.stat().st_size,
        "keep": keep,
        "removed": removed,
        "integrity": "ok",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="备份 USTL 校园数据库（原子写入并校验）")
    parser.add_argument("--db", type=Path, default=None, help="源 SQLite 数据库路径")
    parser.add_argument("--backup-dir", type=Path, default=None, help="备份输出目录")
    parser.add_argument("--keep", type=int, default=None, help="保留最近多少个日期备份")
    parser.add_argument(
        "--min-free-bytes",
        type=int,
        default=DEFAULT_MIN_FREE_BYTES,
        help="备份分区除源库大小外要求的最小可用空间（字节）",
    )
    args = parser.parse_args(argv)

    os.umask(0o077)
    try:
        result = backup(
            db_path=args.db if args.db is not None else default_db_path(),
            backup_dir=args.backup_dir if args.backup_dir is not None else default_backup_dir(),
            keep=args.keep if args.keep is not None else default_keep(),
            min_free_margin=args.min_free_bytes,
        )
    except (BackupError, OSError, sqlite3.Error) as exc:
        print(f"备份失败: {exc}", file=sys.stderr)
        return 1

    print(
        f"备份完成: {result['target']} "
        f"({result['size']} 字节，integrity_check=ok，保留 {result['keep']} 份)"
    )
    if result["removed"]:
        print("已清理旧备份: " + ", ".join(path.name for path in result["removed"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
