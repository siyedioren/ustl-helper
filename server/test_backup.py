import datetime as dt
import fcntl
import hashlib
import io
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import backup
import restore_drill

# 与 server/app.py init() 的 schema 保持一致（不导入 app.py，避免依赖 fastapi）
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid TEXT, expiry INTEGER);
CREATE TABLE IF NOT EXISTS records(kind TEXT, name TEXT, body TEXT, PRIMARY KEY(kind,name));
CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, uid TEXT, created INTEGER, body TEXT, pending INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY, pinned INTEGER, stamp INTEGER, body TEXT);
CREATE TABLE IF NOT EXISTS photos(id TEXT PRIMARY KEY, uid TEXT, stamp INTEGER, status TEXT, caption TEXT, author TEXT, featured INTEGER DEFAULT 0, image BLOB);
CREATE TABLE IF NOT EXISTS visits(day TEXT, uid TEXT, page TEXT, hits INTEGER, PRIMARY KEY(day,uid,page));
CREATE TABLE IF NOT EXISTS managers(uid TEXT PRIMARY KEY);
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def create_database(path: Path, *, rows: int = 2, extra_table: bool = False) -> None:
    conn = sqlite3.connect(path)
    try:
        script = SCHEMA
        if extra_table:
            script += "CREATE TABLE IF NOT EXISTS extra_note(note TEXT);"
        conn.executescript(script)
        conn.execute("INSERT INTO sessions VALUES(?,?,?)", ("tok", "u1", 123))
        for i in range(rows):
            conn.execute(
                "INSERT INTO records VALUES(?,?,?)",
                ("phone", f"name-{i}", '{"kind":"phone","value":{"phone":"12345"}}' * 3),
            )
        conn.execute("INSERT INTO reports VALUES(?,?,?,?,?)", ("r1", "u1", 100, "{}", 1))
        conn.execute("INSERT INTO posts VALUES(?,?,?,?)", ("p1", 0, 100, '{"title":"t"}'))
        conn.execute(
            "INSERT INTO photos VALUES(?,?,?,?,?,?,?,?)",
            ("ph1", "u1", 100, "approved", "cap", "author", 1, b"\x00\x01\x02\x03"),
        )
        conn.execute("INSERT INTO visits VALUES(?,?,?,?)", ("2026-12-16", "u1", "home", 3))
        conn.execute("INSERT INTO managers VALUES(?)", ("u1",))
        conn.commit()
    finally:
        conn.close()


def table_counts(path: Path) -> dict[str, int]:
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        names = [
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        return {
            name: conn.execute('SELECT COUNT(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
            for name in names
        }
    finally:
        conn.close()


class BackupBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ustl-backup-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.db = self.root / "campus.db"
        self.bdir = self.root / "backups"
        create_database(self.db)

    def make_backup(self, day: dt.date, keep: int = 7, **kw) -> dict:
        return backup.backup(self.db, self.bdir, keep=keep, today=day, **kw)


class TestBackup(BackupBase):
    def test_default_paths_unchanged_and_env_overrides(self):
        self.assertEqual(backup.DEFAULT_DB, Path("/var/lib/ustl-helper/campus.db"))
        self.assertEqual(backup.DEFAULT_BACKUP_DIR, Path("/var/backups/ustl-helper"))
        self.assertEqual(backup.DEFAULT_KEEP, 7)

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(backup.default_db_path(), backup.DEFAULT_DB)
            self.assertEqual(backup.default_backup_dir(), backup.DEFAULT_BACKUP_DIR)
            self.assertEqual(backup.default_keep(), 7)
        with mock.patch.dict(
            os.environ,
            {
                "USTL_DB": str(self.root / "x.db"),
                "USTL_DATA": str(self.root / "data"),
                "USTL_BACKUP_DIR": str(self.root / "bak"),
                "USTL_BACKUP_KEEP": "3",
            },
            clear=True,
        ):
            self.assertEqual(backup.default_db_path(), self.root / "x.db")
            self.assertEqual(backup.default_backup_dir(), self.root / "bak")
            self.assertEqual(backup.default_keep(), 3)
        with mock.patch.dict(os.environ, {"USTL_DATA": str(self.root / "data")}, clear=True):
            self.assertEqual(backup.default_db_path(), self.root / "data" / "campus.db")
        with mock.patch.dict(os.environ, {"USTL_BACKUP_KEEP": "0"}, clear=True):
            with self.assertRaises(backup.BackupError):
                backup.default_keep()

    def test_backup_valid_atomic_and_permissions(self):
        old_umask = os.umask(0o022)
        try:
            day = dt.date(2026, 12, 16)
            result = self.make_backup(day)
        finally:
            os.umask(old_umask)
        target = self.bdir / "2026-12-16.db"
        self.assertEqual(result["target"], target)
        self.assertTrue(target.is_file())
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.bdir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.bdir / ".backup.lock").stat().st_mode), 0o600)
        self.assertFalse(list(self.bdir.glob("*.tmp*")))
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

        self.assertEqual(backup.integrity_check(target), ["ok"])
        self.assertEqual(table_counts(target), table_counts(self.db))
        conn = sqlite3.connect(Path(target).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "delete")
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
        finally:
            conn.close()

        # 备份后修改源库，不影响已生成的备份快照
        conn = sqlite3.connect(self.db)
        try:
            conn.execute("DELETE FROM records")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(table_counts(target)["records"], 2)

    def test_source_path_with_spaces(self):
        spaced = self.root / "数据 库" / "campus.db"
        spaced.parent.mkdir()
        create_database(spaced)
        result = backup.backup(spaced, self.bdir, keep=2, today=dt.date(2026, 12, 16))
        self.assertEqual(backup.integrity_check(result["target"]), ["ok"])
        self.assertEqual(table_counts(result["target"])["records"], 2)

    def test_retention_keeps_newest_and_only_valid_dated_db(self):
        self.bdir.mkdir(mode=0o700)
        for name in (
            "2026-12-01.db",
            "2026-12-02.db",
            "2026-12-03.db",
            "2026-12-04.db",
            "2026-12-05.db",
        ):
            create_database(self.bdir / name)
        # 非日期格式/非法日期的文件不应被清理
        (self.bdir / "notes.txt").write_text("keep me")
        (self.bdir / "bad.db").write_text("keep me")
        (self.bdir / "2026-02-30.db").write_text("invalid date, keep me")

        result = self.make_backup(dt.date(2026, 12, 6), keep=3)
        names = sorted(path.name for path in backup.list_backups(self.bdir))
        self.assertEqual(names, ["2026-12-04.db", "2026-12-05.db", "2026-12-06.db"])
        self.assertEqual(
            sorted(path.name for path in result["removed"]),
            ["2026-12-01.db", "2026-12-02.db", "2026-12-03.db"],
        )
        for kept in ("notes.txt", "bad.db", "2026-02-30.db"):
            self.assertTrue((self.bdir / kept).exists())

    def test_retention_never_deletes_just_created_backup(self):
        self.bdir.mkdir(mode=0o700)
        create_database(self.bdir / "2026-12-15.db")
        create_database(self.bdir / "2030-01-01.db")
        create_database(self.bdir / "2030-01-02.db")
        result = self.make_backup(dt.date(2026, 12, 16), keep=1)
        names = sorted(path.name for path in backup.list_backups(self.bdir))
        self.assertIn("2026-12-16.db", names)
        self.assertIn("2030-01-02.db", names)
        self.assertNotIn("2026-12-15.db", names)
        self.assertIn(result["target"], backup.list_backups(self.bdir))

    def test_invalid_keep_rejected_before_writing(self):
        with self.assertRaises(backup.BackupError):
            self.make_backup(dt.date(2026, 12, 16), keep=0)
        self.assertFalse(self.bdir.exists())

    def test_insufficient_space_preserves_existing_backups(self):
        day = dt.date(2026, 12, 16)
        self.make_backup(dt.date(2026, 12, 15))
        self.make_backup(day)
        before = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        with self.assertRaises(backup.BackupError) as ctx:
            self.make_backup(day, min_free_margin=10**18)
        self.assertIn("空间不足", str(ctx.exception))
        after = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        self.assertEqual(before, after)
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

    def test_missing_source_does_not_touch_existing_backups(self):
        day = dt.date(2026, 12, 16)
        self.make_backup(dt.date(2026, 12, 15))
        self.make_backup(day)
        before = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        with self.assertRaises(backup.BackupError):
            backup.backup(self.root / "missing.db", self.bdir, keep=7, today=day)
        self.assertEqual(before, {p.name: sha256(p) for p in backup.list_backups(self.bdir)})
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

    def test_corrupt_source_leaves_no_bad_backup_or_temp(self):
        day = dt.date(2026, 12, 16)
        self.make_backup(dt.date(2026, 12, 15))
        self.make_backup(day)
        before = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        self.db.write_bytes(b"this is not a sqlite database" * 100)
        with self.assertRaises(backup.BackupError):
            self.make_backup(day)
        self.assertEqual(before, {p.name: sha256(p) for p in backup.list_backups(self.bdir)})
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

    def test_empty_or_wrong_schema_source_does_not_replace_backup(self):
        day = dt.date(2026, 12, 16)
        self.make_backup(day)
        before = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}

        self.db.write_bytes(b"")
        with self.assertRaises(backup.BackupError) as ctx:
            self.make_backup(day)
        self.assertIn("缺少预期数据表", str(ctx.exception))
        self.assertEqual(before, {p.name: sha256(p) for p in backup.list_backups(self.bdir)})
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

        wrong = self.root / "wrong.db"
        conn = sqlite3.connect(wrong)
        try:
            conn.execute("CREATE TABLE unrelated(x INTEGER)")
            conn.execute("INSERT INTO unrelated VALUES(1)")
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(backup.BackupError) as ctx:
            backup.backup(wrong, self.bdir, keep=7, today=day)
        self.assertIn("缺少预期数据表", str(ctx.exception))
        self.assertEqual(before, {p.name: sha256(p) for p in backup.list_backups(self.bdir)})

    def test_validation_failure_does_not_publish_or_prune(self):
        day = dt.date(2026, 12, 16)
        old = self.make_backup(dt.date(2026, 12, 14))["target"]
        self.make_backup(dt.date(2026, 12, 15))
        self.make_backup(day)
        before = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        with mock.patch.object(backup, "integrity_check", return_value=["*** in database main ***", "bad page"]):
            with self.assertRaises(backup.BackupError) as ctx:
                self.make_backup(day, keep=1)
        self.assertIn("完整性校验失败", str(ctx.exception))
        after = {p.name: sha256(p) for p in backup.list_backups(self.bdir)}
        self.assertEqual(before, after)
        self.assertTrue(old.exists())
        self.assertFalse(list(self.bdir.glob(".*.tmp*")))

    def test_integrity_check_detects_corrupted_file(self):
        # 建一个多页数据库，便于制造真实页损坏
        big = self.root / "big.db"
        create_database(big, rows=300)
        target = self.make_backup(dt.date(2026, 12, 16), keep=2)["target"]
        self.assertEqual(backup.integrity_check(target), ["ok"])
        self.assertGreater(target.stat().st_size, 8192)

        truncated = self.root / "truncated.db"
        truncated.write_bytes(target.read_bytes()[:100])
        errors = backup.integrity_check(truncated)
        self.assertNotEqual(errors, ["ok"])

        page_corrupt = self.root / "page-corrupt.db"
        shutil.copyfile(target, page_corrupt)
        with open(page_corrupt, "r+b") as handle:
            handle.seek(4096 * 2)
            handle.write(b"\xff" * 1024)
        self.assertNotEqual(backup.integrity_check(page_corrupt), ["ok"])

        with self.assertRaises(restore_drill.DrillError):
            restore_drill.restore_drill(backup=page_corrupt, out=io.StringIO())

    def test_lock_prevents_concurrent_backup(self):
        self.bdir.mkdir(mode=0o700)
        lock_path = self.bdir / ".backup.lock"
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(backup.BackupError) as ctx:
                self.make_backup(dt.date(2026, 12, 16))
            self.assertIn("另一个备份进程", str(ctx.exception))
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        # 释放锁后可正常备份
        self.make_backup(dt.date(2026, 12, 16))
        self.assertTrue((self.bdir / "2026-12-16.db").is_file())

    def test_stale_temp_files_cleaned_under_lock(self):
        self.bdir.mkdir(mode=0o700)
        stale = self.bdir / ".2026-12-16.db.dead.tmp"
        stale_sidecar = self.bdir / ".2026-12-16.db.dead.tmp-journal"
        stale.write_bytes(b"x")
        stale_sidecar.write_bytes(b"x")
        keep = self.bdir / "notes.txt"
        keep.write_text("keep")
        self.make_backup(dt.date(2026, 12, 16))
        self.assertFalse(stale.exists())
        self.assertFalse(stale_sidecar.exists())
        self.assertTrue(keep.exists())


class TestRestoreDrill(BackupBase):
    def test_restore_drill_success_selection_and_cleanup(self):
        d1 = dt.date(2026, 12, 15)
        d2 = dt.date(2026, 12, 16)
        self.make_backup(d1)
        self.make_backup(d2)
        source = self.bdir / "2026-12-16.db"
        source_hash = sha256(source)
        source_mtime = source.stat().st_mtime_ns

        created = []
        real_mkdtemp = tempfile.mkdtemp

        def record_mkdtemp(*args, **kwargs):
            path = real_mkdtemp(*args, **kwargs)
            created.append(Path(path))
            return path

        out = io.StringIO()
        with mock.patch.object(restore_drill.tempfile, "mkdtemp", side_effect=record_mkdtemp):
            result = restore_drill.restore_drill(backup_dir=self.bdir, out=out)

        self.assertEqual(result["backup"], source)
        self.assertEqual(result["integrity"], "ok")
        self.assertEqual(result["sha256"], source_hash)
        self.assertEqual(result["tables"], table_counts(self.db))
        self.assertEqual(result["user_version"], 0)
        self.assertTrue(result["restored_ok"])
        self.assertIsNone(result["temp_dir"])
        self.assertTrue(created)
        self.assertFalse(created[0].exists())
        self.assertEqual(sha256(source), source_hash)
        self.assertEqual(source.stat().st_mtime_ns, source_mtime)
        text = out.getvalue()
        for marker in ("[1/6]", "[2/6]", "[3/6]", "[4/6]", "[5/6]", "[6/6]", "integrity_check = ok", "临时演练目录已清理"):
            self.assertIn(marker, text)
        self.assertIn("records: 2 行", text)

    def test_restore_drill_rejects_corrupt_and_missing_tables(self):
        target = self.make_backup(dt.date(2026, 12, 16))["target"]
        corrupt = self.root / "2026-12-15.db"
        corrupt.write_bytes(target.read_bytes()[:120])
        with self.assertRaises(restore_drill.DrillError) as ctx:
            restore_drill.restore_drill(backup=corrupt, out=io.StringIO())
        self.assertIn("完整性校验失败", str(ctx.exception))

        partial = self.root / "partial.db"
        conn = sqlite3.connect(partial)
        try:
            conn.execute("CREATE TABLE sessions(token TEXT PRIMARY KEY, uid TEXT, expiry INTEGER)")
            conn.commit()
        finally:
            conn.close()
        bad_backup = self.root / "2026-12-14.db"
        shutil.copyfile(partial, bad_backup)
        with self.assertRaises(restore_drill.DrillError) as ctx:
            restore_drill.restore_drill(backup=bad_backup, out=io.StringIO())
        self.assertIn("缺少预期数据表", str(ctx.exception))

    def test_restore_drill_keep_temp_and_no_source_mutation(self):
        target = self.make_backup(dt.date(2026, 12, 16))["target"]
        source_hash = sha256(target)
        out = io.StringIO()
        result = restore_drill.restore_drill(backup=target, keep_temp=True, out=out)
        temp_dir = Path(result["temp_dir"])
        self.addCleanup(shutil.rmtree, temp_dir, True)
        self.assertTrue(temp_dir.is_dir())
        self.assertTrue((temp_dir / "restored.db").is_file())
        self.assertEqual(stat.S_IMODE((temp_dir / "restored.db").stat().st_mode), 0o600)
        self.assertIn("临时演练目录已保留", out.getvalue())
        self.assertEqual(sha256(target), source_hash)

    def test_restore_drill_refuses_protected_tempdirs(self):
        for protected in (
            Path("/var/lib/ustl-helper/drill"),
            Path("/var/backups/ustl-helper/drill"),
            Path("/opt/ustl-helper/drill"),
        ):
            with self.assertRaises(restore_drill.DrillError):
                restore_drill._ensure_safe_tempdir(protected)

    def test_restore_drill_cli_temporary_paths(self):
        self.make_backup(dt.date(2026, 12, 16))
        subtmp = self.root / "subtmp"
        subtmp.mkdir()
        env = os.environ.copy()
        env.update(USTL_BACKUP_DIR=str(self.bdir), TMPDIR=str(subtmp))
        result = subprocess.run(
            [sys.executable, str(HERE / "restore_drill.py")],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("恢复演练成功", result.stdout)
        self.assertIn("integrity_check = ok", result.stdout)
        self.assertEqual(list(subtmp.iterdir()), [])

        corrupt = self.root / "2026-12-17.db"
        corrupt.write_bytes(b"bad")
        failed = subprocess.run(
            [sys.executable, str(HERE / "restore_drill.py"), str(corrupt)],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("恢复演练失败", failed.stderr)


class TestCommandLine(BackupBase):
    def test_backup_cli_env_overrides_only_temp_paths(self):
        env = os.environ.copy()
        env.update(
            USTL_DB=str(self.db),
            USTL_BACKUP_DIR=str(self.bdir),
            USTL_BACKUP_KEEP="2",
        )
        result = subprocess.run(
            [sys.executable, str(HERE / "backup.py")],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("备份完成", result.stdout)
        target = self.bdir / (dt.date.today().isoformat() + ".db")
        self.assertTrue(target.is_file())
        self.assertEqual(backup.integrity_check(target), ["ok"])

    def test_backup_cli_args_and_failure_exit_code(self):
        day = dt.date.today().isoformat()
        result = subprocess.run(
            [
                sys.executable,
                str(HERE / "backup.py"),
                "--db",
                str(self.db),
                "--backup-dir",
                str(self.bdir),
                "--keep",
                "3",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.bdir / f"{day}.db").is_file())

        failed = subprocess.run(
            [
                sys.executable,
                str(HERE / "backup.py"),
                "--db",
                str(self.root / "missing.db"),
                "--backup-dir",
                str(self.bdir),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(failed.returncode, 1)
        self.assertIn("备份失败", failed.stderr)


if __name__ == "__main__":
    unittest.main()
