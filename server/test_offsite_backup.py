"""异地备份接入点脚本测试（仅标准库；只在临时目录操作，不触网、不执行上传）。"""

import contextlib
import datetime as dt
import hashlib
import io
import os
import re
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
import offsite_backup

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

FAKE_SECRET = "FAKE_TOKEN=unit-test-secret-value-not-real"


def create_database(path: Path, *, rows: int = 2) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_tree(root: Path) -> dict:
    result = {}
    for path in sorted(root.rglob("*")):
        st = path.lstat()
        if stat.S_ISREG(st.st_mode):
            result[str(path.relative_to(root))] = (
                "file",
                st.st_size,
                st.st_mtime_ns,
                stat.S_IMODE(st.st_mode),
                sha256(path),
            )
        elif stat.S_ISLNK(st.st_mode):
            result[str(path.relative_to(root))] = ("symlink", os.readlink(path))
        else:
            result[str(path.relative_to(root))] = (
                "dir",
                stat.S_IMODE(st.st_mode),
            )
    return result


class OffsiteBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="ustl-offsite-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.db = self.root / "campus.db"
        self.bdir = self.root / "backups"
        self.conf = self.root / "offsite.conf"
        self.env_file = self.root / "offsite.env"
        create_database(self.db)

    def make_backup(self, day: dt.date = dt.date(2026, 12, 17), keep: int = 7) -> Path:
        return backup.backup(self.db, self.bdir, keep=keep, today=day)["target"]

    def write_config(self, lines: list[str] | None = None, *, mode: int = 0o600) -> Path:
        if lines is None:
            lines = [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket/prefix",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
            ]
        self.conf.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(self.conf, mode)
        return self.conf

    def write_env_file(self, content: str = FAKE_SECRET, *, mode: int = 0o600) -> Path:
        self.env_file.write_text(content + "\n", encoding="utf-8")
        os.chmod(self.env_file, mode)
        return self.env_file

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = offsite_backup.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()


class TestConfigSafety(OffsiteBase):
    def test_no_config_refuses_with_clear_message(self):
        missing = self.root / "does-not-exist.conf"
        with mock.patch.object(
            offsite_backup.subprocess, "run", side_effect=AssertionError("must not run")
        ):
            code, out, err = self.run_main(
                ["--config", str(missing), "--backup-dir", str(self.bdir)]
            )
        self.assertEqual(code, 2)
        self.assertIn("未配置异地备份目标", err)
        self.assertIn("拒绝执行", err)
        self.assertNotIn("检查通过", out)

    def test_default_config_path_and_env_override(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                offsite_backup.resolve_config_path(None),
                offsite_backup.DEFAULT_CONFIG_PATH,
            )
        with mock.patch.dict(
            os.environ, {"USTL_OFFSITE_CONFIG": str(self.root / "env.conf")}, clear=True
        ):
            self.assertEqual(
                offsite_backup.resolve_config_path(None), self.root / "env.conf"
            )
            self.assertEqual(
                offsite_backup.resolve_config_path(self.root / "cli.conf"),
                self.root / "cli.conf",
            )

    def test_default_constant_path_unchanged(self):
        self.assertEqual(
            offsite_backup.DEFAULT_CONFIG_PATH,
            Path("/etc/ustl-helper-offsite-backup.conf"),
        )

    def test_missing_target_and_placeholder_target_refused(self):
        self.make_backup()
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
            ]
        )
        with self.assertRaises(offsite_backup.ConfigError) as ctx:
            offsite_backup.load_config(self.conf)
        self.assertIn("未显式配置异地备份目标", str(ctx.exception))

        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=CHANGE_ME_remote:bucket",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
            ]
        )
        with self.assertRaises(offsite_backup.ConfigError) as ctx:
            offsite_backup.load_config(self.conf)
        self.assertIn("占位符", str(ctx.exception))

        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=https://user:pass@example.invalid/bucket",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
            ]
        )
        with self.assertRaises(offsite_backup.ConfigError) as ctx:
            offsite_backup.load_config(self.conf)
        self.assertIn("不得内嵌", str(ctx.exception))

    def test_config_refuses_secrets_unknown_keys_and_wide_permissions(self):
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
                "OFFSITE_SECRET=should-never-be-stored",
            ]
        )
        with self.assertRaises(offsite_backup.ConfigError) as ctx:
            offsite_backup.load_config(self.conf)
        self.assertIn("不得写入凭据", str(ctx.exception))

        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
                "UNKNOWN_KEY=1",
            ]
        )
        with self.assertRaises(offsite_backup.ConfigError):
            offsite_backup.load_config(self.conf)

        self.write_config(mode=0o644)
        with self.assertRaises(offsite_backup.ConfigError) as ctx:
            offsite_backup.load_config(self.conf)
        self.assertIn("权限过宽", str(ctx.exception))

    def test_command_template_validation(self):
        base = [
            "OFFSITE_BACKEND=rclone",
            "OFFSITE_TARGET=offsite-test:bucket",
        ]
        bad_commands = [
            # 缺少 {target}
            "fake-rclone copy {backup_file}",
            # 缺少 {backup_file}
            "fake-rclone copy {target}",
            # 未知占位符
            "fake-rclone copy {backup_file} {target} {unknown}",
            # shell 管道/重定向
            "fake-rclone copy {backup_file} {target} | cat",
            "fake-rclone copy {backup_file} {target} > /tmp/out",
            "fake-rclone copy {backup_file} $(id)",
            # 未闭合花括号
            "fake-rclone copy {backup_file} {target",
        ]
        for command in bad_commands:
            with self.subTest(command=command):
                self.write_config(base + [f"OFFSITE_COMMAND={command}"])
                with self.assertRaises(offsite_backup.ConfigError):
                    offsite_backup.load_config(self.conf)

    def test_env_file_checks_without_printing_secret(self):
        self.make_backup()
        self.write_env_file(FAKE_SECRET, mode=0o600)
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
                f"OFFSITE_ENV_FILE={self.env_file}",
            ]
        )
        buf = io.StringIO()
        result = offsite_backup.run_check(
            config_path=self.conf, backup_dir=self.bdir, out=buf
        )
        text = buf.getvalue()
        self.assertNotIn("unit-test-secret-value", text)
        self.assertIn(str(self.env_file), text)
        self.assertEqual(result["env_file"][1], "0600")

        # 权限过宽、缺失、符号链接均拒绝
        os.chmod(self.env_file, 0o644)
        with self.assertRaises(offsite_backup.CheckError) as ctx:
            offsite_backup.run_check(config_path=self.conf, backup_dir=self.bdir, out=io.StringIO())
        self.assertIn("凭据文件权限过宽", str(ctx.exception))

        os.chmod(self.env_file, 0o600)
        self.env_file.unlink()
        with self.assertRaises(offsite_backup.CheckError):
            offsite_backup.run_check(config_path=self.conf, backup_dir=self.bdir, out=io.StringIO())

        target = self.root / "real.env"
        target.write_text(FAKE_SECRET + "\n", encoding="utf-8")
        os.chmod(target, 0o600)
        self.env_file.symlink_to(target)
        with self.assertRaises(offsite_backup.CheckError) as ctx:
            offsite_backup.run_check(config_path=self.conf, backup_dir=self.bdir, out=io.StringIO())
        self.assertIn("符号链接", str(ctx.exception))


class TestCheckDryRun(OffsiteBase):
    def test_check_output_metadata_and_no_side_effects(self):
        target = self.make_backup()
        self.write_env_file(FAKE_SECRET)
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket/prefix",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target} --sha {sha256} --size {size} --name {backup_name}",
                f"OFFSITE_ENV_FILE={self.env_file}",
            ]
        )
        before = snapshot_tree(self.root)
        expected_sha = sha256(target)
        buf = io.StringIO()
        with mock.patch.object(
            offsite_backup.subprocess, "run", side_effect=AssertionError("must not run")
        ), mock.patch("socket.socket", side_effect=AssertionError("network access")):
            result = offsite_backup.run_check(
                config_path=self.conf, backup_dir=self.bdir, out=buf
            )
        text = buf.getvalue()
        after = snapshot_tree(self.root)
        self.assertEqual(before, after, "check/dry-run 不得修改或新增任何文件")
        self.assertEqual(result["backup"]["sha256"], expected_sha)
        self.assertEqual(result["backup"]["integrity"], "ok")
        self.assertEqual(result["backup"]["mode"], "0600")
        self.assertEqual(result["available_count"], 1)
        self.assertEqual(result["argv"][0], "fake-rclone")
        self.assertIn(str(target.resolve()), result["argv"])
        self.assertIn("offsite-test:bucket/prefix", result["argv"])
        self.assertIn(expected_sha, result["argv"])
        self.assertIn("2026-12-17.db", result["argv"])
        self.assertIn(str(target.stat().st_size), result["argv"])

        self.assertIn("模式: check/dry-run", text)
        self.assertIn(f"备份: {target}", text)
        self.assertIn(f"size: {target.stat().st_size} 字节", text)
        self.assertIn("mtime:", text)
        self.assertIn("mode: 0600", text)
        self.assertIn(f"sha256: {expected_sha}", text)
        self.assertIn("integrity_check: ok", text)
        self.assertIn("将同步的文件: 2026-12-17.db", text)
        self.assertIn("计划命令（未执行）", text)
        self.assertIn("检查通过", text)
        self.assertIn("未上传", text)
        self.assertIn("未修改或删除任何文件", text)
        self.assertNotIn("unit-test-secret-value", text)
        self.assertNotIn("FAKE_TOKEN", text)

    def test_dry_run_alias_selects_latest_and_custom_backup(self):
        self.make_backup(dt.date(2026, 12, 16), keep=7)
        latest = self.make_backup(dt.date(2026, 12, 17), keep=7)
        self.write_config()
        code, out, err = self.run_main(
            ["--dry-run", "--config", str(self.conf), "--backup-dir", str(self.bdir)]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("将同步的文件: 2026-12-17.db", out)

        old = self.bdir / "2026-12-16.db"
        buf = io.StringIO()
        result = offsite_backup.run_check(
            config_path=self.conf,
            backup_file=old,
            backup_dir=self.bdir,
            out=buf,
        )
        self.assertEqual(result["backup"]["path"], old)
        self.assertIn("将同步的文件: 2026-12-16.db", buf.getvalue())
        self.assertEqual(result["available_count"], 2)
        self.assertTrue(latest.exists())

    def test_corrupted_backup_rejected(self):
        target = self.make_backup()
        target.write_bytes(b"this is not a valid sqlite database" * 10)
        os.chmod(target, 0o600)
        self.write_config()
        with mock.patch.object(
            offsite_backup.subprocess, "run", side_effect=AssertionError("must not run")
        ):
            code, out, err = self.run_main(
                ["--check", "--config", str(self.conf), "--backup-dir", str(self.bdir)]
            )
        self.assertNotEqual(code, 0)
        self.assertIn("完整性校验失败", err)
        self.assertNotIn("检查通过", out)

    def test_insecure_backup_permissions_rejected(self):
        target = self.make_backup()
        os.chmod(target, 0o644)
        self.write_config()
        with self.assertRaises(offsite_backup.CheckError) as ctx:
            offsite_backup.run_check(
                config_path=self.conf, backup_dir=self.bdir, out=io.StringIO()
            )
        self.assertIn("权限过宽", str(ctx.exception))

    def test_missing_or_empty_backup_dir_rejected(self):
        self.write_config()
        with self.assertRaises(offsite_backup.CheckError) as ctx:
            offsite_backup.run_check(
                config_path=self.conf, backup_dir=self.bdir, out=io.StringIO()
            )
        self.assertIn("没有 YYYY-MM-DD.db", str(ctx.exception))

        self.bdir.mkdir(mode=0o700)
        with self.assertRaises(offsite_backup.CheckError):
            offsite_backup.run_check(
                config_path=self.conf, backup_dir=self.bdir, out=io.StringIO()
            )

    def test_symlink_backup_rejected(self):
        target = self.make_backup()
        link = self.root / "link.db"
        link.symlink_to(target)
        self.write_config()
        with self.assertRaises(offsite_backup.CheckError) as ctx:
            offsite_backup.run_check(
                config_path=self.conf,
                backup_file=link,
                backup_dir=self.bdir,
                out=io.StringIO(),
            )
        self.assertIn("符号链接", str(ctx.exception))

    def test_insecure_directory_only_warns(self):
        self.make_backup()
        os.chmod(self.bdir, 0o755)
        self.write_config()
        buf = io.StringIO()
        result = offsite_backup.run_check(
            config_path=self.conf, backup_dir=self.bdir, out=buf
        )
        self.assertIn("警告", buf.getvalue())
        self.assertIn("建议 0700", result["backup"]["dir_warning"])

    def test_check_does_not_require_executable_installed(self):
        self.make_backup()
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket",
                "OFFSITE_COMMAND=definitely-not-installed-cli copy {backup_file} {target}",
            ]
        )
        code, out, err = self.run_main(
            ["--check", "--config", str(self.conf), "--backup-dir", str(self.bdir)]
        )
        self.assertEqual(code, 0, err)
        self.assertIn("未在 PATH 中找到", out)
        self.assertIn("检查通过", out)


class TestExecuteMocked(OffsiteBase):
    def _configure_with_env(self) -> None:
        self.write_env_file(FAKE_SECRET)
        self.write_config(
            [
                "OFFSITE_BACKEND=rclone",
                "OFFSITE_TARGET=offsite-test:bucket/prefix",
                "OFFSITE_COMMAND=fake-rclone copy {backup_file} {target}",
                f"OFFSITE_ENV_FILE={self.env_file}",
                "OFFSITE_TIMEOUT=120",
            ]
        )

    def test_execute_requires_config(self):
        self.make_backup()
        with self.assertRaises(offsite_backup.ConfigError):
            offsite_backup.run_execute(
                config_path=self.root / "missing.conf",
                backup_dir=self.bdir,
                out=io.StringIO(),
            )

    def test_execute_with_mocked_subprocess_never_leaks_secret(self):
        target = self.make_backup()
        self._configure_with_env()
        before = snapshot_tree(self.root)
        buf = io.StringIO()
        completed = subprocess.CompletedProcess(args=["fake-rclone"], returncode=0)
        with mock.patch.object(
            offsite_backup.shutil, "which", return_value="/usr/bin/fake-rclone"
        ) as which_mock, mock.patch.object(
            offsite_backup.subprocess, "run", return_value=completed
        ) as run_mock:
            result = offsite_backup.run_execute(
                config_path=self.conf, backup_dir=self.bdir, out=buf
            )
        text = buf.getvalue()
        which_mock.assert_called_once_with("fake-rclone")
        run_mock.assert_called_once()
        call_args, call_kwargs = run_mock.call_args
        argv = call_args[0]
        self.assertEqual(argv[0], "fake-rclone")
        self.assertEqual(argv[1], "copy")
        self.assertEqual(argv[2], str(target.resolve()))
        self.assertEqual(argv[3], "offsite-test:bucket/prefix")
        self.assertIs(call_kwargs["shell"], False)
        self.assertEqual(call_kwargs["timeout"], 120)
        self.assertIs(call_kwargs["check"], False)
        self.assertIn("FAKE_TOKEN", call_kwargs["env"])
        self.assertEqual(call_kwargs["env"]["FAKE_TOKEN"], "unit-test-secret-value-not-real")
        self.assertEqual(result["returncode"], 0)
        self.assertNotIn("unit-test-secret-value", text)
        self.assertNotIn("FAKE_TOKEN", text)
        self.assertIn("外部命令执行完成", text)
        self.assertIn("未删除本地备份", text)
        # 子进程是 mock 的，本地目录不应被脚本修改（除测试自身无变化）
        self.assertEqual(before, snapshot_tree(self.root))

    def test_execute_nonzero_exit_reports_failure(self):
        self.make_backup()
        self._configure_with_env()
        completed = subprocess.CompletedProcess(args=["fake-rclone"], returncode=3)
        with mock.patch.object(
            offsite_backup.shutil, "which", return_value="/usr/bin/fake-rclone"
        ), mock.patch.object(
            offsite_backup.subprocess, "run", return_value=completed
        ):
            with self.assertRaises(offsite_backup.ExecuteError) as ctx:
                offsite_backup.run_execute(
                    config_path=self.conf, backup_dir=self.bdir, out=io.StringIO()
                )
        self.assertIn("退出码 3", str(ctx.exception))

    def test_execute_missing_executable_fails_before_subprocess(self):
        self.make_backup()
        self._configure_with_env()
        with mock.patch.object(
            offsite_backup.shutil, "which", return_value=None
        ), mock.patch.object(
            offsite_backup.subprocess, "run", side_effect=AssertionError("must not run")
        ):
            with self.assertRaises(offsite_backup.ExecuteError) as ctx:
                offsite_backup.run_execute(
                    config_path=self.conf, backup_dir=self.bdir, out=io.StringIO()
                )
        self.assertIn("找不到外部命令", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
