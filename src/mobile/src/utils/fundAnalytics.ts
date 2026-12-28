import { PersonalFundItem, PersonalFundLedgerEvent } from "../types";
import { getLocalDateString } from "./formatters";

export type FundRangeKey = "3M" | "6M" | "1A" | "ALL";

export interface FundEvolutionPoint {
  isoDate: string;
  balanceAfter: number;
  dayDelta: number;
  eventCount: number;
  isBoundary?: boolean;
}

export interface FundEvolutionResult {
  points: FundEvolutionPoint[];
  periodStartBalance: number;
  periodEndBalance: number;
  periodDelta: number;
  periodMaxBalance: number;
}

export interface FundPaceMetrics {
  avgMonthlyNet: number;
  activeMonthsCount: number;
  estimatedMonthsToGoal: number | null;
  totalInflows: number;
  totalOutflows: number;
}

const round2 = (n: number): number => Math.round(n * 100) / 100;

const subtractMonthsIso = (todayIso: string, months: number): string => {
  const parts = todayIso.split("-").map(Number);
  const d = new Date(parts[0], (parts[1] || 1) - 1, parts[2] || 1);
  d.setMonth(d.getMonth() - months);
  return getLocalDateString(d);
};

/**
 * Reconstruye la serie temporal de saldo disponible acumulado de una hucha
 * para la ventana seleccionada (3M | 6M | 1A | ALL), cerrando exactamente
 * en `fund.available_balance`.
 */
export const buildFundEvolutionSeries = (
  fund: PersonalFundItem,
  allLedgerEvents: PersonalFundLedgerEvent[],
  range: FundRangeKey = "1A",
  todayIso: string = getLocalDateString()
): FundEvolutionResult => {
  const fundEvents = (allLedgerEvents || [])
    .filter((e) => e.subcategory_id === fund.subcategory_id && Boolean(e.event_date))
    .sort((a, b) => a.event_date.localeCompare(b.event_date));

  const endBalance = round2(fund.available_balance || 0);

  if (fundEvents.length === 0) {
    const startIso =
      range === "3M"
        ? subtractMonthsIso(todayIso, 3)
        : range === "6M"
        ? subtractMonthsIso(todayIso, 6)
        : subtractMonthsIso(todayIso, 12);
    const pts: FundEvolutionPoint[] = [
      { isoDate: startIso, balanceAfter: endBalance, dayDelta: 0, eventCount: 0, isBoundary: true },
      { isoDate: todayIso, balanceAfter: endBalance, dayDelta: 0, eventCount: 0, isBoundary: true },
    ];
    return {
      points: pts,
      periodStartBalance: endBalance,
      periodEndBalance: endBalance,
      periodDelta: 0,
      periodMaxBalance: endBalance,
    };
  }

  let cutoffIso = fundEvents[0].event_date;
  if (range === "3M") cutoffIso = subtractMonthsIso(todayIso, 3);
  else if (range === "6M") cutoffIso = subtractMonthsIso(todayIso, 6);
  else if (range === "1A") cutoffIso = subtractMonthsIso(todayIso, 12);

  let openingBalance = 0;
  const inRangeByDay = new Map<string, { delta: number; count: number }>();

  for (const ev of fundEvents) {
    if (ev.event_date < cutoffIso) {
      openingBalance = round2(openingBalance + (Number(ev.signed_amount) || 0));
    } else {
      const bucket = inRangeByDay.get(ev.event_date) || { delta: 0, count: 0 };
      bucket.delta = round2(bucket.delta + (Number(ev.signed_amount) || 0));
      bucket.count += 1;
      inRangeByDay.set(ev.event_date, bucket);
    }
  }

  const sortedDays = Array.from(inRangeByDay.keys()).sort();
  const points: FundEvolutionPoint[] = [];

  if (sortedDays.length === 0) {
    points.push({
      isoDate: cutoffIso,
      balanceAfter: openingBalance,
      dayDelta: 0,
      eventCount: 0,
      isBoundary: true,
    });
    if (todayIso > cutoffIso) {
      points.push({
        isoDate: todayIso,
        balanceAfter: endBalance,
        dayDelta: 0,
        eventCount: 0,
        isBoundary: true,
      });
    }
  } else {
    if (sortedDays[0] > cutoffIso && (openingBalance > 0 || range !== "ALL")) {
      points.push({
        isoDate: cutoffIso,
        balanceAfter: openingBalance,
        dayDelta: 0,
        eventCount: 0,
        isBoundary: true,
      });
    }

    let running = openingBalance;
    for (const day of sortedDays) {
      const bucket = inRangeByDay.get(day)!;
      running = round2(Math.max(0, running + bucket.delta));
      points.push({
        isoDate: day,
        balanceAfter: running,
        dayDelta: bucket.delta,
        eventCount: bucket.count,
      });
    }

    const lastPt = points[points.length - 1];
    if (lastPt.isoDate < todayIso) {
      points.push({
        isoDate: todayIso,
        balanceAfter: endBalance,
        dayDelta: 0,
        eventCount: 0,
        isBoundary: true,
      });
    } else {
      lastPt.balanceAfter = endBalance;
    }

    // Si solo quedó 1 punto (todo pasó hoy), duplicar inicio en 0 o apertura para trazar línea
    if (points.length === 1) {
      const only = points[0];
      const prevStart = round2(Math.max(0, only.balanceAfter - only.dayDelta));
      const prevDate = subtractMonthsIso(only.isoDate, 1);
      points.unshift({
        isoDate: prevDate,
        balanceAfter: prevStart,
        dayDelta: 0,
        eventCount: 0,
        isBoundary: true,
      });
    }
  }

  const periodStartBalance = points[0]?.balanceAfter ?? endBalance;
  const periodMaxBalance = points.reduce((acc, p) => Math.max(acc, p.balanceAfter), 0);

  return {
    points,
    periodStartBalance,
    periodEndBalance: endBalance,
    periodDelta: round2(endBalance - periodStartBalance),
    periodMaxBalance: round2(periodMaxBalance),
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
