import {
  EmergencyFundSummary,
  MobileCycleRuleItem,
  MobileMonthlySummary,
  MobileTransaction,
  PersonalFundItem,
  PersonalFundsOverviewData,
  QueuedFundMovement,
  SubcategoryItem,
} from "../types";
import { classifyBudgetBlock, isIncomeSubcategory } from "../utils/categories";
import { getCycleDateRange } from "../utils/financialCycle";
import { getLocalMonthString } from "../utils/formatters";

const round2 = (n: number): number => Math.round(n * 100) / 100;
const calcPct = (spent: number, budget: number): number =>
  budget > 0 ? Math.round((spent / budget) * 1000) / 10 : spent > 0 ? 100 : 0;

/**
 * Motor puro de cálculo offline 50/30/20 (sin acceso directo a localStorage).
 */
export const computeOfflineMonthlySummary = (
  monthStr: string,
  transactions: MobileTransaction[],
  subcategories: SubcategoryItem[],
  emergencyFund?: EmergencyFundSummary,
  cycleRules?: MobileCycleRuleItem[]
): MobileMonthlySummary => {
  const targetMonth = monthStr || getLocalMonthString();
  const { startDate, endDate, cycleStartDay } = getCycleDateRange(targetMonth, cycleRules);
  const subcatMap = new Map<number, SubcategoryItem>();
  subcategories.forEach((s) => subcatMap.set(s.id, s));

  const monthTxs = (transactions || []).filter(
    (t) => t.date && t.date >= startDate && t.date <= endDate
  );
  let spent = 0;
  let income = 0;
  let needsSpent = 0;
  let wantsSpent = 0;
  let savingsSpent = 0;
  const subcatSpentMap: Record<number, number> = {};

  monthTxs.forEach((t) => {
    const amt = Number(t.amount) || 0;
    if (t.type === "INCOME") {
      income += amt;
      return;
    }
    spent += amt;
    const sub = subcatMap.get(t.subcategory_id);
    const block = classifyBudgetBlock(sub);
    if (block === "NEEDS") {
      needsSpent += amt;
    } else if (block === "SAVINGS") {
      savingsSpent += amt;
    } else {
      wantsSpent += amt;
    }
    if (t.subcategory_id) {
      subcatSpentMap[t.subcategory_id] = (subcatSpentMap[t.subcategory_id] || 0) + amt;
    }
  });

  const baseIncome = round2(income);
  const needsTarget = round2(baseIncome * 0.5);
  const wantsTarget = round2(baseIncome * 0.3);
  const savingsTarget = round2(baseIncome * 0.2);

  return {
    month: targetMonth,
    total_income: baseIncome,
    total_spent: round2(spent),
    remaining_budget: round2(baseIncome - spent),
    needs: {
      category_name: "Necesidades Básicas (50%)",
      rule_percentage: 50,
      spent: round2(needsSpent),
      budget: needsTarget,
      remaining: round2(needsTarget - needsSpent),
      progress_percentage: calcPct(needsSpent, needsTarget),
    },
    wants: {
      category_name: "Deseos (30%)",
      rule_percentage: 30,
      spent: round2(wantsSpent),
      budget: wantsTarget,
      remaining: round2(wantsTarget - wantsSpent),
      progress_percentage: calcPct(wantsSpent, wantsTarget),
    },
    savings: {
      category_name: "Ahorro e Inversión (20%)",
      rule_percentage: 20,
      spent: round2(savingsSpent),
      budget: savingsTarget,
      remaining: round2(savingsTarget - savingsSpent),
      progress_percentage: calcPct(savingsSpent, savingsTarget),
    },
    emergency_fund: emergencyFund || {
      current_amount: 0,
      target_amount: 0,
      months_covered: 0,
      is_funded: false,
    },
    subcategories: subcategories
      .filter((s) => !isIncomeSubcategory(s))
      .map((s) => ({
        subcategory_id: s.id,
        subcategory_name: s.name,
        category_name: s.category_name,
        spent: round2(subcatSpentMap[s.id] || 0),
        budget: 0,
      })),
    cycle_start_day: cycleStartDay,
    cycle_start_date: startDate,
    cycle_end_date: endDate,
  };
};

/**
 * Superpone transacciones locales aún no sincronizadas (PENDING_SYNC) sobre un resumen base.
 */
export const overlayPendingTransactionsOnSummary = (
  base: MobileMonthlySummary,
  pendingTxs: MobileTransaction[],
  subcategories: SubcategoryItem[],
  cycleRules?: MobileCycleRuleItem[]
): MobileMonthlySummary => {
  const range =
    base.cycle_start_date && base.cycle_end_date
      ? { startDate: base.cycle_start_date, endDate: base.cycle_end_date }
      : getCycleDateRange(base.month, cycleRules);
  const monthPending = (pendingTxs || []).filter(
    (t) => t.status === "PENDING_SYNC" && t.date && t.date >= range.startDate && t.date <= range.endDate
  );
  if (monthPending.length === 0) return base;

  const subcatMap = new Map<number, SubcategoryItem>();
  subcategories.forEach((s) => subcatMap.set(s.id, s));

  let extraIncome = 0;
  let extraSpent = 0;
  let extraNeeds = 0;
  let extraWants = 0;
  let extraSavings = 0;
  const extraSubcat: Record<number, number> = {};

  monthPending.forEach((t) => {
    const amt = Number(t.amount) || 0;
    if (t.type === "INCOME") {
      extraIncome += amt;
      return;
    }
    extraSpent += amt;
    const block = classifyBudgetBlock(subcatMap.get(t.subcategory_id));
    if (block === "NEEDS") extraNeeds += amt;
    else if (block === "SAVINGS") extraSavings += amt;
    else extraWants += amt;

    if (t.subcategory_id) {
      extraSubcat[t.subcategory_id] = (extraSubcat[t.subcategory_id] || 0) + amt;
    }
  });

  const totalIncome = round2(base.total_income + extraIncome);
  const totalSpent = round2(base.total_spent + extraSpent);
  const needsBudget = extraIncome > 0 ? round2(totalIncome * 0.5) : base.needs.budget;
  const wantsBudget = extraIncome > 0 ? round2(totalIncome * 0.3) : base.wants.budget;
  const savingsBudget = extraIncome > 0 ? round2(totalIncome * 0.2) : base.savings.budget;

  const needsSpent = round2(base.needs.spent + extraNeeds);
  const wantsSpent = round2(base.wants.spent + extraWants);
  const savingsSpent = round2(base.savings.spent + extraSavings);

  return {
    ...base,
    total_income: totalIncome,
    total_spent: totalSpent,
    remaining_budget: round2(totalIncome - totalSpent),
    needs: {
      ...base.needs,
      spent: needsSpent,
      budget: needsBudget,
      remaining: round2(needsBudget - needsSpent),
      progress_percentage: calcPct(needsSpent, needsBudget),
    },
    wants: {
      ...base.wants,
      spent: wantsSpent,
      budget: wantsBudget,
      remaining: round2(wantsBudget - wantsSpent),
      progress_percentage: calcPct(wantsSpent, wantsBudget),
    },
    savings: {
      ...base.savings,
      spent: savingsSpent,
      budget: savingsBudget,
      remaining: round2(savingsBudget - savingsSpent),
      progress_percentage: calcPct(savingsSpent, savingsBudget),
    },
    subcategories: base.subcategories.map((s) => ({
      ...s,
      spent: round2(s.spent + (extraSubcat[s.subcategory_id] || 0)),
    })),
  };
};

/**
 * Proyecta optimísticamente sobre la última caché de fondos las transacciones
 * y los movimientos de huchas aún pendientes de sincronizar (orden FIFO).
 */
export const projectOfflinePersonalFundsOverview = (
  cachedOverview: PersonalFundsOverviewData | null,
  pendingTransactions: MobileTransaction[],
  queuedFundMovements: QueuedFundMovement[]
): PersonalFundsOverviewData => {
  const baseFunds: PersonalFundItem[] = (cachedOverview?.funds || []).map((f) => ({ ...f }));
  const byId = new Map<number, PersonalFundItem>();
  baseFunds.forEach((f) => byId.set(f.subcategory_id, f));

  // 1. Transacciones locales PENDING_SYNC en subcategorías de huchas
  (pendingTransactions || [])
    .filter((t) => t.status === "PENDING_SYNC" && t.type !== "INCOME")
    .forEach((t) => {
      const target = byId.get(t.subcategory_id);
      const amt = round2(Number(t.amount) || 0);
      if (target && amt > 0) {
        target.tx_contributed = round2(target.tx_contributed + amt);
        target.available_balance = round2(target.available_balance + amt);
      }
    });

  // 2. Cola FIFO de movimientos de huchas PENDING_SYNC
  let extraWithdrawn = 0;
  const pendingFifo = [...(queuedFundMovements || [])]
    .filter((m) => m.status === "PENDING_SYNC")
    .sort((a, b) => (a.created_at_utc || "").localeCompare(b.created_at_utc || ""));

  pendingFifo.forEach((mov) => {
    const src = byId.get(mov.subcategory_id);
    const amt = round2(Number(mov.amount) || 0);

    if (mov.action_type === "WITHDRAWAL" && src && amt > 0) {
      src.withdrawn_total = round2(src.withdrawn_total + amt);
      src.available_balance = round2(Math.max(0, src.available_balance - amt));
      extraWithdrawn = round2(extraWithdrawn + amt);
    } else if (mov.action_type === "TRANSFER" && src && mov.to_subcategory_id && amt > 0) {
      const dst = byId.get(mov.to_subcategory_id);
      src.transfers_out = round2(src.transfers_out + amt);
      src.available_balance = round2(Math.max(0, src.available_balance - amt));
      if (dst) {
        dst.transfers_in = round2(dst.transfers_in + amt);
        dst.available_balance = round2(dst.available_balance + amt);
      }
    } else if (mov.action_type === "CONFIG" && src) {
      const nextTarget = mov.target_amount && mov.target_amount > 0 ? round2(mov.target_amount) : null;
      src.target_amount = nextTarget;
    }
  });

  // 3. Recalcular porcentajes y totales globales
  let totalSavings = 0;
  let totalWants = 0;
  baseFunds.forEach((f) => {
    if (f.target_amount && f.target_amount > 0) {
      f.progress_percentage = Math.min(100, Math.round((f.available_balance / f.target_amount) * 1000) / 10);
    } else {
      f.progress_percentage = null;
    }
    if (f.category_block === "SAVINGS") {
      totalSavings = round2(totalSavings + f.available_balance);
    } else {
      totalWants = round2(totalWants + f.available_balance);
    }
  });

  return {
    total_available: round2(totalSavings + totalWants),
    total_savings_funds: totalSavings,
    total_wants_reserves: totalWants,
    total_withdrawn: round2((cachedOverview?.total_withdrawn || 0) + extraWithdrawn),
    funds: baseFunds,
    movements: cachedOverview?.movements || [],
    emergency_fund_status: cachedOverview?.emergency_fund_status || null,
  };
};
