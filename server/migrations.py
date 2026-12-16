"""SQLite schema 版本迁移（仅依赖标准库）。

版本号记录在 ``PRAGMA user_version``：
- ``0``：遗留未版本化数据库（或全新空库）。
- ``>= 1``：已按 ``MIGRATIONS`` 顺序完成对应版本迁移。

约定：
- ``MIGRATIONS`` 按版本严格递增；每个版本包含若干单条 SQL 语句。
- 每个版本的迁移在独立事务（``BEGIN IMMEDIATE``）中执行，并在同一事务内
  更新 ``PRAGMA user_version``；任一步失败整体回滚，既不留部分 DDL，也不
  推进版本号。
- 数据库版本高于当前代码支持的最大版本时拒绝迁移（``SchemaVersionError``），
  避免旧代码误写新结构；应升级代码或恢复与代码匹配的备份。
- 迁移应保持增量、幂等（如 ``CREATE TABLE IF NOT EXISTS``），便于重试与
  回退代码版本。回退代码前如需回到旧 schema，请恢复迁移前的备份。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Migration:
    """一个 schema 版本迁移。"""

    version: int
    name: str
    statements: tuple[str, ...]


class MigrationError(RuntimeError):
    """迁移失败或迁移配置非法。"""


class SchemaVersionError(MigrationError):
    """数据库 schema 版本高于当前代码支持的最大版本。"""


# 版本 1：与现有 app.py 一致的基线（7 张核心表 + exams）。
# 遗留库（user_version=0）可能已有其中 7 张或 8 张表及数据，
# 这里全部使用 CREATE TABLE IF NOT EXISTS，不会修改或删除已有数据。
BASELINE_STATEMENTS: tuple[str, ...] = (
    "CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid TEXT, expiry INTEGER)",
    "CREATE TABLE IF NOT EXISTS records(kind TEXT, name TEXT, body TEXT, PRIMARY KEY(kind,name))",
    "CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, uid TEXT, created INTEGER, body TEXT, pending INTEGER DEFAULT 1)",
    "CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY, pinned INTEGER, stamp INTEGER, body TEXT)",
    "CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, uid TEXT, stamp INTEGER, status TEXT, caption TEXT, author TEXT, featured INTEGER DEFAULT 0, image BLOB)",
    "CREATE TABLE IF NOT EXISTS visits(day TEXT, uid TEXT, page TEXT, hits INTEGER, PRIMARY KEY(day,uid,page))",
    "CREATE TABLE IF NOT EXISTS managers(uid TEXT PRIMARY KEY)",
    "CREATE TABLE IF NOT EXISTS exams(name TEXT PRIMARY KEY, month INTEGER NOT NULL, day INTEGER NOT NULL, sort INTEGER NOT NULL DEFAULT 0)",
)

MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "baseline_8_tables", BASELINE_STATEMENTS),
)

# 当前代码支持的最新 schema 版本。
SCHEMA_VERSION = MIGRATIONS[-1].version


def _normalize(migrations: Iterable[Migration] | None) -> tuple[Migration, ...]:
    items = tuple(MIGRATIONS if migrations is None else migrations)
    previous = 0
    for item in items:
        if not isinstance(item, Migration):
            raise MigrationError(f"迁移项类型错误: {type(item).__name__}")
        if type(item.version) is not int or item.version <= 0:
            raise MigrationError(f"迁移版本必须为正整数: {item.version!r}")
        if item.version <= previous:
            raise MigrationError(
                f"迁移版本必须严格递增: {previous} 之后出现 {item.version}"
            )
        if not isinstance(item.statements, (tuple, list)) or not all(
            isinstance(sql, str) and sql.strip() for sql in item.statements
        ):
            raise MigrationError(
                f"迁移 v{item.version}（{item.name}）语句必须是非空字符串序列"
            )
        previous = item.version
    return items


def current_version(conn: sqlite3.Connection) -> int:
    """读取 ``PRAGMA user_version``，非法负值视为错误。"""
    row = conn.execute("PRAGMA user_version").fetchone()
    version = int(row[0]) if row is not None else 0
    if version < 0:
        raise MigrationError(f"数据库 user_version 非法: {version}")
    return version


def pending_migrations(
    current: int, migrations: Iterable[Migration] | None = None
) -> list[Migration]:
    """返回高于 ``current`` 的待执行迁移；更高未知版本直接拒绝。"""
    items = _normalize(migrations)
    latest = items[-1].version if items else 0
    if current > latest:
        raise SchemaVersionError(
            f"数据库 schema 版本为 {current}，高于当前代码支持的版本 {latest}；"
            "请升级代码或恢复与当前代码匹配的备份，拒绝降级或盲目写入"
        )
    return [item for item in items if item.version > current]


def _apply_migration(conn: sqlite3.Connection, migration: Migration) -> None:
    """在单个显式事务内执行一个迁移并推进 user_version。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in migration.statements:
            conn.execute(sql)
        # PRAGMA 不支持参数绑定；version 已校验为正整数。
        conn.execute(f"PRAGMA user_version = {migration.version}")
        conn.execute("COMMIT")
    except BaseException as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        if isinstance(exc, sqlite3.Error):
            raise MigrationError(
                f"迁移 v{migration.version}（{migration.name}）失败，已回滚: {exc}"
            ) from exc
        raise


def migrate(
    conn: sqlite3.Connection, migrations: Iterable[Migration] | None = None
) -> int:
    """把连接上的数据库迁移到最新版本，返回迁移后的 ``user_version``。

    - 已是最新版本时为空操作，幂等。
    - 不支持在调用方已开启的事务中执行，避免隐式提交/嵌套冲突。
    - 每个待执行版本单独提交；任一步失败只回滚该版本及其之后未执行的部分，
      已成功提交的更低版本保持有效。
    """
    items = _normalize(migrations)
    latest = items[-1].version if items else 0
    current = current_version(conn)
    if current > latest:
        raise SchemaVersionError(
            f"数据库 schema 版本为 {current}，高于当前代码支持的版本 {latest}；"
            "请升级代码或恢复与当前代码匹配的备份，拒绝降级或盲目写入"
        )
    pending = [item for item in items if item.version > current]
    if not pending:
        return current
    if conn.in_transaction:
        raise MigrationError("migrate() 不能在调用方已开启的事务中执行")

    previous_isolation = conn.isolation_level
    conn.isolation_level = None  # 由本模块显式控制 BEGIN/COMMIT/ROLLBACK
    try:
        for migration in pending:
            _apply_migration(conn, migration)
    finally:
        conn.isolation_level = previous_isolation
    return current_version(conn)


def migrate_path(
    db_path: Path | str, migrations: Iterable[Migration] | None = None
) -> int:
    """打开指定数据库文件并迁移到最新版本，随后关闭连接。"""
    conn = sqlite3.connect(str(db_path), timeout=8)
    try:
        return migrate(conn, migrations)
    finally:
        conn.close()
