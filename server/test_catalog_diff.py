#!/usr/bin/env python3
"""server/catalog_diff.py 的本地测试（仅标准库 unittest，只读/临时目录）。"""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import catalog_diff  # noqa: E402

CATALOG = SERVER_DIR / "catalog.json"
CALENDAR_SAMPLE = SERVER_DIR / "catalog_candidate_calendar.example.json"
DIRECTORY_SAMPLE = SERVER_DIR / "catalog_candidate_directory.example.json"


def run_main(args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = catalog_diff.main(args)
    return code, stdout.getvalue(), stderr.getvalue()


def load_catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def term_entry(name, startdata, weekcount, vacationstart):
    return [name, name, {
        "term": name,
        "startdata": startdata,
        "weekcount": weekcount,
        "vacationstart": vacationstart,
    }]


class CatalogDiffValidationTest(unittest.TestCase):
    def test_tracked_catalog_validates_and_diff_is_empty(self):
        data = load_catalog()
        entries, pending, errors, warnings = catalog_diff.validate_document(
            data, "基准", allow_pending=False
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(pending, [])
        catalog_diff.check_term_overlaps(entries["term"], "基准", errors)
        self.assertEqual(errors, [])
        self.assertEqual({k: len(v) for k, v in entries.items()}, {
            "phone": 4, "map": 84, "life": 5, "site": 21, "term": 3,
        })

        before = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        code, out, err = run_main([str(CATALOG)])
        self.assertEqual(code, 0, err)
        self.assertIn("状态: 通过", out)
        self.assertIn("新增 0，删除 0，变更 0", out)
        self.assertNotIn("[错误]", out)
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)

    def test_example_samples_pass_and_report_pending(self):
        before = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        code, out, err = run_main([str(CALENDAR_SAMPLE)])
        self.assertEqual(code, 0, err)
        self.assertIn("状态: 通过", out)
        self.assertIn("term（校历）: 基准 3 条，候选 4 条；新增 1，删除 0，变更 0", out)
        self.assertIn("示例学期（校验演示，非真实校历，勿发布）", out)
        self.assertIn("待确认 1", out)
        self.assertIn("2026-2027学年第二学期", out)
        self.assertIn("候选未提供，保持不变", out)

        code, out, err = run_main([str(DIRECTORY_SAMPLE)])
        self.assertEqual(code, 0, err)
        self.assertIn("site（网站）: 基准 21 条，候选 22 条；新增 1", out)
        self.assertIn("示例网站（校验演示，勿发布）", out)
        self.assertIn("待确认 4", out)
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)

    def test_term_date_and_range_errors(self):
        data = {
            "term": [
                term_entry("坏日期", "2026-02-30", 20, 19),
                term_entry("非周一", "2026-09-08", 20, 19),
                term_entry("范围倒置", "2026-09-07", 10, 11),
                term_entry("周数过大", "2026-09-07", 37, 19),
                ["坏类型", "坏类型", {
                    "term": "坏类型", "startdata": "2026-09-07",
                    "weekcount": 20.0, "vacationstart": True,
                }],
                ["字段不齐", "字段不齐", {
                    "term": "字段不齐", "startdata": "2026-09-07", "weekcount": 20,
                }],
                ["名称不符", "名称不符", {
                    "term": "另一个学期", "startdata": "2026-09-07",
                    "weekcount": 20, "vacationstart": 19,
                }],
                term_entry("重复", "2026-09-07", 20, 19),
                term_entry("重复", "2026-09-07", 20, 19),
            ]
        }
        _, _, errors, _ = catalog_diff.validate_document(
            data, "候选", allow_pending=True
        )
        text = "\n".join(errors)
        self.assertIn("不是合法日期", text)
        self.assertIn("必须是周一", text)
        self.assertIn("1 <= vacationstart <= weekcount <= 36", text)
        self.assertIn("weekcount 必须是整数", text)
        self.assertIn("vacationstart 必须是整数", text)
        self.assertIn("缺少字段", text)
        self.assertIn("term 必须等于 key", text)
        self.assertIn("重复 key", text)

    def test_term_overlap_and_adjacent_terms(self):
        overlapping = {
            "term": [
                term_entry("A", "2027-02-22", 20, 19),
                term_entry("B", "2027-06-28", 5, 4),
            ]
        }
        entries, _, errors, _ = catalog_diff.validate_document(
            overlapping, "候选", allow_pending=True
        )
        catalog_diff.check_term_overlaps(entries["term"], "候选", errors)
        self.assertTrue(any("学期时间重叠" in item for item in errors), errors)

        adjacent = {
            "term": [
                term_entry("A", "2027-02-22", 20, 19),
                term_entry("B", "2027-07-12", 5, 4),
            ]
        }
        entries, _, errors, _ = catalog_diff.validate_document(
            adjacent, "候选", allow_pending=True
        )
        catalog_diff.check_term_overlaps(entries["term"], "候选", errors)
        self.assertEqual(errors, [])

    def test_directory_field_errors(self):
        data = {
            "phone": [
                ["电话一", "电话一", {"phone": "bad"}],
                ["电话二", "电话二", {"phone": "123", "extra": "x"}],
                ["电话三", "电话三", {"phone": "12345"}],
                ["电话三", "电话三", {"phone": "67890"}],
            ],
            "site": [
                ["坏协议", "坏协议", {"url": "ftp://example.com/"}],
                ["带凭据", "带凭据", {"url": "https://user:pass@example.com/"}],
                ["无主机", "无主机", {"url": "https://"}],
            ],
            "map": [
                ["abc", "地点", {"name": "地点", "latitude": 41.1, "longitude": 123.0}],
                ["1", "地点", {"name": "另一地点", "latitude": 91, "longitude": -181}],
                ["2", "布尔", {"name": "布尔", "latitude": True, "longitude": 123}],
            ],
            "life": [
                ["周边", "名称不一致", {"address": "地址", "latitude": 41.1, "longitude": 123.0}],
                ["周边二", "周边二", {"address": "", "latitude": 41.1, "longitude": 123.0}],
            ],
            "term": [],
            "unknown": [],
            "pending": [
                {"kind": "nope", "title": "标题", "status": "待确认"},
                {"kind": "term", "title": "", "status": ""},
                {"kind": "term", "title": "可接受", "status": "待确认", "source": "待核实"},
            ],
        }
        _, pending, errors, _ = catalog_diff.validate_document(
            data, "候选", allow_pending=True
        )
        text = "\n".join(errors)
        self.assertIn("phone 格式或长度无效", text)
        self.assertIn("多余字段 extra", text)
        self.assertIn("重复 key", text)
        self.assertIn("以 http:// 或 https:// 开头", text)
        self.assertIn("不能包含用户名或密码", text)
        self.assertIn("缺少主机名", text)
        self.assertIn("key 必须是数字编号", text)
        self.assertIn("label 必须等于 value.name", text)
        self.assertIn("超出范围 [-90, 90]", text)
        self.assertIn("超出范围 [-180, 180]", text)
        self.assertIn("latitude 必须是有限数字", text)
        self.assertIn("key 与 label 必须一致", text)
        self.assertIn("address 必须是非空", text)
        self.assertIn("不能为空数组", text)
        self.assertIn("未知顶层字段", text)
        self.assertIn("kind 必须是", text)
        self.assertIn("title 必须是非空字符串", text)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["title"], "可接受")

    def test_diff_added_removed_changed_and_order(self):
        base = [
            {"key": "a", "label": "a", "value": {"x": 1}},
            {"key": "b", "label": "b", "value": {"x": 2}},
            {"key": "c", "label": "c", "value": {"x": 3}},
        ]
        cand = [
            {"key": "c", "label": "c", "value": {"x": 3}},
            {"key": "b", "label": "B", "value": {"x": 20}},
            {"key": "d", "label": "d", "value": {"x": 4}},
        ]
        diff = catalog_diff.diff_kind(base, cand)
        self.assertEqual([e["key"] for e in diff["added"]], ["d"])
        self.assertEqual([e["key"] for e in diff["removed"]], ["a"])
        self.assertEqual([e["key"] for e in diff["changed"]], ["b"])
        self.assertTrue(diff["order_changed"])
        change = diff["changed"][0]
        self.assertTrue(change["label_changed"])
        self.assertIn("x: 2 -> 20", change["value_diffs"])

    def test_main_reports_partial_changed_diff(self):
        catalog = load_catalog()
        terms = []
        for key, label, value in catalog["term"]:
            value = dict(value)
            if key == "2025-2026学年第一学期":
                value["weekcount"] = 21
            terms.append([key, label, value])
        with tempfile.TemporaryDirectory() as tmp:
            cand_path = Path(tmp) / "candidate.json"
            cand_path.write_text(
                json.dumps({"term": terms}, ensure_ascii=False), encoding="utf-8"
            )
            code, out, err = run_main([str(cand_path)])
        self.assertEqual(code, 0, err)
        self.assertIn("变更 1", out)
        self.assertIn("2025-2026学年第一学期", out)
        self.assertIn("weekcount: 26 -> 21", out)
        self.assertIn("候选未提供，保持不变", out)

    def test_output_path_safety_and_temp_output(self):
        before = hashlib.sha256(CATALOG.read_bytes()).hexdigest()

        code, _, err = run_main([str(CALENDAR_SAMPLE), "--output", str(CATALOG)])
        self.assertEqual(code, 2)
        self.assertIn("拒绝写入仓库内路径", err)
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)

        forbidden = SERVER_DIR / "should-not-be-created-report.txt"
        try:
            code, _, err = run_main([str(CALENDAR_SAMPLE), "--output", str(forbidden)])
            self.assertEqual(code, 2)
            self.assertIn("拒绝写入仓库内路径", err)
            self.assertFalse(forbidden.exists())
        finally:
            if forbidden.exists():
                forbidden.unlink()

        code, _, err = run_main(
            [str(CALENDAR_SAMPLE), "--output", "/var/tmp/catalog-report-test.txt"]
        )
        self.assertEqual(code, 2)
        self.assertIn("拒绝写入 /var 路径", err)

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "nested" / "report.txt"
            code, out, err = run_main(
                [str(CALENDAR_SAMPLE), "--output", str(out_path)]
            )
            self.assertEqual(code, 0, err)
            self.assertTrue(out_path.is_file())
            saved = out_path.read_text(encoding="utf-8")
            self.assertIn("待确认 1", saved)
            self.assertIn(f"报告已写入: {out_path}", out)
        self.assertEqual(hashlib.sha256(CATALOG.read_bytes()).hexdigest(), before)

    def test_invalid_candidate_exit_code_and_json_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({
                "term": [term_entry("非周一", "2026-09-08", 20, 19)]
            }, ensure_ascii=False), encoding="utf-8")
            code, out, _ = run_main([str(bad)])
            self.assertEqual(code, 1)
            self.assertIn("状态: 未通过", out)
            self.assertIn("[错误]", out)

            malformed = Path(tmp) / "malformed.json"
            malformed.write_text("{bad json", encoding="utf-8")
            code, _, err = run_main([str(malformed)])
            self.assertEqual(code, 2)
            self.assertIn("JSON 解析失败", err)

            duplicate_field = Path(tmp) / "dup-field.json"
            duplicate_field.write_text('{"term": [], "term": []}', encoding="utf-8")
            code, _, err = run_main([str(duplicate_field)])
            self.assertEqual(code, 2)
            self.assertIn("重复字段", err)

            nan_file = Path(tmp) / "nan.json"
            nan_file.write_text(
                '{"life": [["x", "x", {"address": "a", "latitude": NaN, "longitude": 1}]]}',
                encoding="utf-8",
            )
            code, _, err = run_main([str(nan_file)])
            self.assertEqual(code, 2)
            self.assertIn("非有限数值", err)

            missing = Path(tmp) / "missing.json"
            code, _, err = run_main([str(missing)])
            self.assertEqual(code, 2)
            self.assertIn("候选文件不存在", err)


if __name__ == "__main__":
    unittest.main()
