#!/usr/bin/env python3
"""SQLite 备份完整性校验与恢复演练（只读备份，只在临时目录写入）。

流程：选择备份 -> 只读执行 PRAGMA integrity_check -> 统计表与行数 ->
复制到临时目录模拟恢复 -> 打开副本校验并做可写探测（回滚）-> 清理临时目录。
绝不覆盖 /var/lib/ustl-helper 或 /var/backups 等正式路径。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

# 与 backup.py 同目录；直接运行脚本时脚本目录在 sys.path 首位
from backup import (
    EXPECTED_TABLES,
    BackupError,
    default_backup_dir,
    integrity_check,
    list_backups,
)

DEFAULT_DB = Path("/var/lib/ustl-helper/campus.db")
PROTECTED_DIRS = (
    Path("/var/lib/ustl-helper"),
    Path("/var/backups"),
    Path("/opt/ustl-helper"),
)


class DrillError(RuntimeError):
    """恢复演练失败。"""


def _readonly_uri(path: Path) -> str:
    return Path(path).resolve().as_uri() + "?mode=ro"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_under(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def _ensure_safe_tempdir(path: Path) -> None:
    for protected in PROTECTED_DIRS:
        if _is_under(path, protected):
            raise DrillError(f"临时目录不能位于受保护的生产路径 {protected}: {path}")


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _table_stats(conn: sqlite3.Connection) -> tuple[list[str], dict[str, int]]:
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    counts: dict[str, int] = {}
    for table in tables:
        counts[table] = int(
            conn.execute(f"SELECT COUNT(*) FROM {_quote_identifier(table)}").fetchone()[0]
        )
    return tables, counts


def select_backup(backup: Path | None, backup_dir: Path | None) -> tuple[Path, list[Path]]:
    """返回选定备份及目录内全部有效日期备份（按日期升序）。"""
    folder = Path(backup_dir) if backup_dir is not None else default_backup_dir()
    available = list_backups(folder)
    if backup is not None:
        chosen = Path(backup)
        if not chosen.is_file():
            raise DrillError(f"备份文件不存在或不是普通文件: {chosen}")
        return chosen, available
    if not available:
        raise DrillError(f"备份目录中没有 YYYY-MM-DD.db 格式的备份: {folder}")
    return available[-1], available


def restore_drill(
    backup: Path | None = None,
    backup_dir: Path | None = None,
    *,
    keep_temp: bool = False,
    expected_tables: tuple[str, ...] = EXPECTED_TABLES,
    out=sys.stdout,
) -> dict:
    """执行一次恢复演练；成功返回统计信息，失败抛出 DrillError。"""

    def emit(line: str) -> None:
        if out is not None:
            print(line, file=out)

    source, available = select_backup(backup, backup_dir)
    emit(f"[1/6] 选择备份: {source}（目录内有效日期备份 {len(available)} 份）")

    if not source.is_file() or source.is_symlink():
        raise DrillError(f"备份不是普通文件: {source}")
    source_hash = _sha256(source)
    source_size = source.stat().st_size
    if source_size == 0:
        raise DrillError(f"备份文件为空: {source}")

    emit("[2/6] 只读校验备份 PRAGMA integrity_check ...")
    errors = integrity_check(source)
    if errors != ["ok"]:
        detail = "; ".join(errors[:5])
        raise DrillError(f"备份完整性校验失败: {detail}")
    emit("      integrity_check = ok")

    emit("[3/6] 统计备份中的表与行数 ...")
    conn = None
    try:
        conn = sqlite3.connect(_readonly_uri(source), uri=True, timeout=30)
        tables, original_counts = _table_stats(conn)
        user_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        page_size = int(conn.execute("PRAGMA page_size").fetchone()[0])
        page_count = int(conn.execute("PRAGMA page_count").fetchone()[0])
    except sqlite3.Error as exc:
        raise DrillError(f"读取备份统计失败: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()

    missing = [table for table in expected_tables if table not in tables]
    if missing:
        raise DrillError("备份缺少预期数据表: " + ", ".join(missing))
    emit(f"      user_version={user_version}, page_size={page_size}, page_count={page_count}")
    for table in tables:
        emit(f"      {table}: {original_counts[table]} 行")

    temp_root = None
    try:
        try:
            temp_root = Path(tempfile.mkdtemp(prefix="ustl-restore-drill-"))
            os.chmod(temp_root, 0o700)
            _ensure_safe_tempdir(temp_root)
        except OSError as exc:
            raise DrillError(f"无法创建临时演练目录: {exc}") from exc
        restored = temp_root / "restored.db"

        emit(f"[4/6] 复制备份到临时目录模拟恢复: {restored}")
        try:
            shutil.copyfile(source, restored)
            os.chmod(restored, 0o600)
            fd = os.open(restored, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as exc:
            raise DrillError(f"复制备份到临时目录失败: {exc}") from exc
        restored_hash = _sha256(restored)
        if restored_hash != source_hash:
            raise DrillError("恢复副本与源备份 SHA-256 不一致")
        emit(f"      副本字节数 {source_size}，SHA-256 {source_hash}")

        emit("[5/6] 打开恢复副本并校验（写入探测后回滚）...")
        conn = None
        try:
            conn = sqlite3.connect(str(restored), timeout=30)
            restored_errors = [str(row[0]) for row in conn.execute("PRAGMA integrity_check").fetchall()]
            if restored_errors != ["ok"]:
                detail = "; ".join(restored_errors[:5])
                raise DrillError(f"恢复副本完整性校验失败: {detail}")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE _restore_drill_probe (id INTEGER)")
            conn.execute("ROLLBACK")
            tables_restored, restored_counts = _table_stats(conn)
        except sqlite3.Error as exc:
            raise DrillError(f"打开或写入恢复副本失败: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()

        if tables_restored != tables or restored_counts != original_counts:
            raise DrillError("恢复副本与源备份的表/行数不一致")
        emit(
            f"      integrity_check = ok，可写探测 = ok（已回滚），"
            f"表/行数与源备份一致"
        )

        final_hash = _sha256(restored)
        if final_hash != source_hash:
            raise DrillError("演练副本在检查过程中发生变化")
        if _sha256(source) != source_hash:
            raise DrillError("源备份文件在演练过程中被修改")
        if source.stat().st_size != source_size:
            raise DrillError("源备份文件大小在演练过程中发生变化")
        emit("[6/6] 确认源备份未被修改")
        emit(f"      演练完成：恢复副本可打开且通过完整性校验；未触碰正式数据库 {DEFAULT_DB}")
    finally:
        if temp_root is not None:
            if keep_temp:
                emit(f"      临时演练目录已保留（--keep-temp）: {temp_root}")
            else:
                shutil.rmtree(temp_root, ignore_errors=True)
                emit("      临时演练目录已清理")

    return {
        "backup": source,
        "sha256": source_hash,
        "size": source_size,
        "user_version": user_version,
        "tables": original_counts,
        "integrity": "ok",
        "restored_ok": True,
        "temp_dir": str(temp_root) if keep_temp and temp_root is not None else None,
        "expected_tables": list(expected_tables),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="演练 USTL 数据库备份恢复（只读源备份，只写临时目录）"
    )
    parser.add_argument(
        "backup",
        nargs="?",
        type=Path,
        default=None,
        help="指定备份文件；省略时选择备份目录内最新的 YYYY-MM-DD.db",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="备份目录（默认 /var/backups/ustl-helper，可用 USTL_BACKUP_DIR 覆盖）",
    )
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help="演练结束后保留临时目录，便于人工检查（默认清理）",
    )
    args = parser.parse_args(argv)

    os.umask(0o077)
    try:
        result = restore_drill(
            backup=args.backup,
            backup_dir=args.backup_dir if args.backup_dir is not None else default_backup_dir(),
            keep_temp=args.keep_temp,
        )
    except (DrillError, BackupError, OSError, sqlite3.Error) as exc:
        print(f"恢复演练失败: {exc}", file=sys.stderr)
        return 1

    print(
        f"恢复演练成功: {result['backup']} "
        f"(integrity=ok, user_version={result['user_version']}, "
        f"{sum(result['tables'].values())} 行 / {len(result['tables'])} 张表)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
