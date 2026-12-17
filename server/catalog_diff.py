#!/usr/bin/env python3
"""校历/名录候选 JSON 只读校验与差异报告工具（仅标准库）。

用法：
    python3 server/catalog_diff.py <候选.json>
    python3 server/catalog_diff.py <候选.json> --output /tmp/catalog-report.txt

候选格式与 server/catalog.json 相同：顶层是 phone/map/life/site/term 的子集或全部，
每个类别是 [key, label, value] 数组。出现过的类别视为该类别的完整目标列表，
可以与基准做新增/删除/变更差异；未出现的类别视为保持不变。
顶层以下划线开头的字段（如 _note）作为备注忽略；可选 pending 数组用于记录
“待确认”的候选事项（必须含 kind/title/status，可选 source/note），不参与数据校验与差异。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

SERVER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SERVER_DIR.parent
DEFAULT_BASE = SERVER_DIR / "catalog.json"
VAR_ROOT = Path("/var").resolve()

KINDS = ("phone", "map", "life", "site", "term")
KIND_LABELS = {
    "phone": "电话簿",
    "map": "校园地图",
    "life": "周边生活",
    "site": "网站",
    "term": "校历",
}
PHONE_RE = re.compile(r"^\+?[0-9-]{5,20}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAP_KEY_RE = re.compile(r"^\d+$")
WEEKDAY_CN = "一二三四五六日"


class DuplicateFieldError(ValueError):
    """JSON 对象中出现重复字段。"""


def _no_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateFieldError(f"JSON 对象存在重复字段: {key!r}")
        result[key] = value
    return result


def _reject_constant(token):
    raise ValueError(f"JSON 包含不允许的非有限数值: {token}")


def load_json_readonly(path: Path):
    """只读加载 JSON 并返回 (数据, 文件内容的 sha256)。"""
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} 不是有效的 UTF-8 文本: {exc}") from None
    try:
        data = json.loads(
            text,
            object_pairs_hook=_no_duplicate_pairs,
            parse_constant=_reject_constant,
        )
    except DuplicateFieldError as exc:
        raise ValueError(f"{path} JSON 无效: {exc}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path} JSON 解析失败: {exc.msg}（第 {exc.lineno} 行第 {exc.colno} 列）"
        ) from None
    except ValueError as exc:
        raise ValueError(f"{path} JSON 无效: {exc}") from None
    return data, digest


def is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _exact_keys(value: dict, expected: set, loc: str, errors: list):
    actual = set(value)
    if actual == expected:
        return
    parts = []
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing:
        parts.append("缺少字段 " + ",".join(missing))
    if extra:
        parts.append("多余字段 " + ",".join(extra))
    errors.append(f"{loc} 字段不符合要求（{'；'.join(parts)}）")


def _validate_value(
    kind: str,
    key: str,
    key_ok: bool,
    label: str,
    label_ok: bool,
    value,
    loc: str,
    errors: list,
):
    if not isinstance(value, dict):
        errors.append(f"{loc} value 必须是 JSON 对象")
        return

    if kind == "phone":
        _exact_keys(value, {"phone"}, loc, errors)
        phone = value.get("phone")
        if not isinstance(phone, str) or not phone.strip() or phone != phone.strip():
            errors.append(f"{loc} phone 必须是非空且无首尾空白的字符串")
        elif len(phone) > 20 or not PHONE_RE.fullmatch(phone):
            errors.append(f"{loc} phone 格式或长度无效（须匹配 ^\\+?[0-9-]{{5,20}}$ 且长度 ≤20）")
        return

    if kind == "site":
        _exact_keys(value, {"url"}, loc, errors)
        url = value.get("url")
        if not isinstance(url, str) or not url.strip() or url != url.strip():
            errors.append(f"{loc} url 必须是非空且无首尾空白的字符串")
            return
        if len(url) > 300:
            errors.append(f"{loc} url 长度超过 300")
        try:
            parsed = urlparse(url)
            host = parsed.hostname
        except ValueError:
            errors.append(f"{loc} url 解析失败: {url!r}")
            return
        if parsed.scheme not in ("http", "https"):
            errors.append(f"{loc} url 必须以 http:// 或 https:// 开头: {url!r}")
        if not host:
            errors.append(f"{loc} url 缺少主机名: {url!r}")
        if parsed.username is not None or parsed.password is not None:
            errors.append(f"{loc} url 不能包含用户名或密码: {url!r}")
        return

    if kind == "map":
        _exact_keys(value, {"name", "latitude", "longitude"}, loc, errors)
        if key_ok and not MAP_KEY_RE.fullmatch(key):
            errors.append(f"{loc} map 的 key 必须是数字编号: {key!r}")
        name = value.get("name")
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            errors.append(f"{loc} name 必须是非空且无首尾空白的字符串")
        else:
            if len(name) > 150:
                errors.append(f"{loc} name 长度超过 150")
            if label_ok and label != name:
                errors.append(f"{loc} label 必须等于 value.name（{label!r} != {name!r}）")
        _validate_coordinates(value, loc, errors)
        return

    if kind == "life":
        _exact_keys(value, {"address", "latitude", "longitude"}, loc, errors)
        address = value.get("address")
        if not isinstance(address, str) or not address.strip() or address != address.strip():
            errors.append(f"{loc} address 必须是非空且无首尾空白的字符串")
        elif len(address) > 150:
            errors.append(f"{loc} address 长度超过 150")
        _validate_coordinates(value, loc, errors)
        return

    if kind == "term":
        _exact_keys(
            value, {"term", "startdata", "weekcount", "vacationstart"}, loc, errors
        )
        term = value.get("term")
        if not isinstance(term, str) or not term.strip() or term != term.strip():
            errors.append(f"{loc} term 必须是非空且无首尾空白的字符串")
        else:
            if len(term) > 40:
                errors.append(f"{loc} term 长度超过 40")
            if key_ok and term != key:
                errors.append(f"{loc} term 必须等于 key（{term!r} != {key!r}）")
        startdata = value.get("startdata")
        if not isinstance(startdata, str) or not DATE_RE.fullmatch(startdata):
            errors.append(f"{loc} startdata 必须是 YYYY-MM-DD 格式的字符串")
        else:
            try:
                start = dt.date.fromisoformat(startdata)
            except ValueError:
                errors.append(f"{loc} startdata 不是合法日期: {startdata!r}")
            else:
                if start.weekday() != 0:
                    errors.append(
                        f"{loc} startdata 必须是周一（{startdata} 是周{WEEKDAY_CN[start.weekday()]}）"
                    )
        weekcount = value.get("weekcount")
        vacationstart = value.get("vacationstart")
        wc_ok = type(weekcount) is int
        vs_ok = type(vacationstart) is int
        if not wc_ok:
            errors.append(f"{loc} weekcount 必须是整数: {weekcount!r}")
        if not vs_ok:
            errors.append(f"{loc} vacationstart 必须是整数: {vacationstart!r}")
        if wc_ok and vs_ok and not (1 <= vacationstart <= weekcount <= 36):
            errors.append(
                f"{loc} 必须满足 1 <= vacationstart <= weekcount <= 36"
                f"（weekcount={weekcount}, vacationstart={vacationstart}）"
            )
        return

    errors.append(f"{loc} 不支持的类别: {kind}")


def _validate_coordinates(value: dict, loc: str, errors: list):
    for field, limit in (("latitude", 90), ("longitude", 180)):
        coord = value.get(field)
        if not is_number(coord):
            errors.append(f"{loc} {field} 必须是有限数字: {coord!r}")
        elif not -limit <= coord <= limit:
            errors.append(f"{loc} {field} 超出范围 [-{limit}, {limit}]: {coord!r}")


def validate_document(data, prefix: str, allow_pending: bool):
    """校验一个 catalog 形状的文档。

    返回 (entries, pending, errors, warnings)。entries 仅包含文档中实际出现的类别，
    每项为 {key,label,value,index}，重复 key 只保留首次出现项供差异展示。
    """
    errors = []
    warnings = []
    entries = {}
    pending = []

    if not isinstance(data, dict):
        errors.append(f"{prefix}顶层必须是 JSON 对象")
        return entries, pending, errors, warnings

    for top_key in data:
        if top_key in KINDS or top_key == "pending" or top_key.startswith("_"):
            continue
        errors.append(f"{prefix}包含未知顶层字段: {top_key!r}")

    provided = [kind for kind in KINDS if kind in data]
    if not provided:
        errors.append(f"{prefix}未包含任何数据类别（允许: {', '.join(KINDS)}）")

    for kind in KINDS:
        if kind not in data:
            continue
        rows = data[kind]
        if not isinstance(rows, list):
            errors.append(f"{prefix}.{kind} 必须是数组")
            continue
        entries[kind] = []
        if not rows:
            errors.append(f"{prefix}.{kind} 不能为空数组（不允许清空整个类别）")
            continue
        seen = {}
        for index, raw in enumerate(rows):
            loc = f"{prefix}.{kind}[{index}]"
            if not isinstance(raw, list) or len(raw) != 3:
                errors.append(f"{loc} 条目必须是 [key, label, value] 三元数组")
                continue
            key, label, value = raw
            key_ok = (
                isinstance(key, str) and bool(key.strip()) and key == key.strip()
            )
            label_ok = (
                isinstance(label, str) and bool(label.strip()) and label == label.strip()
            )
            if not key_ok:
                errors.append(
                    f"{loc} key 必须是非空且无首尾空白的字符串: {key!r}"
                )
            if not label_ok:
                errors.append(
                    f"{loc} label 必须是非空且无首尾空白的字符串: {label!r}"
                )
            duplicate = key_ok and key in seen
            if duplicate:
                errors.append(
                    f"{loc} 重复 key {key!r}（首次出现于 {prefix}.{kind}[{seen[key]}]）"
                )
            elif key_ok:
                seen[key] = index

            if (
                kind in ("phone", "site", "life", "term")
                and key_ok
                and label_ok
                and key != label
            ):
                errors.append(
                    f"{loc} key 与 label 必须一致: {key!r} != {label!r}"
                )

            _validate_value(
                kind,
                key if isinstance(key, str) else "",
                key_ok,
                label if isinstance(label, str) else "",
                label_ok,
                value,
                loc,
                errors,
            )
            if key_ok and not duplicate:
                entries[kind].append(
                    {
                        "key": key,
                        "label": label if isinstance(label, str) else "",
                        "value": value,
                        "index": index,
                    }
                )

    if "pending" in data:
        if not allow_pending:
            errors.append(f"{prefix}不允许 pending 字段")
        else:
            raw_pending = data["pending"]
            if not isinstance(raw_pending, list):
                errors.append(f"{prefix}.pending 必须是数组")
            else:
                for index, item in enumerate(raw_pending):
                    loc = f"{prefix}.pending[{index}]"
                    if not isinstance(item, dict):
                        errors.append(f"{loc} 必须是对象")
                        continue
                    for item_key in item:
                        if item_key not in ("kind", "title", "status", "source", "note"):
                            errors.append(f"{loc} 包含未知字段: {item_key!r}")
                    kind = item.get("kind")
                    if kind not in KINDS:
                        errors.append(
                            f"{loc} kind 必须是 {', '.join(KINDS)} 之一: {kind!r}"
                        )
                    title = item.get("title")
                    if not isinstance(title, str) or not title.strip():
                        errors.append(f"{loc} title 必须是非空字符串")
                    status = item.get("status")
                    if not isinstance(status, str) or not status.strip():
                        errors.append(f"{loc} status 必须是非空字符串")
                    for optional_key in ("source", "note"):
                        if optional_key in item and not isinstance(
                            item[optional_key], str
                        ):
                            errors.append(f"{loc} {optional_key} 必须是字符串")
                    if (
                        kind in KINDS
                        and isinstance(title, str)
                        and title.strip()
                        and isinstance(status, str)
                        and status.strip()
                    ):
                        pending.append(
                            {
                                "kind": kind,
                                "title": title.strip(),
                                "status": status.strip(),
                                "source": item.get("source", "").strip()
                                if isinstance(item.get("source", ""), str)
                                else "",
                                "note": item.get("note", "").strip()
                                if isinstance(item.get("note", ""), str)
                                else "",
                            }
                        )

    return entries, pending, errors, warnings


def _term_ranges(entries: list):
    ranges = []
    for entry in entries:
        value = entry.get("value")
        if not isinstance(value, dict):
            continue
        startdata = value.get("startdata")
        weekcount = value.get("weekcount")
        if not isinstance(startdata, str) or not DATE_RE.fullmatch(startdata):
            continue
        if type(weekcount) is not int or weekcount <= 0:
            continue
        try:
            start = dt.date.fromisoformat(startdata)
        except ValueError:
            continue
        end_exclusive = start + dt.timedelta(days=weekcount * 7)
        ranges.append((start, end_exclusive, weekcount, entry.get("key", "")))
    return ranges


def check_term_overlaps(entries: list, prefix: str, errors: list):
    """检查同一组学期是否重叠；学期区间按 [startdata, startdata + weekcount*7) 计算。"""
    ranges = sorted(_term_ranges(entries), key=lambda item: (item[0], item[3]))
    for i, (start_a, end_a, weeks_a, key_a) in enumerate(ranges):
        for start_b, end_b, weeks_b, key_b in ranges[i + 1 :]:
            if start_b >= end_a:
                break
            if start_a < end_b and start_b < end_a:
                last_a = end_a - dt.timedelta(days=1)
                last_b = end_b - dt.timedelta(days=1)
                errors.append(
                    f"{prefix}学期时间重叠: {key_a}（{start_a.isoformat()} 至 "
                    f"{last_a.isoformat()}，{weeks_a} 周）与 {key_b}（{start_b.isoformat()} 至 "
                    f"{last_b.isoformat()}，{weeks_b} 周）"
                )


def _fmt_value(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        return repr(value)


def _diff_value_fields(old, new):
    if not isinstance(old, dict) or not isinstance(new, dict):
        if old == new:
            return []
        return [f"value: {_fmt_value(old)} -> {_fmt_value(new)}"]
    diffs = []
    keys = list(new.keys())
    for key in old:
        if key not in keys:
            keys.append(key)
    for key in keys:
        if key not in old:
            diffs.append(f"{key}: <无> -> {_fmt_value(new[key])}")
        elif key not in new:
            diffs.append(f"{key}: {_fmt_value(old[key])} -> <无>")
        elif old[key] != new[key]:
            diffs.append(f"{key}: {_fmt_value(old[key])} -> {_fmt_value(new[key])}")
    return diffs


def diff_kind(base_list: list, cand_list: list):
    base_map = {entry["key"]: entry for entry in base_list}
    cand_map = {entry["key"]: entry for entry in cand_list}
    base_order = [entry["key"] for entry in base_list]
    cand_order = [entry["key"] for entry in cand_list]

    added = [cand_map[key] for key in cand_order if key not in base_map]
    removed = [base_map[key] for key in base_order if key not in cand_map]
    changed = []
    for key in cand_order:
        if key not in base_map:
            continue
        old = base_map[key]
        new = cand_map[key]
        label_changed = old["label"] != new["label"]
        value_diffs = _diff_value_fields(old["value"], new["value"])
        if label_changed or value_diffs:
            changed.append(
                {
                    "key": key,
                    "old": old,
                    "new": new,
                    "label_changed": label_changed,
                    "value_diffs": value_diffs,
                }
            )
    base_common = [key for key in base_order if key in cand_map]
    cand_common = [key for key in cand_order if key in base_map]
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "order_changed": base_common != cand_common,
    }


def build_report(
    candidate_path,
    candidate_digest,
    base_path,
    base_digest,
    base_entries,
    candidate_entries,
    pending,
    errors,
    warnings,
):
    lines = []
    lines.append("校历/名录候选只读核对报告")
    lines.append(f"候选文件: {candidate_path}（sha256 {candidate_digest}）")
    lines.append(f"基准文件: {base_path}（sha256 {base_digest}）")
    lines.append("")
    lines.append("== 校验结果 ==")
    status = "未通过" if errors else "通过"
    lines.append(
        f"状态: {status}（错误 {len(errors)}，警告 {len(warnings)}，待确认 {len(pending)}）"
    )
    if errors:
        for item in errors:
            lines.append(f"[错误] {item}")
    else:
        lines.append("未发现字段、日期、周数、重复 key、学期首周周一或学期重叠问题。")
    for item in warnings:
        lines.append(f"[警告] {item}")

    lines.append("")
    lines.append("== 与基准的差异 ==")
    total_added = total_removed = total_changed = 0
    for kind in KINDS:
        kind_label = KIND_LABELS[kind]
        base_list = base_entries.get(kind, [])
        if kind not in candidate_entries:
            lines.append(
                f"{kind}（{kind_label}）: 候选未提供，保持不变（基准 {len(base_list)} 条）"
            )
            continue
        cand_list = candidate_entries[kind]
        diff = diff_kind(base_list, cand_list)
        total_added += len(diff["added"])
        total_removed += len(diff["removed"])
        total_changed += len(diff["changed"])
        lines.append(
            f"{kind}（{kind_label}）: 基准 {len(base_list)} 条，候选 {len(cand_list)} 条；"
            f"新增 {len(diff['added'])}，删除 {len(diff['removed'])}，"
            f"变更 {len(diff['changed'])}，顺序变化 {'有' if diff['order_changed'] else '无'}"
        )
        if not diff["added"] and not diff["removed"] and not diff["changed"]:
            lines.append("  无内容差异")
        for entry in diff["added"]:
            lines.append(
                f"  + 新增 key={entry['key']!r} label={entry['label']!r} "
                f"value={_fmt_value(entry['value'])}"
            )
        for entry in diff["removed"]:
            lines.append(
                f"  - 删除 key={entry['key']!r} label={entry['label']!r} "
                f"value={_fmt_value(entry['value'])}"
            )
        for change in diff["changed"]:
            lines.append(f"  ~ 变更 key={change['key']!r}")
            if change["label_changed"]:
                lines.append(
                    f"      label: {change['old']['label']!r} -> {change['new']['label']!r}"
                )
            for detail in change["value_diffs"]:
                lines.append(f"      {detail}")

    lines.append("")
    lines.append("== 差异汇总 ==")
    lines.append(
        f"已提供类别: {', '.join(k for k in KINDS if k in candidate_entries) or '无'}；"
        f"新增 {total_added}，删除 {total_removed}，变更 {total_changed}"
    )

    if pending:
        lines.append("")
        lines.append("== 待确认项（不参与数据校验与差异计算） ==")
        for item in pending:
            extras = []
            if item.get("source"):
                extras.append(f"来源: {item['source']}")
            if item.get("note"):
                extras.append(item["note"])
            suffix = f"（{'；'.join(extras)}）" if extras else ""
            lines.append(
                f"- [{item['kind']}] {item['title']}：{item['status']}{suffix}"
            )

    return "\n".join(lines)


def resolve_output_path(raw: str) -> Path:
    """只允许把报告写到仓库外的临时路径，绝不覆盖仓库或 /var 下的文件。"""
    out = Path(raw).expanduser()
    resolved = out.resolve(strict=False)
    repo = REPO_ROOT.resolve()
    if resolved == repo or repo in resolved.parents:
        raise ValueError(
            f"拒绝写入仓库内路径 {resolved}；输出只能显式指定到仓库外临时路径（如 /tmp/...）"
        )
    if resolved == VAR_ROOT or VAR_ROOT in resolved.parents:
        raise ValueError(
            f"拒绝写入 /var 路径 {resolved}；本工具只读，不触碰生产目录"
        )
    return resolved


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "只读校验校历/名录候选 JSON 并输出与 server/catalog.json 的人类可读差异报告。"
            "不会修改基准文件、数据库或仓库文件；--output 只能指向仓库外临时路径。"
        )
    )
    parser.add_argument("candidate", help="候选 JSON 路径（只读）")
    parser.add_argument(
        "--base",
        default=str(DEFAULT_BASE),
        help="基准 catalog JSON（默认 server/catalog.json，只读）",
    )
    parser.add_argument(
        "--output",
        help="可选：把报告同时写入仓库外临时路径（如 /tmp/catalog-report.txt）",
    )
    args = parser.parse_args(argv)

    candidate_path = Path(args.candidate).expanduser().resolve()
    base_path = Path(args.base).expanduser().resolve()
    if not candidate_path.is_file():
        print(f"错误: 候选文件不存在或不是普通文件: {candidate_path}", file=sys.stderr)
        return 2
    if not base_path.is_file():
        print(f"错误: 基准文件不存在或不是普通文件: {base_path}", file=sys.stderr)
        return 2

    output_path = None
    if args.output:
        try:
            output_path = resolve_output_path(args.output)
        except ValueError as exc:
            print(f"错误: {exc}", file=sys.stderr)
            return 2
        if output_path in (base_path, candidate_path):
            print("错误: --output 不能与候选或基准文件相同", file=sys.stderr)
            return 2

    try:
        base_data, base_digest = load_json_readonly(base_path)
        candidate_data, candidate_digest = load_json_readonly(candidate_path)
    except (OSError, ValueError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2

    base_entries, _, base_errors, base_warnings = validate_document(
        base_data, "基准", allow_pending=False
    )
    if "term" in base_entries:
        check_term_overlaps(base_entries["term"], "基准", base_errors)

    candidate_entries, pending, candidate_errors, warnings = validate_document(
        candidate_data, "候选", allow_pending=True
    )
    if "term" in candidate_entries:
        check_term_overlaps(candidate_entries["term"], "候选", candidate_errors)

    for kind in KINDS:
        if kind in candidate_entries and kind in base_entries:
            diff = diff_kind(base_entries[kind], candidate_entries[kind])
            if diff["order_changed"]:
                warnings.append(f"候选.{kind} 相对基准调整了已有条目顺序")

    all_errors = base_errors + candidate_errors
    all_warnings = base_warnings + warnings
    report = build_report(
        candidate_path,
        candidate_digest,
        base_path,
        base_digest,
        base_entries,
        candidate_entries,
        pending,
        all_errors,
        all_warnings,
    )
    print(report)
    if output_path is not None:
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(report + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"错误: 无法写入报告 {output_path}: {exc}", file=sys.stderr)
            return 2
        print(f"报告已写入: {output_path}")

    return 1 if all_errors else 0


if __name__ == "__main__":
    sys.exit(main())
