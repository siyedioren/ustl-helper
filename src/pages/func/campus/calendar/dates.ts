import type { TermData } from "./constant";

export const diffDays = (a: Date, b: Date): number => {
  const t1 = Date.UTC(a.getFullYear(), a.getMonth(), a.getDate());
  const t2 = Date.UTC(b.getFullYear(), b.getMonth(), b.getDate());
  return Math.floor((t1 - t2) / (1000 * 60 * 60 * 24));
};

export const parseDate = (str: string): Date => {
  const [y, m, d] = str.split("-").map(Number);
  return new Date(y, m - 1, d);
};

export function termWeek(day: Date, term: TermData) {
  const days = diffDays(day, parseDate(term.startdata));
  return days >= 0 && days < term.weekcount * 7 ? Math.floor(days / 7) + 1 : 0;
}

export function currentTerm(day: Date, terms: TermData[]) {
  return terms.findIndex(term => termWeek(day, term) > 0);
}
