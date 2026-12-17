#!/usr/bin/env python3
"""server/catalog.json 结构与 catalog.cjs 生成一致性的本地测试（仅标准库 unittest）。"""

import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

SERVER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SERVER_DIR.parent
CATALOG = SERVER_DIR / "catalog.json"
SCRIPT = SERVER_DIR / "catalog.cjs"
EXPECTED_KINDS = ["phone", "map", "life", "site", "term"]
PHONE_RE = re.compile(r"^\+?[0-9-]{5,20}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def esbuild_available():
    node = shutil.which("node")
    if not node:
        return False
    probe = subprocess.run(
        [
            node,
            "-e",
            "require.resolve('esbuild', {paths: [process.argv[1]]})",
            str(SERVER_DIR),
        ],
        capture_output=True,
    )
    return probe.returncode == 0


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class CatalogFileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(CATALOG.read_text(encoding="utf-8"))

    def test_top_level_structure(self):
        self.assertEqual(list(self.catalog.keys()), EXPECTED_KINDS)
        for kind, rows in self.catalog.items():
            self.assertIsInstance(rows, list, kind)
            self.assertGreater(len(rows), 0, kind)

    def test_entries_shape_and_unique_keys(self):
        for kind, rows in self.catalog.items():
            with self.subTest(kind=kind):
                keys = []
                for entry in rows:
                    self.assertIsInstance(entry, list)
                    self.assertEqual(len(entry), 3, entry)
                    key, label, value = entry
                    self.assertIsInstance(key, str)
                    self.assertTrue(key.strip(), entry)
                    self.assertIsInstance(label, str)
                    self.assertTrue(label.strip(), entry)
                    self.assertIsInstance(value, dict)
                    keys.append(key)
                self.assertEqual(len(keys), len(set(keys)), f"{kind} 存在重复 key")

    def test_phone_entries(self):
        for key, label, value in self.catalog["phone"]:
            self.assertEqual(key, label)
            self.assertEqual(set(value), {"phone"})
            self.assertIsInstance(value["phone"], str)
            self.assertRegex(value["phone"], PHONE_RE)

    def test_map_entries(self):
        for key, label, value in self.catalog["map"]:
            self.assertRegex(key, r"^\d+$")
            self.assertEqual(set(value), {"name", "latitude", "longitude"})
            self.assertEqual(label, value["name"])
            self.assertTrue(str(value["name"]).strip())
            self.assertTrue(is_number(value["latitude"]))
            self.assertTrue(is_number(value["longitude"]))
            self.assertTrue(-90 <= value["latitude"] <= 90)
            self.assertTrue(-180 <= value["longitude"] <= 180)

    def test_life_entries(self):
        for key, label, value in self.catalog["life"]:
            self.assertEqual(key, label)
            self.assertEqual(set(value), {"address", "latitude", "longitude"})
            self.assertTrue(str(value["address"]).strip())
            self.assertTrue(is_number(value["latitude"]))
            self.assertTrue(is_number(value["longitude"]))
            self.assertTrue(-90 <= value["latitude"] <= 90)
            self.assertTrue(-180 <= value["longitude"] <= 180)

    def test_site_entries(self):
        for key, label, value in self.catalog["site"]:
            self.assertEqual(key, label)
            self.assertEqual(set(value), {"url"})
            url = value["url"]
            self.assertIsInstance(url, str)
            parsed = urlparse(url)
            self.assertIn(parsed.scheme, ("http", "https"), url)
            self.assertTrue(parsed.hostname, url)
            self.assertIsNone(parsed.username, url)
            self.assertIsNone(parsed.password, url)

    def test_term_entries(self):
        for key, label, value in self.catalog["term"]:
            self.assertEqual(key, label)
            self.assertEqual(set(value), {"term", "startdata", "weekcount", "vacationstart"})
            self.assertEqual(value["term"], key)
            self.assertRegex(value["startdata"], DATE_RE)
            start = dt.date.fromisoformat(value["startdata"])
            self.assertEqual(start.weekday(), 0, f"{key} 开学日期不是周一")
            weekcount = value["weekcount"]
            vacationstart = value["vacationstart"]
            self.assertIs(type(weekcount), int)
            self.assertIs(type(vacationstart), int)
            self.assertTrue(1 <= vacationstart <= weekcount <= 36, (weekcount, vacationstart))

    def test_term_entries_match_official_calendar(self):
        expected = {
            "2025-2026学年第一学期": {"startdata": "2025-09-01", "weekcount": 26, "vacationstart": 21},
            "2025-2026学年第二学期": {"startdata": "2026-03-02", "weekcount": 26, "vacationstart": 21},
            "2026-2027学年第一学期": {"startdata": "2026-08-31", "weekcount": 26, "vacationstart": 21},
        }
        terms = {key: value for key, _, value in self.catalog["term"]}
        self.assertEqual(set(terms), set(expected))
        for key, fields in expected.items():
            with self.subTest(term=key):
                self.assertEqual({k: terms[key][k] for k in fields}, fields)


class CatalogScriptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not esbuild_available():
            raise unittest.SkipTest("未找到 node 或 esbuild，跳过脚本执行测试")

    def test_generated_output_matches_tracked_catalog_from_other_cwd(self):
        before = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out" / "catalog.json"
            proc = subprocess.run(
                [shutil.which("node"), str(SCRIPT), str(out)],
                capture_output=True,
                text=True,
                cwd=tmp,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.is_file())
            self.assertEqual(out.read_bytes(), CATALOG.read_bytes())
            generated = json.loads(out.read_text(encoding="utf-8"))
            tracked = json.loads(CATALOG.read_text(encoding="utf-8"))
            self.assertEqual(generated, tracked)
            self.assertEqual(list(generated.keys()), EXPECTED_KINDS)
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)

    def test_script_failure_is_reported_and_leaves_files_intact(self):
        before = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "blocker"
            blocker.write_text("x", encoding="utf-8")
            out = blocker / "catalog.json"
            proc = subprocess.run(
                [shutil.which("node"), str(SCRIPT), str(out)],
                capture_output=True,
                text=True,
                cwd=tmp,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("catalog 生成失败", proc.stderr)
            self.assertNotIn("\n    at ", proc.stderr)  # 输出应简洁，不是未捕获堆栈
            self.assertFalse(list(Path(tmp).rglob("*.tmp-*")))
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()
