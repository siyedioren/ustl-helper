import { currentTerm, parseDate, termWeek } from "../src/pages/func/campus/calendar/dates";

const terms = [
  { startdata: "2025-12-29", weekcount: 2 },
  { startdata: "2026-03-02", weekcount: 10 },
];

test.each([
  ["2025-12-28", 0],
  ["2025-12-29", 1],
  ["2026-01-04", 1],
  ["2026-01-05", 2],
  ["2026-01-11", 2],
  ["2026-01-12", 0],
])("跨年日期 %s 的周次为 %i", (date, expected) => {
  expect(termWeek(parseDate(date), terms[0])).toBe(expected);
});

test("选择覆盖今天的学期，缺少数据时不显示旧学期", () => {
  expect(currentTerm(parseDate("2026-03-18"), terms)).toBe(1);
  expect(currentTerm(parseDate("2026-02-01"), terms)).toBe(-1);
  expect(currentTerm(parseDate("2026-12-15"), terms)).toBe(-1);
  expect(currentTerm(new Date(), [])).toBe(-1);
});
