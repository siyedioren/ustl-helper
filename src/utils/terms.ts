import { GLOBAL_DATA } from "./global";

/**
 * 生成学期数组
 */
export const generateTerms = (start: number | null = null, peak: string | null = null) => {
  const year = start || Number(GLOBAL_DATA.curTerm.split("-")[1] || new Date().getFullYear());
  const limit = peak || GLOBAL_DATA.curTerm;
  const years: { show: string; value: string }[] = [];
  for (let i = 1; i <= 4; ++i) {
    const firstTerm = year - i + "-" + (year - i + 1) + "-2";
    const secondTerm = year - i + "-" + (year - i + 1) + "-1";
    if (firstTerm <= limit) {
      years.push({ show: firstTerm, value: firstTerm });
    }
    if (secondTerm <= limit) {
      years.push({ show: secondTerm, value: secondTerm });
    }
  }
  return years;
};
