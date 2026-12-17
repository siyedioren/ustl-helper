import { matchesPlace, mergeCampus } from "../src/config/campus";
import { BUILDINGS as guide } from "../src/pages/func/campus/guide/constant";
import { BUILDINGS as gps } from "../src/pages/func/campus/map/constant";

test("本地地图和导览的编号完全对应，坐标使用导航数据", () => {
  const { buildings } = mergeCampus([]);
  expect(new Set(buildings.map(b=>b.id)).size).toBe(84);
  expect(buildings.map(b=>b.id)).toEqual(guide.map(b=>b.id));
  expect(buildings.map(b=>b.latitude)).toEqual(gps.map(b=>b.latitude));
  expect(buildings.filter(b=>b.category === "食堂")).toHaveLength(4);
});
test.each([["1号楼",50],["1楼",50],["11号楼",35],["外国语",51],["龙源 g座",1],["篮球馆",33]])("可搜索 %s", (query,id) => {
  expect(mergeCampus([]).buildings.filter(b=>matchesPlace(b,query)).map(b=>b.id)).toEqual([id]);
});
test("内置校历与教务处官方 2025-2026、2026-2027 校历一致且学期区间不重叠", () => {
  const terms = mergeCampus([]).terms;
  expect(terms.map(t => t.term)).toEqual([
    "2026-2027学年第一学期",
    "2025-2026学年第二学期",
    "2025-2026学年第一学期",
  ]);
  expect(terms[0]).toEqual({
    term: "2026-2027学年第一学期",
    shortName: "第一学期",
    startdata: "2026-08-31",
    weekcount: 26,
    vacationstart: 21,
  });
  expect(terms[1]).toEqual({
    term: "2025-2026学年第二学期",
    shortName: "第二学期",
    startdata: "2026-03-02",
    weekcount: 26,
    vacationstart: 21,
  });
  expect(terms[2]).toEqual({
    term: "2025-2026学年第一学期",
    shortName: "第一学期",
    startdata: "2025-09-01",
    weekcount: 26,
    vacationstart: 21,
  });
  const endDates = Object.fromEntries(terms.map(t => [
    t.term,
    new Date(Date.parse(t.startdata + "T00:00:00Z") + (t.weekcount * 7 - 1) * 86400000).toISOString().slice(0, 10),
  ]));
  expect(endDates).toEqual({
    "2025-2026学年第一学期": "2026-03-01",
    "2025-2026学年第二学期": "2026-08-30",
    "2026-2027学年第一学期": "2027-02-28",
  });
  const ranges = terms.map(t => {
    const start = Date.parse(t.startdata + "T00:00:00Z");
    return [start, start + t.weekcount * 7 * 86400000];
  }).sort((a, b) => a[0] - b[0]);
  for (let i = 1; i < ranges.length; i++) expect(ranges[i][0]).toBeGreaterThanOrEqual(ranges[i - 1][1]);
});
test("云端更新按条目覆盖，撤销后仍保留本地值", () => {
  const base = mergeCampus([]);
  const patch = [
    {kind:"map",key:"1",value:{name:"新名称",latitude:41,longitude:123}},
    {kind:"phone",key:base.phones[0].name,value:{phone:"12345"}},
    {kind:"life",key:base.life[0].name,value:{address:"测试地址"}},
    {kind:"site",key:base.sites[0].items[0].name,value:{url:"https://example.org/"}},
    {kind:"term",key:"新学期",value:{term:"新学期",startdata:"2030-09-02"}},
  ];
  const next = mergeCampus(patch);
  expect(next.buildings[0].name).toBe("新名称");
  expect(next.phones[0].phone).toBe("12345");
  expect(next.life[0].address).toBe("测试地址");
  expect(next.sites[0].items[0].url).toBe("https://example.org/");
  expect(next.terms[0].term).toBe("新学期");
  expect(mergeCampus([])).toEqual(base);
});
