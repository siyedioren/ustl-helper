export interface LibraryFloor {
  floor: string;
  east: string[];
  west: string[];
}

export interface LibraryClassification {
  code: string;
  floor: "2F" | "3F" | "4F" | "5F";
  side: "东" | "西";
  area: string;
}

/** 楼层分区整理自辽宁科技大学图书馆官网「馆藏分布」（2026-12-22 核实），以现场与官网为准 */
export const LIBRARY_FLOORS: LibraryFloor[] = [
  {
    floor: "1F",
    east: ["自修区", "复印装订室", "基藏书库", "有声讨论区"],
    west: ["自修区", "密集书库"],
  },
  {
    floor: "2F",
    east: ["自然科学(U、V、X、Z类)借阅II区"],
    west: ["总服务台", "教师阅览区", "自然科学(T类除外)借阅I区"],
  },
  {
    floor: "3F",
    east: ["工业技术(TP—TV类)借阅II区"],
    west: ["工业技术(T—TN类)借阅I区", "智慧阅读空间"],
  },
  {
    floor: "4F",
    east: ["社会科学(H、I、J类)借阅II区"],
    west: ["社会科学(A、B、D、E、F、G类)借阅I区"],
  },
  {
    floor: "5F",
    east: ["新阅空间", "社会科学(C类)借阅IV区", "报刊阅览区", "特藏阅览室"],
    west: ["传统文化空间", "信息共享空间Ⅰ", "社会科学(K类)借阅III区"],
  },
];

/** 分类速查可点选前缀（含工业技术常用子类） */
export const LIBRARY_CLASSIFICATION_OPTIONS = [
  "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K",
  "N", "O", "P", "Q", "R", "S",
  "T", "TB", "TC", "TD", "TE", "TF", "TG", "TH", "TJ", "TK", "TL", "TM", "TN",
  "TP", "TQ", "TR", "TS", "TT", "TU", "TV",
  "U", "V", "X", "Z",
];

export const LIBRARY_SEARCH_URL =
  "https://libw.ustl.edu.cn/sms/opac/search/showSearch.action?xc=6";
export const LIBRARY_FLOOR_URL = "https://lib.ustl.edu.cn/bggk/gzbj.htm";

const AREA_SOCIAL_WEST = "社会科学(A、B、D、E、F、G类)借阅I区";
const AREA_SOCIAL_EAST = "社会科学(H、I、J类)借阅II区";
const AREA_SOCIAL_C = "社会科学(C类)借阅IV区";
const AREA_SOCIAL_K = "社会科学(K类)借阅III区";
const AREA_SCIENCE_WEST = "自然科学(T类除外)借阅I区";
const AREA_SCIENCE_EAST = "自然科学(U、V、X、Z类)借阅II区";
const AREA_INDUSTRY_WEST = "工业技术(T—TN类)借阅I区";
const AREA_INDUSTRY_EAST = "工业技术(TP—TV类)借阅II区";

/**
 * 按索书号/前缀匹配楼层与分区。
 * 容错空格和大小写；未知或不在楼层表内的分类返回 null，不猜测楼层。
 */
export function lookupLibraryClassification(input: string): LibraryClassification | null {
  const normalized = String(input || "").replace(/\s+/g, "").toUpperCase();
  if (!normalized) return null;
  const base = normalized[0];
  if (!/[A-Z]/.test(base)) return null;
  const second = normalized[1] && /[A-Z]/.test(normalized[1]) ? normalized[1] : "";

  if (base === "T") {
    if (second && second >= "B" && second <= "N") {
      return { code: "T" + second, floor: "3F", side: "西", area: AREA_INDUSTRY_WEST };
    }
    if (second && second >= "P" && second <= "V") {
      return { code: "T" + second, floor: "3F", side: "东", area: AREA_INDUSTRY_EAST };
    }
    if (second) return null;
    return { code: "T", floor: "3F", side: "西", area: AREA_INDUSTRY_WEST };
  }

  if (["A", "B", "D", "E", "F", "G"].includes(base)) {
    return { code: base, floor: "4F", side: "西", area: AREA_SOCIAL_WEST };
  }
  if (["H", "I", "J"].includes(base)) {
    return { code: base, floor: "4F", side: "东", area: AREA_SOCIAL_EAST };
  }
  if (base === "C") {
    return { code: base, floor: "5F", side: "东", area: AREA_SOCIAL_C };
  }
  if (base === "K") {
    return { code: base, floor: "5F", side: "西", area: AREA_SOCIAL_K };
  }
  if (["N", "O", "P", "Q", "R", "S"].includes(base)) {
    return { code: base, floor: "2F", side: "西", area: AREA_SCIENCE_WEST };
  }
  if (["U", "V", "X", "Z"].includes(base)) {
    return { code: base, floor: "2F", side: "东", area: AREA_SCIENCE_EAST };
  }
  return null;
}
