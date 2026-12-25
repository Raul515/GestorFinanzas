import { MobileCycleRuleItem } from "../types";
import { getLocalDateString } from "./formatters";

const SHORT_MONTHS_ES = [
  "Ene", "Feb", "Mar", "Abr", "May", "Jun",
  "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
];

const parseIsoDate = (iso: string): Date => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
};

const addDaysIso = (iso: string, delta: number): string => {
  const d = parseIsoDate(iso);
  d.setDate(d.getDate() + delta);
  return getLocalDateString(d);
};

export const getDaysBetweenInclusive = (startIso: string, endIso: string): number => {
  const s = parseIsoDate(startIso);
  const e = parseIsoDate(endIso);
  const diffMs = e.getTime() - s.getTime();
  return Math.max(1, Math.round(diffMs / 86400000) + 1);
};

export const getNextMonthKey = (monthStr: string): string => {
  const [y, m] = monthStr.split("-").map(Number);
  if (m === 12) return `${y + 1}-01`;
  return `${y}-${String(m + 1).padStart(2, "0")}`;
};

export const getPrevMonthKey = (monthStr: string): string => {
  const [y, m] = monthStr.split("-").map(Number);
  if (m === 1) return `${y - 1}-12`;
  return `${y}-${String(m - 1).padStart(2, "0")}`;
};

const sortRules = (rules?: MobileCycleRuleItem[]): MobileCycleRuleItem[] =>
  [...(rules || [])].sort((a, b) =>
    (a.effective_from_month || "").localeCompare(b.effective_from_month || "")
  );

export const getActiveCycleDayForMonth = (
  monthStr: string,
  rules?: MobileCycleRuleItem[]
): number => {
  let active = 1;
  for (const r of sortRules(rules)) {
    if (r.effective_from_month <= monthStr) {
      active = Math.max(1, Math.min(28, Number(r.cycle_start_day) || 1));
    } else {
      break;
    }
  }
  return active;
};

const nominalCycleStartIso = (monthStr: string, cycleStartDay: number): string => {
  const day = Math.max(1, Math.min(28, Math.round(cycleStartDay)));
  const startMonthKey = day <= 15 ? monthStr : getPrevMonthKey(monthStr);
  return `${startMonthKey}-${String(day).padStart(2, "0")}`;
};

const resolveCycleStartIso = (monthStr: string, sorted: MobileCycleRuleItem[]): string => {
  let active: MobileCycleRuleItem | null = null;
  for (const r of sorted) {
    if (r.effective_from_month <= monthStr) {
      active = r;
    } else {
      break;
    }
  }
  if (!active) return `${monthStr}-01`;
  if (active.effective_from_month === monthStr && active.effective_start_date) {
    return active.effective_start_date;
  }
  return nominalCycleStartIso(monthStr, active.cycle_start_day);
};

export const getCycleDateRange = (
  monthStr: string,
  rules?: MobileCycleRuleItem[]
): { startDate: string; endDate: string; cycleStartDay: number; isNaturalMonth: boolean } => {
  const sorted = sortRules(rules);
  const [y, m] = (monthStr || "").split("-").map(Number);
  const lastDay = y && m ? new Date(y, m, 0).getDate() : 30;
  const natStart = `${monthStr}-01`;
  const natEnd = `${monthStr}-${String(lastDay).padStart(2, "0")}`;

  if (sorted.length === 0) {
    return { startDate: natStart, endDate: natEnd, cycleStartDay: 1, isNaturalMonth: true };
  }

  const startDate = resolveCycleStartIso(monthStr, sorted);
  const nextStart = resolveCycleStartIso(getNextMonthKey(monthStr), sorted);
  const candidateEnd = addDaysIso(nextStart, -1);
  const endDate = candidateEnd < startDate ? startDate : candidateEnd;
  const cycleStartDay = getActiveCycleDayForMonth(monthStr, sorted);
  const isNaturalMonth = startDate === natStart && endDate === natEnd;
  return { startDate, endDate, cycleStartDay, isNaturalMonth };
};

export const resolveCycleKeyForDate = (
  isoDate: string,
  rules?: MobileCycleRuleItem[]
): string => {
  const baseYm = isoDate.slice(0, 7);
  const sorted = sortRules(rules);
  if (sorted.length === 0) return baseYm;

  let candidate = getPrevMonthKey(getPrevMonthKey(baseYm));
  for (let i = 0; i < 6; i++) {
    const { startDate, endDate } = getCycleDateRange(candidate, sorted);
    if (isoDate >= startDate && isoDate <= endDate) {
      return candidate;
    }
    candidate = getNextMonthKey(candidate);
  }
  return baseYm;
};

export const getCurrentFinancialMonthString = (
  rules?: MobileCycleRuleItem[],
  todayIso: string = getLocalDateString()
): string => resolveCycleKeyForDate(todayIso, rules);

export const listIsoDatesInRange = (startIso: string, endIso: string): string[] => {
  const out: string[] = [];
  let cursor = startIso;
  let guard = 0;
  while (cursor <= endIso && guard < 120) {
    out.push(cursor);
    cursor = addDaysIso(cursor, 1);
    guard++;
  }
  return out;
};

export const formatShortDayMonthEs = (isoDate: string): string => {
  const [, mStr, dStr] = (isoDate || "").split("-");
  const d = parseInt(dStr || "0", 10);
  const m = parseInt(mStr || "0", 10) - 1;
  return `${d} ${SHORT_MONTHS_ES[m] || ""}`.trim();
};

export const formatCompactDateAxisEs = (isoDate: string): string => {
  const [, mStr, dStr] = (isoDate || "").split("-");
  if (!mStr || !dStr) return isoDate;
  return `${dStr}/${mStr}`;
};
