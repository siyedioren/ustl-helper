#!/usr/bin/env python3
"""server/import_exams.py 的本地边界测试（仅标准库 unittest，临时目录，不触碰生产数据）。"""

import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
SCRIPT = SERVER_DIR / "import_exams.py"
DEFAULT_SOURCE = SERVER_DIR.parent / "cloudfunctions" / "dataInit" / "index.js"

sys.path.insert(0, str(SERVER_DIR))
import import_exams  # noqa: E402

SEED_NAMES = {
    "英语四六级（上半年）",
    "英语四六级（下半年）",
    "全国计算机等级考试",
    "考研初试",
}


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(SERVER_DIR),
    )


def parse_stats(output):
    match = re.search(
        r"source=(\d+) inserted=(\d+) updated=(\d+) unchanged=(\d+) kept=(\d+)",
        output,
    )
    if not match:
        raise AssertionError(f"无法从输出解析统计: {output!r}")
    keys = ["source", "inserted", "updated", "unchanged", "kept"]
    return dict(zip(keys, (int(x) for x in match.groups())))


def read_rows(db_path):
    con = sqlite3.connect(db_path)
    try:
        return con.execute(
            "SELECT name, month, day, sort FROM exams ORDER BY sort, name"
        ).fetchall()
    finally:
        con.close()


class ImportExamsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.db = self.tmp / "campus.db"

    def tearDown(self):
        self._tmp.cleanup()

    def write_json(self, name, data):
        path = self.tmp / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def test_default_seed_and_dry_run_does_not_create_db(self):
        proc = run_cli("--db", str(self.db), "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("[dry-run]", proc.stdout)
        self.assertEqual(
            parse_stats(proc.stdout),
            {"source": 4, "inserted": 4, "updated": 0, "unchanged": 0, "kept": 0},
        )
        self.assertFalse(self.db.exists())
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), [])

        seed = import_exams.load_exams(DEFAULT_SOURCE)
        self.assertEqual(len(seed), 4)
        self.assertEqual({item["name"] for item in seed}, SEED_NAMES)

    def test_first_import_then_repeat_is_idempotent(self):
        first = run_cli("--db", str(self.db))
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(
            parse_stats(first.stdout),
            {"source": 4, "inserted": 4, "updated": 0, "unchanged": 0, "kept": 0},
        )
        rows = read_rows(self.db)
        self.assertEqual(len(rows), 4)
        self.assertEqual({row[0] for row in rows}, SEED_NAMES)

        second = run_cli("--db", str(self.db))
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(
            parse_stats(second.stdout),
            {"source": 4, "inserted": 0, "updated": 0, "unchanged": 4, "kept": 0},
        )
        self.assertEqual(read_rows(self.db), rows)

    def test_changed_value_kept_by_default_then_replace_updates(self):
        self.assertEqual(run_cli("--db", str(self.db)).returncode, 0)
        con = sqlite3.connect(self.db)
        try:
            con.execute("UPDATE exams SET month=7 WHERE name='考研初试'")
            con.commit()
        finally:
            con.close()

        default = run_cli("--db", str(self.db))
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(
            parse_stats(default.stdout),
            {"source": 4, "inserted": 0, "updated": 0, "unchanged": 3, "kept": 1},
        )
        kept = dict((row[0], row) for row in read_rows(self.db))
        self.assertEqual(kept["考研初试"][1], 7)

        replaced = run_cli("--db", str(self.db), "--replace")
        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertEqual(
            parse_stats(replaced.stdout),
            {"source": 4, "inserted": 0, "updated": 1, "unchanged": 3, "kept": 0},
        )
        updated = dict((row[0], row) for row in read_rows(self.db))
        self.assertEqual(updated["考研初试"], ("考研初试", 12, 21, 4))

        again = run_cli("--db", str(self.db), "--replace")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(
            parse_stats(again.stdout),
            {"source": 4, "inserted": 0, "updated": 0, "unchanged": 4, "kept": 0},
        )

    def test_dry_run_plans_against_existing_db_without_writing(self):
        self.assertEqual(run_cli("--db", str(self.db)).returncode, 0)
        con = sqlite3.connect(self.db)
        try:
            con.execute("UPDATE exams SET month=7 WHERE name='考研初试'")
            con.commit()
        finally:
            con.close()
        before = read_rows(self.db)

        dry = run_cli("--db", str(self.db), "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertEqual(
            parse_stats(dry.stdout),
            {"source": 4, "inserted": 0, "updated": 0, "unchanged": 3, "kept": 1},
        )

        dry_replace = run_cli("--db", str(self.db), "--dry-run", "--replace")
        self.assertEqual(dry_replace.returncode, 0, dry_replace.stderr)
        self.assertEqual(
            parse_stats(dry_replace.stdout),
            {"source": 4, "inserted": 0, "updated": 1, "unchanged": 3, "kept": 0},
        )
        self.assertEqual(read_rows(self.db), before)

    def test_existing_extra_rows_are_preserved(self):
        self.assertEqual(run_cli("--db", str(self.db)).returncode, 0)
        con = sqlite3.connect(self.db)
        try:
            con.execute("INSERT INTO exams(name, month, day, sort) VALUES('自定义考试', 3, 8, 9)")
            con.commit()
        finally:
            con.close()
        proc = run_cli("--db", str(self.db))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        names = {row[0] for row in read_rows(self.db)}
        self.assertIn("自定义考试", names)
        self.assertEqual(len(names), 5)

    def test_json_source_forms(self):
        items = [
            {"name": "测试考试甲", "month": 2, "day": 29, "sort": 2},
            {"name": "测试考试乙", "month": 8, "day": 31},
        ]
        for filename, payload in (
            ("list.json", items),
            ("exams.json", {"exams": items}),
            ("data.json", {"data": items}),
        ):
            with self.subTest(filename=filename):
                source = self.write_json(filename, payload)
                db = self.tmp / f"{filename}.db"
                proc = run_cli("--db", str(db), "--source", str(source))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(
                    parse_stats(proc.stdout),
                    {"source": 2, "inserted": 2, "updated": 0, "unchanged": 0, "kept": 0},
                )
                rows = dict((row[0], row) for row in read_rows(db))
                self.assertEqual(rows["测试考试甲"], ("测试考试甲", 2, 29, 2))
                # 缺省 sort 按顺序补 1、2
                self.assertEqual(rows["测试考试乙"], ("测试考试乙", 8, 31, 2))

    def test_invalid_sources_are_rejected_without_touching_db(self):
        bad_cases = [
            ("bad_date.json", [{"name": "A", "month": 2, "day": 30, "sort": 1}], "日期不存在"),
            ("bad_month.json", [{"name": "A", "month": 13, "day": 1, "sort": 1}], "month 无效"),
            ("bad_day.json", [{"name": "A", "month": 4, "day": 0, "sort": 1}], "day 无效"),
            ("bad_day2.json", [{"name": "A", "month": 4, "day": 31, "sort": 1}], "日期不存在"),
            ("string_month.json", [{"name": "A", "month": "6", "day": 1, "sort": 1}], "month 无效"),
            (
                "dup_name.json",
                [
                    {"name": "A", "month": 1, "day": 1, "sort": 1},
                    {"name": "A", "month": 2, "day": 2, "sort": 2},
                ],
                "名称重复",
            ),
            ("missing_name.json", [{"month": 1, "day": 1, "sort": 1}], "name 无效"),
            ("blank_name.json", [{"name": "  ", "month": 1, "day": 1, "sort": 1}], "name 无效"),
            ("long_name.json", [{"name": "名" * 101, "month": 1, "day": 1, "sort": 1}], "name 无效"),
            ("bad_sort.json", [{"name": "A", "month": 1, "day": 1, "sort": -1}], "sort 无效"),
            ("not_object.json", ["A"], "不是对象"),
            ("empty.json", [], "没有考试数据"),
            ("bad_root.json", {"other": []}, "必须是考试对象数组"),
        ]
        self.assertEqual(run_cli("--db", str(self.db)).returncode, 0)
        before = read_rows(self.db)
        for filename, payload, message in bad_cases:
            with self.subTest(filename=filename):
                source = self.write_json(filename, payload)
                proc = run_cli("--db", str(self.db), "--source", str(source))
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn(message, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(read_rows(self.db), before)

    def test_invalid_json_and_missing_source_rejected(self):
        broken = self.tmp / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        proc = run_cli("--db", str(self.db), "--source", str(broken), "--dry-run")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(self.db.exists())

        missing = self.tmp / "nope.json"
        proc = run_cli("--db", str(self.db), "--source", str(missing), "--dry-run")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("数据源不存在", proc.stderr)
        self.assertFalse(self.db.exists())

    def test_var_path_rejected_without_allow_var(self):
        target = Path("/var/tmp/ustl-import-should-not-exist.db")
        proc = run_cli("--db", str(target), "--dry-run")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("拒绝写入 /var", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertFalse(target.exists())

        proc = run_cli("--db", "/var/../var/tmp/ustl-import-should-not-exist.db")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("拒绝写入 /var", proc.stderr)

        # 仅验证路径判定：allow_var=True 时放行，但不写入任何文件
        self.assertEqual(
            import_exams.check_target(target, True),
            target.resolve(),
        )
        self.assertFalse(target.exists())

    def test_missing_db_argument_rejected(self):
        proc = run_cli("--dry-run")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--db", proc.stderr)

    def test_existing_schema_mismatch_rejected_cleanly(self):
        con = sqlite3.connect(self.db)
        try:
            con.execute("CREATE TABLE exams(name TEXT PRIMARY KEY)")
            con.execute("INSERT INTO exams(name) VALUES('旧数据')")
            con.commit()
        finally:
            con.close()

        for extra in ([], ["--dry-run"]):
            with self.subTest(extra=extra):
                proc = run_cli("--db", str(self.db), *extra)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertIn("已有 exams 表结构不匹配", proc.stderr)
                self.assertIn("month", proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
        con = sqlite3.connect(self.db)
        try:
            columns = [row[1] for row in con.execute("PRAGMA table_info(exams)")]
            rows = con.execute("SELECT name FROM exams").fetchall()
        finally:
            con.close()
        self.assertEqual(columns, ["name"])
        self.assertEqual(rows, [("旧数据",)])

    def test_dry_run_reads_db_with_special_chars_in_path(self):
        db = self.tmp / "campus test #1%.db"
        proc = run_cli("--db", str(db))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = run_cli("--db", str(db), "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            parse_stats(proc.stdout),
            {"source": 4, "inserted": 0, "updated": 0, "unchanged": 4, "kept": 0},
        )


if __name__ == "__main__":
    unittest.main()
