import { PersonalFundItem, PersonalFundLedgerEvent } from "../types";
import { getLocalDateString } from "./formatters";

export type FundRangeKey = "1S" | "1M" | "3M" | "6M" | "1A" | "ALL";

export interface FundEvolutionPoint {
  isoDate: string;
  balanceAfter: number;
  stepDelta: number;
}

export interface FundEvolutionResult {
  points: FundEvolutionPoint[];
  periodStartBalance: number;
  periodEndBalance: number;
  periodDelta: number;
  periodMaxBalance: number;
  spanDays: number;
}

export interface FundPaceMetrics {
  avgMonthlyNet: number;
  activeMonthsCount: number;
  estimatedMonthsToGoal: number | null;
  totalInflows: number;
  totalOutflows: number;
}

const round2 = (n: number): number => Math.round(n * 100) / 100;

const parseIsoLocalNoon = (iso: string): Date => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y || 2026, (m || 1) - 1, d || 1, 12, 0, 0, 0);
};

const addDaysIso = (iso: string, deltaDays: number): string => {
  const dt = parseIsoLocalNoon(iso);
  dt.setDate(dt.getDate() + deltaDays);
  return getLocalDateString(dt);
};

const subtractMonthsIso = (iso: string, months: number): string => {
  const [y, m, d] = iso.split("-").map(Number);
  const targetMonthIdx = (m || 1) - 1 - months;
  const targetYear = (y || 2026) + Math.floor(targetMonthIdx / 12);
  const normMonth = ((targetMonthIdx % 12) + 12) % 12;
  const maxDayInMonth = new Date(targetYear, normMonth + 1, 0, 12, 0, 0, 0).getDate();
  const clampedDay = Math.min(d || 1, maxDayInMonth);
  return getLocalDateString(new Date(targetYear, normMonth, clampedDay, 12, 0, 0, 0));
};

const diffDaysIso = (startIso: string, endIso: string): number => {
  const ms = parseIsoLocalNoon(endIso).getTime() - parseIsoLocalNoon(startIso).getTime();
  return Math.max(0, Math.round(ms / 86400000));
};

const buildSampleDates = (
  range: FundRangeKey,
  effectiveAppStart: string,
  todayIso: string
): string[] => {
  if (range === "1S") {
    // 7 puntos exactos: últimos 7 días (1 punto por día)
    return Array.from({ length: 7 }, (_, i) => addDaysIso(todayIso, i - 6));
  }

  if (range === "1M") {
    // Opción A: 7 puntos = 6 intervalos iguales de ~5 días durante el último mes
    const startIso = subtractMonthsIso(todayIso, 1);
    const totalDays = Math.max(6, diffDaysIso(startIso, todayIso));
    return Array.from({ length: 7 }, (_, i) =>
      i === 6 ? todayIso : addDaysIso(startIso, Math.round((i / 6) * totalDays))
    );
  }

  if (range === "3M") {
    // 7 puntos = 6 intervalos quincenales (~15 días)
    const startIso = subtractMonthsIso(todayIso, 3);
    const totalDays = Math.max(6, diffDaysIso(startIso, todayIso));
    return Array.from({ length: 7 }, (_, i) =>
      i === 6 ? todayIso : addDaysIso(startIso, Math.round((i / 6) * totalDays))
    );
  }

  if (range === "6M") {
    // 7 puntos = 6 intervalos mensuales (1 punto cada mes)
    return Array.from({ length: 7 }, (_, i) =>
      i === 6 ? todayIso : subtractMonthsIso(todayIso, 6 - i)
    );
  }

  if (range === "1A") {
    // 7 puntos = 6 intervalos bimestrales (1 punto cada 2 meses)
    return Array.from({ length: 7 }, (_, i) =>
      i === 6 ? todayIso : subtractMonthsIso(todayIso, (6 - i) * 2)
    );
  }

  // ALL ("Todo"): desde app_start_date hasta hoy en hasta 6 intervalos iguales (máx. 7 puntos)
  const startIso = effectiveAppStart <= todayIso ? effectiveAppStart : todayIso;
  const spanDays = diffDaysIso(startIso, todayIso);
  if (spanDays === 0) {
    return [addDaysIso(todayIso, -1), todayIso];
  }
  if (spanDays <= 6) {
    return Array.from({ length: spanDays + 1 }, (_, i) => addDaysIso(startIso, i));
  }
  const raw = Array.from({ length: 7 }, (_, i) =>
    i === 6 ? todayIso : addDaysIso(startIso, Math.round((i / 6) * spanDays))
  );
  // Garantizar unicidad en fechas de corte
  return Array.from(new Set(raw));
};

/**
 * Reconstruye la serie temporal de saldo disponible acumulado de una hucha
 * muestreando en fechas fijas equiespaciadas según el rango (1S | 1M | 3M | 6M | 1A | Todo),
 * cerrando siempre exactamente en `fund.available_balance`.
 */
export const buildFundEvolutionSeries = (
  fund: PersonalFundItem,
  allLedgerEvents: PersonalFundLedgerEvent[],
  range: FundRangeKey = "1A",
  appStartDate?: string | null,
  todayIso: string = getLocalDateString()
): FundEvolutionResult => {
  const fundEvents = (allLedgerEvents || [])
    .filter((e) => e.subcategory_id === fund.subcategory_id && Boolean(e.event_date))
    .sort((a, b) => a.event_date.localeCompare(b.event_date));

  const endBalance = round2(fund.available_balance || 0);

  // Resolver fecha de inicio global para el rango "Todo"
  let effectiveAppStart = appStartDate && appStartDate.trim() ? appStartDate.trim() : "";
  if (!effectiveAppStart) {
    const allDates = (allLedgerEvents || [])
      .map((e) => e.event_date)
      .filter(Boolean)
      .sort();
    effectiveAppStart = allDates[0] || subtractMonthsIso(todayIso, 1);
  }
  if (fundEvents.length > 0 && fundEvents[0].event_date < effectiveAppStart) {
    effectiveAppStart = fundEvents[0].event_date;
  }

  const sampleDates = buildSampleDates(range, effectiveAppStart, todayIso);
  const points: FundEvolutionPoint[] = [];

  let evIdx = 0;
  let running = 0;
  for (let i = 0; i < sampleDates.length; i++) {
    const sampleDate = sampleDates[i];
    while (evIdx < fundEvents.length && fundEvents[evIdx].event_date <= sampleDate) {
      running = round2(running + (Number(fundEvents[evIdx].signed_amount) || 0));
      evIdx += 1;
    }
    const isLast = i === sampleDates.length - 1;
    const balanceAfter = isLast ? endBalance : round2(Math.max(0, running));
    const stepDelta = i === 0 ? 0 : round2(balanceAfter - points[i - 1].balanceAfter);
    points.push({
      isoDate: sampleDate,
      balanceAfter,
      stepDelta,
    });
  }

  const periodStartBalance = points[0]?.balanceAfter ?? endBalance;
  const periodMaxBalance = points.reduce((acc, p) => Math.max(acc, p.balanceAfter), 0);
  const spanDays =
    points.length >= 2 ? diffDaysIso(points[0].isoDate, points[points.length - 1].isoDate) : 0;

  return {
    points,
    periodStartBalance,
    periodEndBalance: endBalance,
    periodDelta: round2(endBalance - periodStartBalance),
    periodMaxBalance: round2(periodMaxBalance),
    spanDays,
  };
};

/**
 * Calcula el ritmo medio mensual (últimos 6 meses con actividad) y meses estimados hasta la meta.
 */
export const computeFundPaceMetrics = (
  fund: PersonalFundItem,
  allLedgerEvents: PersonalFundLedgerEvent[],
  todayIso: string = getLocalDateString()
): FundPaceMetrics => {
  const fundEvents = (allLedgerEvents || []).filter(
    (e) => e.subcategory_id === fund.subcategory_id && e.event_type !== "ADJUSTMENT"
  );

  const totalInflows = round2(
    (fund.budget_contributed || 0) +
      (fund.tx_contributed || 0) +
      Math.max(0, fund.manual_adjustment || 0) +
      (fund.transfers_in || 0)
  );
  const totalOutflows = round2(
    (fund.withdrawn_total || 0) +
      (fund.transfers_out || 0) +
      Math.abs(Math.min(0, fund.manual_adjustment || 0))
  );

  const cutoff6m = subtractMonthsIso(todayIso, 6);
  const recent = fundEvents.filter((e) => e.event_date >= cutoff6m);
  const byMonth = new Map<string, number>();
  recent.forEach((e) => {
    const ym = (e.event_date || "").slice(0, 7);
    if (!ym) return;
    byMonth.set(ym, round2((byMonth.get(ym) || 0) + (Number(e.signed_amount) || 0)));
  });

  const activeMonthsCount = byMonth.size;
  const sumRecent = Array.from(byMonth.values()).reduce((a, b) => a + b, 0);
  const avgMonthlyNet = activeMonthsCount > 0 ? round2(sumRecent / activeMonthsCount) : 0;

  let estimatedMonthsToGoal: number | null = null;
  const target = Number(fund.target_amount || 0);
  if (target > 0 && fund.available_balance < target && avgMonthlyNet > 0.01) {
    const remaining = target - fund.available_balance;
    estimatedMonthsToGoal = Math.max(1, Math.ceil(remaining / avgMonthlyNet));
  }

  return {
    avgMonthlyNet,
    activeMonthsCount,
    estimatedMonthsToGoal,
    totalInflows,
    totalOutflows,
  };
};
