"""schema 迁移单元测试（仅标准库，不导入 fastapi/app.py）。"""

from __future__ import annotations

import io
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import migrations
import restore_drill
from migrations import (
    MIGRATIONS,
    SCHEMA_VERSION,
    Migration,
    MigrationError,
    SchemaVersionError,
    current_version,
    migrate,
    migrate_path,
    pending_migrations,
)

CORE_TABLES = (
    "sessions",
    "records",
    "reports",
    "posts",
    "photos",
    "visits",
    "managers",
)
ALL_TABLES = set(CORE_TABLES) | {"exams"}

# 旧版 app.py 的 7 张核心表（没有 exams，没有版本号）。
LEGACY_SCHEMA_7 = """
CREATE TABLE sessions(token TEXT PRIMARY KEY, uid TEXT, expiry INTEGER);
CREATE TABLE records(kind TEXT, name TEXT, body TEXT, PRIMARY KEY(kind,name));
CREATE TABLE reports(id TEXT PRIMARY KEY, uid TEXT, created INTEGER, body TEXT, pending INTEGER DEFAULT 1);
CREATE TABLE posts(id TEXT PRIMARY KEY, pinned INTEGER, stamp INTEGER, body TEXT);
CREATE TABLE photos(id TEXT PRIMARY KEY, uid TEXT, stamp INTEGER, status TEXT, caption TEXT, author TEXT, featured INTEGER DEFAULT 0, image BLOB);
CREATE TABLE visits(day TEXT, uid TEXT, page TEXT, hits INTEGER, PRIMARY KEY(day,uid,page));
CREATE TABLE managers(uid TEXT PRIMARY KEY);
"""

EXAMS_TABLE = (
    "CREATE TABLE exams("
    "name TEXT PRIMARY KEY, month INTEGER NOT NULL, day INTEGER NOT NULL, "
    "sort INTEGER NOT NULL DEFAULT 0)"
)


def table_names(conn: sqlite3.Connection) -> set[str]:
    return {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }


def seed_rows(conn: sqlite3.Connection, *, include_exam: bool = False) -> None:
    conn.execute("INSERT INTO sessions VALUES(?,?,?)", ("tok-1", "uid-1", 123456))
    conn.execute(
        "INSERT INTO records VALUES(?,?,?)",
        ("phone", "name-1", '{"kind":"phone","value":{"phone":"12345"}}'),
    )
    conn.execute(
        "INSERT INTO reports VALUES(?,?,?,?,?)",
        ("rep-1", "uid-1", 111, '{"note":"旧反馈"}', 1),
    )
    conn.execute(
        "INSERT INTO posts VALUES(?,?,?,?)",
        ("post-1", 0, 222, '{"title":"旧公告"}'),
    )
    conn.execute(
        "INSERT INTO photos VALUES(?,?,?,?,?,?,?,?)",
        ("pho-1", "uid-1", 333, "approved", "旧图", "作者", 1, b"\x00\x01\xff"),
    )
    conn.execute("INSERT INTO visits VALUES(?,?,?,?)", ("2026-12-16", "uid-1", "home", 7))
    conn.execute("INSERT INTO managers VALUES(?)", ("uid-admin",))
    if include_exam:
        conn.execute("INSERT INTO exams VALUES(?,?,?,?)", ("高数", 1, 10, 2))


class TempDbMixin:
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.db_path = self.tmp / "campus.db"

    def create_legacy(self, *, with_exams: bool) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.executescript(LEGACY_SCHEMA_7)
        if with_exams:
            conn.execute(EXAMS_TABLE)
        seed_rows(conn, include_exam=with_exams)
        conn.commit()
        self.assertEqual(current_version(conn), 0)
        return conn


class NewDatabaseTests(TempDbMixin, unittest.TestCase):
    def test_migration_catalog_is_monotonic_and_matches_schema_version(self):
        versions = [m.version for m in MIGRATIONS]
        self.assertEqual(versions, sorted(set(versions)))
        self.assertEqual(versions[0], 1)
        self.assertEqual(SCHEMA_VERSION, versions[-1])
        self.assertEqual(SCHEMA_VERSION, 1)
        self.assertEqual(
            pending_migrations(0), list(MIGRATIONS)
        )
        self.assertEqual(pending_migrations(SCHEMA_VERSION), [])

    def test_fresh_database_reaches_latest_version_with_all_tables(self):
        version = migrate_path(self.db_path)
        self.assertEqual(version, SCHEMA_VERSION)
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        self.assertEqual(table_names(conn), ALL_TABLES)
        exam_cols = [row[1] for row in conn.execute("PRAGMA table_info(exams)")]
        self.assertEqual(exam_cols, ["name", "month", "day", "sort"])

    def test_fresh_database_can_write_after_migration(self):
        migrate_path(self.db_path)
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        conn.execute("INSERT INTO exams VALUES(?,?,?,?)", ("线代", 2, 3, 1))
        conn.commit()
        row = conn.execute("SELECT name, month, day, sort FROM exams").fetchone()
        self.assertEqual(tuple(row), ("线代", 2, 3, 1))


class LegacyUpgradeTests(TempDbMixin, unittest.TestCase):
    def assert_seed_rows_preserved(self, conn: sqlite3.Connection, *, include_exam: bool) -> None:
        self.assertEqual(
            tuple(conn.execute("SELECT token, uid, expiry FROM sessions").fetchone()),
            ("tok-1", "uid-1", 123456),
        )
        self.assertEqual(
            tuple(conn.execute("SELECT kind, name, body FROM records").fetchone()),
            ("phone", "name-1", '{"kind":"phone","value":{"phone":"12345"}}'),
        )
        self.assertEqual(
            tuple(conn.execute("SELECT id, uid, created, body, pending FROM reports").fetchone()),
            ("rep-1", "uid-1", 111, '{"note":"旧反馈"}', 1),
        )
        self.assertEqual(
            tuple(conn.execute("SELECT id, pinned, stamp, body FROM posts").fetchone()),
            ("post-1", 0, 222, '{"title":"旧公告"}'),
        )
        photo = conn.execute(
            "SELECT id, uid, stamp, status, caption, author, featured, image FROM photos"
        ).fetchone()
        self.assertEqual(
            tuple(photo),
            ("pho-1", "uid-1", 333, "approved", "旧图", "作者", 1, b"\x00\x01\xff"),
        )
        self.assertEqual(
            tuple(conn.execute("SELECT day, uid, page, hits FROM visits").fetchone()),
            ("2026-12-16", "uid-1", "home", 7),
        )
        self.assertEqual(
            conn.execute("SELECT uid FROM managers").fetchone()[0], "uid-admin"
        )
        if include_exam:
            self.assertEqual(
                tuple(conn.execute("SELECT name, month, day, sort FROM exams").fetchone()),
                ("高数", 1, 10, 2),
            )

    def test_legacy_7_table_database_upgrades_and_preserves_data(self):
        conn = self.create_legacy(with_exams=False)
        conn.close()

        self.assertEqual(migrate_path(self.db_path), SCHEMA_VERSION)

        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(current_version(conn), SCHEMA_VERSION)
        self.assertEqual(table_names(conn), ALL_TABLES)
        self.assert_seed_rows_preserved(conn, include_exam=False)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0], 0)

    def test_legacy_8_table_database_upgrades_and_preserves_data(self):
        conn = self.create_legacy(with_exams=True)
        conn.close()

        self.assertEqual(migrate_path(self.db_path), SCHEMA_VERSION)

        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(current_version(conn), SCHEMA_VERSION)
        self.assertEqual(table_names(conn), ALL_TABLES)
        self.assert_seed_rows_preserved(conn, include_exam=True)

    def test_repeated_migration_is_idempotent_and_keeps_data(self):
        conn = self.create_legacy(with_exams=True)
        conn.close()

        self.assertEqual(migrate_path(self.db_path), SCHEMA_VERSION)
        conn = sqlite3.connect(self.db_path)
        before = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in sorted(ALL_TABLES)
        }
        schema_before = sorted(
            conn.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        conn.close()

        self.assertEqual(migrate_path(self.db_path), SCHEMA_VERSION)
        self.assertEqual(migrate_path(self.db_path), SCHEMA_VERSION)

        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(current_version(conn), SCHEMA_VERSION)
        after = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in sorted(ALL_TABLES)
        }
        schema_after = sorted(
            conn.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        self.assertEqual(after, before)
        self.assertEqual(schema_after, schema_before)
        self.assert_seed_rows_preserved(conn, include_exam=True)

    def test_higher_unknown_version_is_rejected_without_changes(self):
        conn = self.create_legacy(with_exams=False)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        conn.commit()
        conn.close()

        with self.assertRaises(SchemaVersionError) as ctx:
            migrate_path(self.db_path)
        self.assertIsInstance(ctx.exception, MigrationError)

        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        self.assertEqual(current_version(conn), SCHEMA_VERSION + 1)
        self.assertEqual(table_names(conn), set(CORE_TABLES))  # 未新增 exams
        self.assert_seed_rows_preserved(conn, include_exam=False)

    def test_pending_migrations_rejects_future_current_version(self):
        with self.assertRaises(SchemaVersionError):
            pending_migrations(SCHEMA_VERSION + 1)
        with self.assertRaises(SchemaVersionError):
            pending_migrations(2, [Migration(1, "v1", ("CREATE TABLE t(x INTEGER)",))])


class FailureAndValidationTests(TempDbMixin, unittest.TestCase):
    def test_failing_first_migration_rolls_back_partial_ddl_and_version(self):
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        broken = [
            Migration(
                1,
                "broken",
                (
                    "CREATE TABLE t_partial(x INTEGER)",
                    "CREATE TABLE t_also_partial(y INTEGER)",
                    "INSERT INTO table_that_does_not_exist VALUES(1)",
                ),
            )
        ]

        with self.assertRaises(MigrationError) as ctx:
            migrate(conn, broken)
        self.assertIn("v1", str(ctx.exception))
        self.assertIn("已回滚", str(ctx.exception))
        self.assertEqual(current_version(conn), 0)
        self.assertEqual(table_names(conn), set())
        self.assertFalse(conn.in_transaction)

    def test_failing_second_migration_keeps_v1_and_rolls_back_v2(self):
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        v1 = [Migration(1, "v1", ("CREATE TABLE t1(x INTEGER)",))]
        self.assertEqual(migrate(conn, v1), 1)
        conn.execute("INSERT INTO t1 VALUES(42)")
        conn.commit()

        v2_broken = v1 + [
            Migration(
                2,
                "v2_broken",
                (
                    "CREATE TABLE t2_partial(x INTEGER)",
                    "THIS IS NOT VALID SQL",
                ),
            )
        ]
        with self.assertRaises(MigrationError) as ctx:
            migrate(conn, v2_broken)
        self.assertIn("v2", str(ctx.exception))
        self.assertEqual(current_version(conn), 1)
        self.assertEqual(table_names(conn), {"t1"})
        self.assertEqual(conn.execute("SELECT x FROM t1").fetchone()[0], 42)

        # 修正后的 v2 可以从 v1 继续迁移成功。
        v2_fixed = v1 + [
            Migration(
                2,
                "v2_fixed",
                (
                    "CREATE TABLE t2(x INTEGER)",
                    "INSERT INTO t2 VALUES(7)",
                ),
            )
        ]
        self.assertEqual(migrate(conn, v2_fixed), 2)
        self.assertEqual(current_version(conn), 2)
        self.assertEqual(table_names(conn), {"t1", "t2"})
        self.assertEqual(conn.execute("SELECT x FROM t2").fetchone()[0], 7)

    def test_invalid_migration_catalog_rejected(self):
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        invalid_lists = [
            [Migration(0, "zero", ("CREATE TABLE t(x INTEGER)",))],
            [
                Migration(1, "dup1", ("CREATE TABLE a(x INTEGER)",)),
                Migration(1, "dup2", ("CREATE TABLE b(x INTEGER)",)),
            ],
            [
                Migration(2, "desc", ("CREATE TABLE a(x INTEGER)",)),
                Migration(1, "smaller", ("CREATE TABLE b(x INTEGER)",)),
            ],
            [Migration(1, "empty_sql", ("   ",))],
        ]
        for items in invalid_lists:
            with self.subTest(items=items):
                with self.assertRaises(MigrationError):
                    migrate(conn, items)
                self.assertEqual(current_version(conn), 0)
                self.assertEqual(table_names(conn), set())

    def test_migrate_refuses_active_caller_transaction(self):
        conn = sqlite3.connect(self.db_path)
        self.addCleanup(conn.close)
        conn.execute("CREATE TABLE caller_table(x INTEGER)")
        conn.commit()
        conn.execute("BEGIN")
        conn.execute("INSERT INTO caller_table VALUES(1)")

        with self.assertRaises(MigrationError):
            migrate(conn)
        self.assertTrue(conn.in_transaction)  # 不擅自提交/回滚调用方事务
        self.assertEqual(current_version(conn), 0)
        conn.rollback()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM caller_table").fetchone()[0], 0)


class RestoreDrillTests(TempDbMixin, unittest.TestCase):
    def test_restore_drill_reads_user_version_from_migrated_database(self):
        migrate_path(self.db_path)
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO records VALUES(?,?,?)",
            ("phone", "n1", '{"kind":"phone","value":{"phone":"1"}}'),
        )
        conn.commit()
        conn.close()

        backup_dir = self.tmp / "backups"
        backup_dir.mkdir()
        backup_file = backup_dir / "2026-12-17.db"
        shutil.copyfile(self.db_path, backup_file)

        out = io.StringIO()
        result = restore_drill.restore_drill(
            backup=backup_file, backup_dir=backup_dir, out=out
        )
        self.assertEqual(result["user_version"], SCHEMA_VERSION)
        self.assertTrue(result["restored_ok"])
        self.assertEqual(set(result["tables"]), ALL_TABLES)
        self.assertIn(f"user_version={SCHEMA_VERSION}", out.getvalue())
        self.assertEqual(set(result["expected_tables"]), set(restore_drill.EXPECTED_TABLES))


if __name__ == "__main__":
    unittest.main()
