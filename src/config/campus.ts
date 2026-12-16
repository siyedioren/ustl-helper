import { PHONE_DATA } from "./phones";
import { LIFE_DATA } from "./life";
import { WEBSITES } from "./websites";
import { BUILDINGS } from "../pages/func/campus/map/constant";
import { BUILDINGS as GUIDE } from "../pages/func/campus/guide/constant";
import { TERMS, type TermData } from "../pages/func/campus/calendar/constant";

export type Kind = "phone" | "map" | "site" | "life" | "term";
export type Patch = {
  kind: Kind;
  key: string;
  value: Record<string, string | number>;
  source: string;
  updated: number;
};

export function mergeCampus(rows: Patch[]) {
  const byKey = new Map(rows.map(r => [r.kind + ":" + r.key, r]));
  const get = (kind: Kind, key: string) => byKey.get(kind + ":" + key)?.value;
  const terms = new Map(TERMS.map(t => [t.term, t]));
  for (const row of rows) if (row.kind === "term") terms.set(row.key, row.value as unknown as TermData);
  return {
    phones: PHONE_DATA.map(p => ({ ...p, ...get("phone", p.name) })),
    sites: WEBSITES.map(group => ({ ...group, items: group.items.map(s => ({ ...s, ...get("site", s.name) })) })),
    life: LIFE_DATA.map(p => ({ ...p, ...get("life", p.name) })),
    buildings: BUILDINGS.map(b => {
      const info = GUIDE.find(g => g.id === b.id);
      return { ...b, name: b.name.replace("蓝球馆","篮球馆").replace("机算机","计算机"), category: info?.category || b.category, description: info?.description || b.description, ...get("map", String(b.id)) };
    }),
    terms: Array.from(terms.values()).sort((a,b) => b.startdata.localeCompare(a.startdata)),
    byKey,
  };
}

export function matchesPlace(b: { name: string; category: string; description: string }, query: string) {
  const normalize = (s: string) => s.toLowerCase().replace(/\s/g, "").replace(/号楼/g,"楼").replace(/机算机/g,"计算机");
  const haystack = normalize(b.name + b.category + b.description);
  return query.trim().split(/\s+/).every(word => {
    const target = normalize(word);
    const number = /^(\d+)(楼|号|舍)?$/.exec(target);
    if (!number) return haystack.includes(target);
    return new RegExp("(^|[^0-9])" + number[1] + (number[2] === "号" ? "楼" : number[2] || "") + "(?![0-9])").test(haystack);
  });
}
