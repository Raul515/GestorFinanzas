import {
  HistoricalTransactionItem,
  MobileCycleRuleItem,
  MobileMonthlySummary,
  MobileTransaction,
  MonthlyFixedCommitmentItem,
  SubcategoryItem,
} from "../types";
import { BudgetBlock, classifyBudgetBlock, ExpenseBudgetBlock } from "./categories";
import {
  formatShortDayMonthEs,
  getCycleDateRange,
  getDaysBetweenInclusive,
  listIsoDatesInRange,
} from "./financialCycle";
import { getLocalDateString } from "./formatters";

export type DonutSegmentKey = ExpenseBudgetBlock | "UNASSIGNED";

export interface DonutSegment {
  key: DonutSegmentKey;
  label: string;
  shortLabel: string;
  amount: number;
  percentage: number; // % sobre base visual del anillo (0-100)
  incomePercentage: number; // % sobre ingresos reales del mes (0-100+)
  targetPercentage: number | null; // 50 / 30 / 20 o null para Sin Asignar
  targetAmount: number | null;
  color: string;
  bgSoftClass: string;
  textClass: string;
  borderClass: string;
}

export interface DonutChartData {
  mode: "NORMAL" | "DEFICIT" | "NO_INCOME" | "EMPTY";
  totalIncome: number;
  totalSpent: number;
  unassignedAmount: number;
  deficitAmount: number;
  ringBase: number;
  segments: DonutSegment[];
}

export interface CalendarDayCell {
  isoDate: string; // YYYY-MM-DD
  day: number;
  monthTag?: string; // Micro-etiqueta en ciclos multi-mes (ej. "25 Nov", "1 Dic")
  inCurrentMonth: boolean;
  isToday: boolean;
  transactions: HistoricalTransactionItem[];
  blocksPresent: BudgetBlock[];
  totalExpense: number;
  totalIncome: number;
}

export interface EvolutionPoint {
  day: number;
  isoDate: string;
  dailyAmount: number;
  cumulativeAmount: number;
  fixedDailyAmount: number;
  fixedItems: Array<{ name: string; amount: number }>;
}

export interface SubcategoryBreakdownItem {
  subcategoryId: number;
  subcategoryName: string;
  fixedBudget: number;
  txAmount: number;
  realTotal: number;
  percentOfBlock: number;
}

export interface BlockKPIs {
  txCount: number;
  activeDays: number;
  avgDaily: number;
  maxDayDate: string | null;
  maxDayAmount: number;
  vsPrevMonthDelta: number | null;
  vsPrevMonthPct: number | null;
  projectedEndOfMonth: number | null;
}

export const ANALYTICS_BLOCK_COLORS: Record<
  BudgetBlock | "UNASSIGNED",
  {
    hex: string;
    fixedHex: string;
    label: string;
    shortLabel: string;
    bgSoftClass: string;
    textClass: string;
    fixedTextClass: string;
    borderClass: string;
    dotClass: string;
  }
> = {
  NEEDS: {
    hex: "#10B981",
    fixedHex: "#6EE7B7",
    label: "Necesidades Básicas (50%)",
    shortLabel: "Necesidades",
    bgSoftClass: "bg-emerald-500/10",
    textClass: "text-emerald-400",
    fixedTextClass: "text-emerald-200",
    borderClass: "border-emerald-500/30",
    dotClass: "bg-emerald-400",
  },
  WANTS: {
    hex: "#F59E0B",
    fixedHex: "#FDE68A",
    label: "Deseos (30%)",
    shortLabel: "Deseos",
    bgSoftClass: "bg-amber-500/10",
    textClass: "text-amber-400",
    fixedTextClass: "text-amber-200",
    borderClass: "border-amber-500/30",
    dotClass: "bg-amber-400",
  },
  SAVINGS: {
    hex: "#6366F1",
    fixedHex: "#A5B4FC",
    label: "Ahorro e Inversión (20%)",
    shortLabel: "Ahorro",
    bgSoftClass: "bg-indigo-500/10",
    textClass: "text-indigo-400",
    fixedTextClass: "text-indigo-200",
    borderClass: "border-indigo-500/30",
    dotClass: "bg-indigo-400",
  },
  UNASSIGNED: {
    hex: "#64748B",
    fixedHex: "#CBD5E1",
    label: "Sin Asignar",
    shortLabel: "Sin Asignar",
    bgSoftClass: "bg-slate-500/10",
    textClass: "text-slate-300",
    fixedTextClass: "text-slate-200",
    borderClass: "border-slate-500/30",
    dotClass: "bg-slate-400",
  },
  INCOME: {
    hex: "#38BDF8",
    fixedHex: "#BAE6FD",
    label: "Ingresos Netos",
    shortLabel: "Ingresos",
    bgSoftClass: "bg-sky-500/10",
    textClass: "text-sky-400",
    fixedTextClass: "text-sky-200",
    borderClass: "border-sky-500/30",
    dotClass: "bg-sky-400",
  },
};

const round2 = (n: number): number => Math.round(n * 100) / 100;

export const isHistoricalReimbursement = (
  tx: Pick<HistoricalTransactionItem, "reimburses_transaction_id" | "reimburses_mobile_event_id">
): boolean =>
  Boolean(
    tx.reimburses_transaction_id != null ||
      (tx.reimburses_mobile_event_id && tx.reimburses_mobile_event_id.trim())
  );

export const getEffectiveNetAmount = (tx: HistoricalTransactionItem): number => {
  if (isHistoricalReimbursement(tx)) return 0;
  if (typeof tx.net_amount === "number") {
    return round2(Math.max(0, tx.net_amount));
  }
  const gross = Number(tx.amount) || 0;
  const reimb = Number(tx.reimbursed_amount) || 0;
  return round2(Math.max(0, gross - reimb));
};

export const getTransactionBlock = (
  tx: Pick<HistoricalTransactionItem, "type" | "subcategory_id" | "category_name">,
  subcategories: SubcategoryItem[]
): BudgetBlock => {
  if (tx.type === "INCOME") return "INCOME";
  const found = subcategories.find((s) => s.id === tx.subcategory_id);
  if (found) {
    return classifyBudgetBlock(found);
  }
  return classifyBudgetBlock({
    category_id: 0,
    category_name: tx.category_name || "",
    category_type: "expense",
  });
};

export const getDaysInMonth = (monthStr: string): number => {
  const [y, m] = (monthStr || "").split("-").map(Number);
  if (!y || !m) return 30;
  return new Date(y, m, 0).getDate();
};

export const getPreviousMonthString = (monthStr: string): string => {
  const [y, m] = (monthStr || "").split("-").map(Number);
  if (!y || !m) return monthStr;
  const d = new Date(y, m - 2, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

/**
 * Combina transacciones del servidor (summary.transactions), fallback de historyCache
 * y cola local PENDING_SYNC del móvil, deduplicando por mobile_event_id.
 */
export const mergeMonthTransactions = (
  monthStr: string,
  summary: MobileMonthlySummary | null,
  historyCache: HistoricalTransactionItem[],
  localTransactions: MobileTransaction[],
  subcategories: SubcategoryItem[],
  cycleRules?: MobileCycleRuleItem[]
): HistoricalTransactionItem[] => {
  const subcatMap = new Map(subcategories.map((s) => [s.id, s]));
  const range =
    summary?.cycle_start_date && summary?.cycle_end_date
      ? { startDate: summary.cycle_start_date, endDate: summary.cycle_end_date }
      : getCycleDateRange(monthStr, cycleRules);

  const inCycle = (iso?: string | null) =>
    Boolean(iso && iso >= range.startDate && iso <= range.endDate);

  // Reembolsos locales pendientes (de cualquier fecha) para reflejar net_amount inmediato en Mi Mes
  const allPending = (localTransactions || []).filter((t) => t.status === "PENDING_SYNC");
  const pendingReimbByEvt = new Map<string, number>();
  const pendingReimbByTxId = new Map<number, number>();
  allPending.forEach((t) => {
    const isReimb = Boolean(
      t.reimburses_transaction_id != null ||
        (t.reimburses_mobile_event_id && t.reimburses_mobile_event_id.trim())
    );
    if (!isReimb) return;
    const amt = round2(Number(t.amount) || 0);
    if (amt <= 0) return;
    if (t.reimburses_mobile_event_id && t.reimburses_mobile_event_id.trim()) {
      const k = t.reimburses_mobile_event_id.trim();
      pendingReimbByEvt.set(k, round2((pendingReimbByEvt.get(k) || 0) + amt));
    }
    if (t.reimburses_transaction_id != null && t.reimburses_transaction_id > 0) {
      const idKey = Number(t.reimburses_transaction_id);
      pendingReimbByTxId.set(idKey, round2((pendingReimbByTxId.get(idKey) || 0) + amt));
    }
  });

  // 1. Fuente primaria: summary.transactions (si existe y viene del backend Fase 23+)
  const remoteBaseRaw =
    summary && Array.isArray(summary.transactions)
      ? summary.transactions.filter((t) => inCycle(t.date))
      : (historyCache || []).filter((t) => inCycle(t.date));

  const remoteBase: HistoricalTransactionItem[] = remoteBaseRaw.map((t) => {
    if (isHistoricalReimbursement(t) || t.type === "INCOME") return t;
    const extraReimb =
      (t.id > 0 ? pendingReimbByTxId.get(t.id) || 0 : 0) ||
      (t.mobile_event_id ? pendingReimbByEvt.get(t.mobile_event_id) || 0 : 0);
    if (extraReimb <= 0) return t;
    const prevReimb = Number(t.reimbursed_amount) || 0;
    const gross = Number(t.amount) || 0;
    const nextReimb = round2(Math.min(gross, prevReimb + extraReimb));
    return {
      ...t,
      reimbursed_amount: nextReimb,
      net_amount: round2(Math.max(0, gross - nextReimb)),
    };
  });

  // 2. Transacciones locales pendientes de sincronizar del ciclo
  const localPending: HistoricalTransactionItem[] = allPending
    .filter((t) => inCycle(t.date))
    .map((t, idx) => {
      const sub = subcatMap.get(t.subcategory_id);
      const gross = round2(Number(t.amount) || 0);
      const isReimb = Boolean(
        t.reimburses_transaction_id != null ||
          (t.reimburses_mobile_event_id && t.reimburses_mobile_event_id.trim())
      );
      const localReimb =
        !isReimb && t.type !== "INCOME" && t.event_id
          ? round2(Math.min(gross, pendingReimbByEvt.get(t.event_id) || 0))
          : 0;
      return {
        id: -100000 - idx,
        mobile_event_id: t.event_id,
        date: t.date,
        amount: gross,
        description: t.description || "",
        type: isReimb || t.type === "INCOME" ? "INCOME" : "EXPENSE",
        subcategory_id: t.subcategory_id,
        subcategory_name: t.subcategory_name || sub?.name || "Sin Subcategoría",
        category_name: sub?.category_name || "General",
        receipt_filename: t.receipt_filename ?? null,
        receipt_url: t.receipt_base64 ?? t.receipt_filename ?? null,
        is_reimbursable: Boolean(t.is_reimbursable),
        reimburses_transaction_id: t.reimburses_transaction_id ?? null,
        reimburses_mobile_event_id: t.reimburses_mobile_event_id ?? null,
        reimbursed_amount: localReimb,
        net_amount: isReimb ? gross : round2(Math.max(0, gross - localReimb)),
      };
    });

  const seenEventIds = new Set<string>();
  const merged: HistoricalTransactionItem[] = [];

  for (const item of localPending) {
    if (item.mobile_event_id) {
      seenEventIds.add(item.mobile_event_id);
    }
    merged.push(item);
  }

  for (const item of remoteBase) {
    if (item.mobile_event_id && seenEventIds.has(item.mobile_event_id)) {
      continue;
    }
    if (item.mobile_event_id) {
      seenEventIds.add(item.mobile_event_id);
    }
    merged.push(item);
  }

  return merged.sort((a, b) => {
    const cmp = (b.date || "").localeCompare(a.date || "");
    if (cmp !== 0) return cmp;
    return (b.id || 0) - (a.id || 0);
  });
};

export const getBlockSummary = (summary: MobileMonthlySummary, block: ExpenseBudgetBlock) => {
  if (block === "NEEDS") return summary.needs;
  if (block === "WANTS") return summary.wants;
  return summary.savings;
};

/**
 * Calcula el importe total fijo presupuestado (MonthlyBudget) del bloque.
 */
export const getBlockFixedBudget = (
  summary: MobileMonthlySummary | null,
  block: ExpenseBudgetBlock,
  subcategories: SubcategoryItem[]
): number => {
  if (!summary) return 0;
  const blockSummary = getBlockSummary(summary, block);
  if (typeof blockSummary.budgeted_amount === "number") {
    return round2(Math.max(0, blockSummary.budgeted_amount));
  }

  let sum = 0;
  const subcatMap = new Map(subcategories.map((s) => [s.id, s]));
  for (const item of summary.subcategories || []) {
    const subMeta = subcatMap.get(item.subcategory_id);
    const itemBlock = classifyBudgetBlock({
      category_id: subMeta?.category_id || 0,
      category_name: item.category_name || subMeta?.category_name || "",
      category_type: "expense",
    });
    if (itemBlock === block) {
      sum += Number(item.budget) || 0;
    }
  }
  return round2(Math.max(0, sum));
};

export const buildDonutChartData = (summary: MobileMonthlySummary): DonutChartData => {
  const totalIncome = round2(Math.max(0, Number(summary.total_income) || 0));
  const needsSpent = round2(Math.max(0, Number(summary.needs.spent) || 0));
  const wantsSpent = round2(Math.max(0, Number(summary.wants.spent) || 0));
  const savingsSpent = round2(Math.max(0, Number(summary.savings.spent) || 0));
  const totalSpent = round2(Math.max(0, Number(summary.total_spent) || needsSpent + wantsSpent + savingsSpent));

  if (totalIncome <= 0 && totalSpent <= 0) {
    return {
      mode: "EMPTY",
      totalIncome: 0,
      totalSpent: 0,
      unassignedAmount: 0,
      deficitAmount: 0,
      ringBase: 0,
      segments: [],
    };
  }

  let mode: DonutChartData["mode"] = "NORMAL";
  let unassignedAmount = 0;
  let deficitAmount = 0;
  let ringBase = totalIncome;

  if (totalIncome <= 0) {
    mode = "NO_INCOME";
    ringBase = totalSpent;
  } else if (totalSpent > totalIncome) {
    mode = "DEFICIT";
    deficitAmount = round2(totalSpent - totalIncome);
    ringBase = totalSpent;
  } else {
    mode = "NORMAL";
    unassignedAmount = round2(Math.max(0, totalIncome - totalSpent));
    ringBase = totalIncome;
  }

  const makeSegment = (
    key: DonutSegmentKey,
    amount: number,
    targetPercentage: number | null,
    targetAmount: number | null
  ): DonutSegment => {
    const meta = ANALYTICS_BLOCK_COLORS[key];
    return {
      key,
      label: meta.label,
      shortLabel: meta.shortLabel,
      amount: round2(amount),
      percentage: ringBase > 0 ? round2((amount / ringBase) * 100) : 0,
      incomePercentage: totalIncome > 0 ? round2((amount / totalIncome) * 100) : 0,
      targetPercentage,
      targetAmount,
      color: meta.hex,
      bgSoftClass: meta.bgSoftClass,
      textClass: meta.textClass,
      borderClass: meta.borderClass,
    };
  };

  const segments: DonutSegment[] = [
    makeSegment("NEEDS", needsSpent, 50, summary.needs.budget),
    makeSegment("WANTS", wantsSpent, 30, summary.wants.budget),
    makeSegment("SAVINGS", savingsSpent, 20, summary.savings.budget),
  ];

  if (mode === "NORMAL" && unassignedAmount > 0) {
    segments.push(makeSegment("UNASSIGNED", unassignedAmount, null, null));
  }

  return {
    mode,
    totalIncome,
    totalSpent,
    unassignedAmount,
    deficitAmount,
    ringBase,
    segments,
  };
};

/**
 * Construye la matriz de calendario mensual (Lunes a Domingo).
 */
export const buildCalendarMatrix = (
  monthStr: string,
  monthTransactions: HistoricalTransactionItem[],
  subcategories: SubcategoryItem[],
  filterBlock?: ExpenseBudgetBlock,
  cycleRange?: { startDate: string; endDate: string; isNaturalMonth?: boolean }
): CalendarDayCell[][] => {
  const range = cycleRange || getCycleDateRange(monthStr);
  const { startDate, endDate } = range;
  const isCrossMonth = startDate.slice(0, 7) !== endDate.slice(0, 7);
  const [sy, sm, sd] = startDate.split("-").map(Number);
  const [ey, em, ed] = endDate.split("-").map(Number);
  if (!sy || !sm || !sd || !ey || !em || !ed) return [];

  const firstCycleDate = new Date(sy, sm - 1, sd);
  const lastCycleDate = new Date(ey, em - 1, ed);
  // 0=Lun, 1=Mar, ..., 6=Dom
  const startOffset = (firstCycleDate.getDay() + 6) % 7;
  const endOffset = 6 - ((lastCycleDate.getDay() + 6) % 7);

  const gridStart = new Date(sy, sm - 1, sd - startOffset);
  const gridEnd = new Date(ey, em - 1, ed + endOffset);
  const todayIso = getLocalDateString();

  const txByDate = new Map<string, HistoricalTransactionItem[]>();
  for (const tx of monthTransactions) {
    if (!tx.date) continue;
    if (filterBlock && isHistoricalReimbursement(tx)) continue;
    const block = getTransactionBlock(tx, subcategories);
    if (filterBlock && block !== filterBlock) continue;
    const list = txByDate.get(tx.date) || [];
    list.push(tx);
    txByDate.set(tx.date, list);
  }

  const cells: CalendarDayCell[] = [];
  const cursor = new Date(gridStart);
  let guard = 0;
  while (cursor <= gridEnd && guard < 140) {
    const isoDate = getLocalDateString(cursor);
    const inCurrentMonth = isoDate >= startDate && isoDate <= endDate;
    const dayNum = cursor.getDate();
    const dayTxs = inCurrentMonth ? txByDate.get(isoDate) || [] : [];

    const blockOrder: BudgetBlock[] = ["NEEDS", "WANTS", "SAVINGS", "INCOME"];
    const presentSet = new Set<BudgetBlock>();
    let totalExpense = 0;
    let totalIncome = 0;

    for (const tx of dayTxs) {
      if (isHistoricalReimbursement(tx)) {
        presentSet.add("INCOME");
        continue;
      }
      const b = getTransactionBlock(tx, subcategories);
      presentSet.add(b);
      if (b === "INCOME") totalIncome += Number(tx.amount) || 0;
      else totalExpense += getEffectiveNetAmount(tx);
    }

    const monthTag =
      isCrossMonth && inCurrentMonth && (isoDate === startDate || dayNum === 1)
        ? formatShortDayMonthEs(isoDate)
        : undefined;

    cells.push({
      isoDate,
      day: dayNum,
      monthTag,
      inCurrentMonth,
      isToday: isoDate === todayIso,
      transactions: dayTxs,
      blocksPresent: blockOrder.filter((b) => presentSet.has(b)),
      totalExpense: round2(totalExpense),
      totalIncome: round2(totalIncome),
    });

    cursor.setDate(cursor.getDate() + 1);
    guard++;
  }

  const weeks: CalendarDayCell[][] = [];
  for (let i = 0; i < cells.length; i += 7) {
    weeks.push(cells.slice(i, i + 7));
  }
  return weeks;
};

/**
 * Construye la serie evolutiva del ciclo (Opción 2C):
 * - Acumulado: arranca en primer día del ciclo con fixedBudget + txs de ese día.
 * - Diario: suma de transacciones reales de cada día.
 */
export const buildBlockEvolutionSeries = (
  monthStr: string,
  blockTxs: HistoricalTransactionItem[],
  fixedBudget: number,
  cycleRange?: { startDate: string; endDate: string },
  blockFixedCommitments?: MonthlyFixedCommitmentItem[]
): EvolutionPoint[] => {
  const { startDate, endDate } = cycleRange || getCycleDateRange(monthStr);
  const todayIso = getLocalDateString();
  const effectiveEnd =
    todayIso < startDate ? startDate : todayIso > endDate ? endDate : todayIso;
  const dates = listIsoDatesInRange(startDate, effectiveEnd);

  const dailyTotals = new Map<string, number>();
  for (const tx of blockTxs) {
    if (tx.date && !isHistoricalReimbursement(tx)) {
      const netVal = getEffectiveNetAmount(tx);
      if (netVal > 0) {
        dailyTotals.set(tx.date, round2((dailyTotals.get(tx.date) || 0) + netVal));
      }
    }
  }

  const fixedByDate = new Map<string, Array<{ name: string; amount: number }>>();
  for (const fc of blockFixedCommitments || []) {
    if (fc.due_date && fc.amount > 0) {
      const arr = fixedByDate.get(fc.due_date) || [];
      arr.push({ name: fc.name, amount: round2(fc.amount) });
      fixedByDate.set(fc.due_date, arr);
    }
  }

  const series: EvolutionPoint[] = [];
  let running = round2(Math.max(0, fixedBudget));

  dates.forEach((isoDate, idx) => {
    const dayAmt = round2(dailyTotals.get(isoDate) || 0);
    const dayFixedList = fixedByDate.get(isoDate) || [];
    const fixedDayAmt = round2(dayFixedList.reduce((acc, item) => acc + item.amount, 0));
    running = round2(running + dayAmt);
    series.push({
      day: idx + 1,
      isoDate,
      dailyAmount: dayAmt,
      cumulativeAmount: running,
      fixedDailyAmount: fixedDayAmt,
      fixedItems: dayFixedList,
    });
  });

  return series;
};

export const buildBlockSubcategoryBreakdown = (
  summary: MobileMonthlySummary,
  block: ExpenseBudgetBlock,
  blockTxs: HistoricalTransactionItem[],
  subcategories: SubcategoryItem[]
): SubcategoryBreakdownItem[] => {
  const subcatMap = new Map(subcategories.map((s) => [s.id, s]));
  const txSumBySubcat = new Map<number, number>();

  for (const tx of blockTxs) {
    if (isHistoricalReimbursement(tx)) continue;
    txSumBySubcat.set(
      tx.subcategory_id,
      round2((txSumBySubcat.get(tx.subcategory_id) || 0) + getEffectiveNetAmount(tx))
    );
  }

  const items: SubcategoryBreakdownItem[] = [];
  let blockTotal = 0;

  for (const sub of summary.subcategories || []) {
    const subMeta = subcatMap.get(sub.subcategory_id);
    const subBlock = classifyBudgetBlock({
      category_id: subMeta?.category_id || 0,
      category_name: sub.category_name || subMeta?.category_name || "",
      category_type: "expense",
    });
    if (subBlock !== block) continue;

    const fixedBudget = round2(Math.max(0, Number(sub.budget) || 0));
    const txAmount = round2(Math.max(0, txSumBySubcat.get(sub.subcategory_id) || 0));
    const realTotal = round2(Math.max(Number(sub.spent) || 0, fixedBudget + txAmount));
    if (realTotal <= 0 && fixedBudget <= 0) continue;

    blockTotal += realTotal;
    items.push({
      subcategoryId: sub.subcategory_id,
      subcategoryName: sub.subcategory_name,
      fixedBudget,
      txAmount: txAmount > 0 ? txAmount : round2(Math.max(0, realTotal - fixedBudget)),
      realTotal,
      percentOfBlock: 0,
    });
  }

  return items
    .map((item) => ({
      ...item,
      percentOfBlock: blockTotal > 0 ? round2((item.realTotal / blockTotal) * 100) : 0,
    }))
    .sort((a, b) => b.realTotal - a.realTotal);
};

export const computeBlockKPIs = (
  monthStr: string,
  block: ExpenseBudgetBlock,
  blockTxs: HistoricalTransactionItem[],
  fixedBudget: number,
  totalSpent: number,
  prevSummary?: MobileMonthlySummary | null,
  cycleRange?: { startDate: string; endDate: string }
): BlockKPIs => {
  const byDay = new Map<string, number>();
  let netTxCount = 0;
  for (const tx of blockTxs) {
    if (!tx.date || isHistoricalReimbursement(tx)) continue;
    netTxCount += 1;
    const netVal = getEffectiveNetAmount(tx);
    if (netVal > 0) {
      byDay.set(tx.date, round2((byDay.get(tx.date) || 0) + netVal));
    }
  }

  let maxDayDate: string | null = null;
  let maxDayAmount = 0;
  byDay.forEach((amt, iso) => {
    if (amt > maxDayAmount) {
      maxDayAmount = amt;
      maxDayDate = iso;
    }
  });

  const { startDate, endDate } = cycleRange || getCycleDateRange(monthStr);
  const todayIso = getLocalDateString();
  const isCurrentCycle = todayIso >= startDate && todayIso <= endDate;
  const daysInCycle = getDaysBetweenInclusive(startDate, endDate);
  const elapsedDays = isCurrentCycle
    ? getDaysBetweenInclusive(startDate, todayIso)
    : daysInCycle;

  const avgDaily = elapsedDays > 0 ? round2(totalSpent / elapsedDays) : 0;

  let vsPrevMonthDelta: number | null = null;
  let vsPrevMonthPct: number | null = null;
  if (prevSummary) {
    const prevSpent = round2(Number(getBlockSummary(prevSummary, block).spent) || 0);
    vsPrevMonthDelta = round2(totalSpent - prevSpent);
    vsPrevMonthPct = prevSpent > 0 ? round2(((totalSpent - prevSpent) / prevSpent) * 100) : null;
  }

  // Proyección solo en el ciclo actual: fijo + ritmo variable diario * días del ciclo
  let projectedEndOfMonth: number | null = null;
  if (isCurrentCycle && elapsedDays > 0) {
    const variableSpent = Math.max(0, totalSpent - fixedBudget);
    projectedEndOfMonth = round2(fixedBudget + (variableSpent / elapsedDays) * daysInCycle);
  }

  return {
    txCount: netTxCount,
    activeDays: byDay.size,
    avgDaily,
    maxDayDate,
    maxDayAmount: round2(maxDayAmount),
    vsPrevMonthDelta,
    vsPrevMonthPct,
    projectedEndOfMonth,
  };
};
