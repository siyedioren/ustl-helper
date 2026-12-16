#!/usr/bin/env python3
"""将考试倒计时种子数据幂等导入到指定的 SQLite 数据库。

默认只读取仓库内的 cloudfunctions/dataInit/index.js（EXAMS 常量），
也可以传入独立 JSON 文件。脚本不会自行连接生产服务或修改 /var 下的文件：
必须显式用 --db 指定目标 SQLite 路径；若路径位于 /var 下，还需加 --allow-var。

用法示例：
    # 临时库演练
    python3 server/import_exams.py --db /tmp/campus-test.db --dry-run
    python3 server/import_exams.py --db /tmp/campus-test.db
    python3 server/import_exams.py --db /tmp/campus-test.db

    # 已有数据需要按源文件更新时（默认不覆盖已有记录）
    python3 server/import_exams.py --db /tmp/campus-test.db --replace
"""

import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = REPO_ROOT / "cloudfunctions" / "dataInit" / "index.js"
VAR_ROOT = Path("/var").resolve()

SCHEMA = """
CREATE TABLE IF NOT EXISTS exams (
    name TEXT PRIMARY KEY,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    sort INTEGER NOT NULL DEFAULT 0
);
"""


def parse_data_init(path: Path):
    """从 dataInit 云函数中提取 const EXAMS = [...] 的字段。"""
    text = path.read_text(encoding="utf-8")
    match = re.search(r"const\s+EXAMS\s*=\s*\[(.*?)\]\s*;", text, re.S)
    if not match:
        raise ValueError(f"{path} 中找不到 const EXAMS = [...]")
    items = []
    for obj in re.finditer(r"\{([^{}]*)\}", match.group(1), re.S):
        block = obj.group(1)
        name_match = re.search(r"\bname\s*:\s*(['\"])(.*?)\1", block)
        month_match = re.search(r"\bmonth\s*:\s*(\d+)", block)
        day_match = re.search(r"\bday\s*:\s*(\d+)", block)
        sort_match = re.search(r"\bsort\s*:\s*(\d+)", block)
        if not (name_match and month_match and day_match):
            raise ValueError(f"{path} 的 EXAMS 条目解析失败: {{{block.strip()}}}")
        items.append(
            {
                "name": name_match.group(2),
                "month": int(month_match.group(1)),
                "day": int(day_match.group(1)),
                "sort": int(sort_match.group(1)) if sort_match else len(items) + 1,
            }
        )
    return items


def parse_json(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("exams", data.get("data"))
    if not isinstance(data, list):
        raise ValueError(f"{path} 必须是考试对象数组，或包含 exams/data 数组的 JSON")
    items = []
    for index, raw in enumerate(data):
        if not isinstance(raw, dict):
            raise ValueError(f"{path} 第 {index + 1} 项不是对象")
        items.append(
            {
                "name": raw.get("name"),
                "month": raw.get("month"),
                "day": raw.get("day"),
                "sort": raw.get("sort", index + 1),
            }
        )
    return items


def load_exams(source: Path):
    if not source.is_file():
        raise ValueError(f"数据源不存在: {source}")
    if source.suffix.lower() == ".json":
        raw_items = parse_json(source)
    else:
        raw_items = parse_data_init(source)

    if not raw_items:
        raise ValueError(f"数据源 {source} 中没有考试数据")

    cleaned = []
    seen = set()
    for index, raw in enumerate(raw_items, 1):
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            raise ValueError(f"第 {index} 项 name 无效")
        name = name.strip()
        month, day, sort = raw.get("month"), raw.get("day"), raw.get("sort")
        if type(month) is not int or not 1 <= month <= 12:
            raise ValueError(f"第 {index} 项 month 无效: {month!r}")
        if type(day) is not int or not 1 <= day <= 31:
            raise ValueError(f"第 {index} 项 day 无效: {day!r}")
        try:
            dt.date(2000, month, day)
        except ValueError:
            raise ValueError(f"第 {index} 项日期不存在: {month}-{day}") from None
        if type(sort) is not int or sort < 0:
            raise ValueError(f"第 {index} 项 sort 无效: {sort!r}")
        if name in seen:
            raise ValueError(f"数据源中考试名称重复: {name}")
        seen.add(name)
        cleaned.append({"name": name, "month": month, "day": day, "sort": sort})
    return cleaned


def check_target(path: Path, allow_var: bool):
    resolved = path.expanduser().resolve()
    if resolved == VAR_ROOT or VAR_ROOT in resolved.parents:
        if not allow_var:
            raise ValueError(
                f"拒绝写入 /var 路径 {resolved}（默认不触碰生产目录，确需写入请显式加 --allow-var）"
            )
    if resolved.exists() and resolved.is_dir():
        raise ValueError(f"目标路径是目录: {resolved}")
    return resolved


def read_existing(con: sqlite3.Connection):
    table = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='exams'"
    ).fetchone()
    if not table:
        return {}
    columns = {row[1] for row in con.execute("PRAGMA table_info(exams)")}
    required = {"name", "month", "day", "sort"}
    if not required.issubset(columns):
        raise ValueError(f"已有 exams 表结构不匹配，缺少列: {sorted(required - columns)}")
    rows = con.execute("SELECT name, month, day, sort FROM exams").fetchall()
    return {row[0]: {"month": row[1], "day": row[2], "sort": row[3]} for row in rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description="幂等导入考试倒计时数据到 SQLite")
    parser.add_argument("--db", required=True, help="目标 SQLite 路径（必须显式指定）")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE), help="数据源：dataInit/index.js 或 JSON 文件")
    parser.add_argument("--replace", action="store_true", help="按数据源更新同名记录的日期与排序（默认保留已有记录）")
    parser.add_argument("--dry-run", action="store_true", help="只演练并输出统计，不写入数据库")
    parser.add_argument("--allow-var", action="store_true", help="允许写入 /var 下的路径（仅限明确授权时）")
    args = parser.parse_args(argv)

    source = Path(args.source)
    try:
        if not source.is_file() and args.source == str(DEFAULT_SOURCE):
            raise ValueError(
                f"默认数据源不存在: {source}（若为扁平部署目录，请用 --source 指定 dataInit/index.js 或 JSON 文件）"
            )
        exams = load_exams(source)
        db_path = check_target(Path(args.db), args.allow_var)
    except ValueError as exc:
        parser.error(str(exc))

    if args.dry_run:
        existing = {}
        if db_path.exists():
            try:
                con = sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)
                try:
                    existing = read_existing(con)
                finally:
                    con.close()
            except ValueError as exc:
                parser.error(str(exc))
            except sqlite3.Error as exc:
                parser.error(f"无法读取已有数据库 {db_path}: {exc}")
        inserted = updated = unchanged = kept = 0
        for exam in exams:
            current = existing.get(exam["name"])
            if current is None:
                inserted += 1
            elif current == {"month": exam["month"], "day": exam["day"], "sort": exam["sort"]}:
                unchanged += 1
            elif args.replace:
                updated += 1
            else:
                kept += 1
        print(
            f"[dry-run] source={len(exams)} inserted={inserted} updated={updated} "
            f"unchanged={unchanged} kept={kept} db={db_path}"
        )
        return 0

    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(db_path)
    except (OSError, sqlite3.Error) as exc:
        parser.error(f"无法打开数据库 {db_path}: {exc}")
    try:
        with con:
            con.executescript(SCHEMA)
            try:
                existing = read_existing(con)
            except ValueError as exc:
                parser.error(str(exc))
            inserted = updated = unchanged = kept = 0
            for exam in exams:
                current = existing.get(exam["name"])
                if current is None:
                    con.execute(
                        "INSERT INTO exams(name, month, day, sort) VALUES(?, ?, ?, ?)",
                        (exam["name"], exam["month"], exam["day"], exam["sort"]),
                    )
                    inserted += 1
                elif current == {"month": exam["month"], "day": exam["day"], "sort": exam["sort"]}:
                    unchanged += 1
                elif args.replace:
                    con.execute(
                        "UPDATE exams SET month=?, day=?, sort=? WHERE name=?",
                        (exam["month"], exam["day"], exam["sort"], exam["name"]),
                    )
                    updated += 1
                else:
                    kept += 1
    except sqlite3.Error as exc:
        parser.error(f"写入数据库失败 {db_path}: {exc}")
    finally:
        con.close()

    print(
        f"source={len(exams)} inserted={inserted} updated={updated} "
        f"unchanged={unchanged} kept={kept} db={db_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
