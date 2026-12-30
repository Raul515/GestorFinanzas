import {
  EmergencyFundSummary,
  MobileCycleRuleItem,
  MobileMonthlySummary,
  MobileTransaction,
  PersonalFundItem,
  PersonalFundLedgerEvent,
  PersonalFundLedgerEventType,
  PersonalFundsOverviewData,
  QueuedFundMovement,
  QueuedTransactionEdit,
  SubcategoryItem,
} from "../types";
import { classifyBudgetBlock, isIncomeSubcategory } from "../utils/categories";
import { getCycleDateRange } from "../utils/financialCycle";
import { getLocalMonthString } from "../utils/formatters";

const round2 = (n: number): number => Math.round(n * 100) / 100;
const calcPct = (spent: number, budget: number): number =>
  budget > 0 ? Math.round((spent / budget) * 1000) / 10 : spent > 0 ? 100 : 0;

export const isLinkedMobileReimbursement = (
  tx: Pick<MobileTransaction, "reimburses_transaction_id" | "reimburses_mobile_event_id">
): boolean =>
  Boolean(
    tx.reimburses_transaction_id != null ||
      (tx.reimburses_mobile_event_id && tx.reimburses_mobile_event_id.trim())
  );

/**
 * Motor puro de cálculo offline 50/30/20 (sin acceso directo a localStorage).
 * Soporta reembolsos vinculados (Spec 020 RF-3): no inflan ingresos y descuentan el gasto original.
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

  const allTxs = (transactions || []).filter((t) => t.status !== "SYNC_ERROR");
  const reimbByEventId = new Map<string, number>();
  allTxs.forEach((t) => {
    if (isLinkedMobileReimbursement(t) && t.reimburses_mobile_event_id) {
      const key = t.reimburses_mobile_event_id.trim();
      reimbByEventId.set(key, round2((reimbByEventId.get(key) || 0) + (Number(t.amount) || 0)));
    }
  });

  const monthTxs = allTxs.filter((t) => t.date && t.date >= startDate && t.date <= endDate);
  let spent = 0;
  let income = 0;
  let needsSpent = 0;
  let wantsSpent = 0;
  let savingsSpent = 0;
  const subcatSpentMap: Record<number, number> = {};

  monthTxs.forEach((t) => {
    if (isLinkedMobileReimbursement(t)) {
      return;
    }
    const gross = Number(t.amount) || 0;
    if (t.type === "INCOME") {
      income += gross;
      return;
    }
    const reimb = t.event_id ? reimbByEventId.get(t.event_id) || 0 : 0;
    const amt = round2(Math.max(0, gross - reimb));
    if (amt <= 0) return;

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
 * Respeta la imputación de reembolsos al gasto original (incluso si el Bizum llega en el ciclo siguiente).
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
  const allPending = (pendingTxs || []).filter((t) => t.status === "PENDING_SYNC");
  if (allPending.length === 0) return base;

  const subcatMap = new Map<number, SubcategoryItem>();
  subcategories.forEach((s) => subcatMap.set(s.id, s));

  // Reembolsos pendientes agrupados por event_id local y por id SQLite remoto
  const pendingReimbByEventId = new Map<string, number>();
  const pendingReimbByTxId = new Map<number, number>();
  allPending.forEach((t) => {
    if (!isLinkedMobileReimbursement(t)) return;
    const amt = round2(Number(t.amount) || 0);
    if (amt <= 0) return;
    if (t.reimburses_mobile_event_id && t.reimburses_mobile_event_id.trim()) {
      const k = t.reimburses_mobile_event_id.trim();
      pendingReimbByEventId.set(k, round2((pendingReimbByEventId.get(k) || 0) + amt));
    }
    if (t.reimburses_transaction_id != null && t.reimburses_transaction_id > 0) {
      const idKey = Number(t.reimburses_transaction_id);
      pendingReimbByTxId.set(idKey, round2((pendingReimbByTxId.get(idKey) || 0) + amt));
    }
  });

  let extraIncome = 0;
  let extraSpent = 0;
  let extraNeeds = 0;
  let extraWants = 0;
  let extraSavings = 0;
  const extraSubcat: Record<number, number> = {};

  const addBlockDelta = (subcatId: number, delta: number) => {
    if (delta === 0) return;
    extraSpent = round2(extraSpent + delta);
    const block = classifyBudgetBlock(subcatMap.get(subcatId));
    if (block === "NEEDS") extraNeeds = round2(extraNeeds + delta);
    else if (block === "SAVINGS") extraSavings = round2(extraSavings + delta);
    else extraWants = round2(extraWants + delta);
    if (subcatId) {
      extraSubcat[subcatId] = round2((extraSubcat[subcatId] || 0) + delta);
    }
  };

  // 1. Transacciones nuevas PENDING_SYNC pertenecientes a este ciclo
  const monthPending = allPending.filter(
    (t) => t.date && t.date >= range.startDate && t.date <= range.endDate
  );
  let hasAnyChange = false;

  monthPending.forEach((t) => {
    if (isLinkedMobileReimbursement(t)) {
      return; // Los reembolsos vinculados no suman ingresos ni gastos propios
    }
    const gross = round2(Number(t.amount) || 0);
    if (gross <= 0) return;
    hasAnyChange = true;

    if (t.type === "INCOME") {
      extraIncome = round2(extraIncome + gross);
      return;
    }
    const reimb = t.event_id ? pendingReimbByEventId.get(t.event_id) || 0 : 0;
    const netAmt = round2(Math.max(0, gross - reimb));
    addBlockDelta(t.subcategory_id, netAmt);
  });

  // 2. Reembolsos PENDING_SYNC (de cualquier fecha) que compensen un gasto ya sincronizado en este ciclo
  if (Array.isArray(base.transactions) && (pendingReimbByTxId.size > 0 || pendingReimbByEventId.size > 0)) {
    base.transactions.forEach((remoteTx) => {
      if (remoteTx.type === "INCOME" || remoteTx.reimburses_transaction_id != null) return;
      let pendingReimb = 0;
      if (remoteTx.id > 0 && pendingReimbByTxId.has(remoteTx.id)) {
        pendingReimb += pendingReimbByTxId.get(remoteTx.id) || 0;
      } else if (remoteTx.mobile_event_id && pendingReimbByEventId.has(remoteTx.mobile_event_id)) {
        pendingReimb += pendingReimbByEventId.get(remoteTx.mobile_event_id) || 0;
      }
      if (pendingReimb > 0) {
        const currentNet =
          typeof remoteTx.net_amount === "number"
            ? remoteTx.net_amount
            : Math.max(0, (Number(remoteTx.amount) || 0) - (Number(remoteTx.reimbursed_amount) || 0));
        const effectiveDeduction = round2(Math.min(Math.max(0, currentNet), pendingReimb));
        if (effectiveDeduction > 0) {
          hasAnyChange = true;
          addBlockDelta(remoteTx.subcategory_id, -effectiveDeduction);
        }
      }
    });
  }

  if (!hasAnyChange) return base;

  const totalIncome = round2(base.total_income + extraIncome);
  const totalSpent = round2(Math.max(0, base.total_spent + extraSpent));
  const needsBudget = extraIncome > 0 ? round2(totalIncome * 0.5) : base.needs.budget;
  const wantsBudget = extraIncome > 0 ? round2(totalIncome * 0.3) : base.wants.budget;
  const savingsBudget = extraIncome > 0 ? round2(totalIncome * 0.2) : base.savings.budget;

  const needsSpent = round2(Math.max(0, base.needs.spent + extraNeeds));
  const wantsSpent = round2(Math.max(0, base.wants.spent + extraWants));
  const savingsSpent = round2(Math.max(0, base.savings.spent + extraSavings));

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
      spent: round2(Math.max(0, s.spent + (extraSubcat[s.subcategory_id] || 0))),
    })),
  };
};

const LEDGER_EVENT_TYPE_ORDER: Record<PersonalFundLedgerEventType, number> = {
  ADJUSTMENT: 0,
  BUDGET: 1,
  CONTRIBUTION: 2,
  TRANSFER_IN: 3,
  TRANSFER_OUT: 4,
  WITHDRAWAL: 5,
  RESET: 6,
};

/**
 * Proyecta optimísticamente sobre la última caché de fondos las transacciones,
 * ediciones offline pendientes (Spec 021) y movimientos de huchas FIFO (Spec 016/022),
 * manteniendo cuadre exacto entre `funds` y `ledger_events`.
 */
export const projectOfflinePersonalFundsOverview = (
  cachedOverview: PersonalFundsOverviewData | null,
  pendingTransactions: MobileTransaction[],
  queuedFundMovements: QueuedFundMovement[],
  pendingEdits: QueuedTransactionEdit[] = []
): PersonalFundsOverviewData => {
  const baseFunds: PersonalFundItem[] = (cachedOverview?.funds || []).map((f) => ({ ...f }));
  const byId = new Map<number, PersonalFundItem>();
  baseFunds.forEach((f) => byId.set(f.subcategory_id, f));

  const projectedLedger: PersonalFundLedgerEvent[] = (cachedOverview?.ledger_events || []).map((ev) => ({
    ...ev,
    tags: ev.tags ? [...ev.tags] : [],
  }));

  // 0. Aplicar ediciones offline pendientes (PENDING_EDITS - Spec 021) sobre aportaciones existentes
  if (pendingEdits && pendingEdits.length > 0) {
    for (const edit of pendingEdits) {
      const idx = projectedLedger.findIndex(
        (ev) =>
          ev.event_type === "CONTRIBUTION" &&
          ((edit.mobile_event_id && ev.mobile_event_id === edit.mobile_event_id) ||
            (edit.server_id && ev.source_id === edit.server_id) ||
            ev.mobile_event_id === edit.identifier ||
            (ev.source_id != null && String(ev.source_id) === edit.identifier))
      );
      if (idx === -1) continue;
      const existing = projectedLedger[idx];
      const oldSubId = existing.subcategory_id;
      const newSubId = edit.subcategory_id ?? oldSubId;
      const oldAmt = round2(existing.signed_amount);
      const newAmt = edit.amount !== undefined ? round2(Math.max(0, edit.amount)) : oldAmt;

      const oldFund = byId.get(oldSubId);
      const newFund = byId.get(newSubId);

      if (oldFund) {
        oldFund.tx_contributed = round2(Math.max(0, oldFund.tx_contributed - oldAmt));
        oldFund.available_balance = round2(Math.max(0, oldFund.available_balance - oldAmt));
      }
      if (newFund && newAmt > 0 && edit.type !== "INCOME") {
        newFund.tx_contributed = round2(newFund.tx_contributed + newAmt);
        newFund.available_balance = round2(newFund.available_balance + newAmt);
        projectedLedger[idx] = {
          ...existing,
          subcategory_id: newSubId,
          event_date: edit.date ?? existing.event_date,
          signed_amount: newAmt,
          amount: newAmt,
          description: edit.description ?? existing.description,
          tags: edit.tags ?? existing.tags,
          is_pending: true,
        };
      } else {
        projectedLedger.splice(idx, 1);
      }
    }
  }

  const allPending = (pendingTransactions || []).filter((t) => t.status === "PENDING_SYNC");
  const pendingReimbByEvt = new Map<string, number>();
  allPending.forEach((t) => {
    if (isLinkedMobileReimbursement(t) && t.reimburses_mobile_event_id) {
      const k = t.reimburses_mobile_event_id.trim();
      pendingReimbByEvt.set(k, round2((pendingReimbByEvt.get(k) || 0) + (Number(t.amount) || 0)));
    }
  });

  // 1. Transacciones locales PENDING_SYNC en subcategorías de huchas (netas de reembolsos locales)
  allPending
    .filter((t) => t.type !== "INCOME" && !isLinkedMobileReimbursement(t))
    .forEach((t) => {
      const target = byId.get(t.subcategory_id);
      const reimb = t.event_id ? pendingReimbByEvt.get(t.event_id) || 0 : 0;
      const amt = round2(Math.max(0, (Number(t.amount) || 0) - reimb));
      if (target && amt > 0) {
        target.tx_contributed = round2(target.tx_contributed + amt);
        target.available_balance = round2(target.available_balance + amt);
        projectedLedger.push({
          event_key: `pending-tx:${t.event_id}`,
          subcategory_id: t.subcategory_id,
          event_type: "CONTRIBUTION",
          event_date: t.date,
          signed_amount: amt,
          amount: amt,
          description: (t.description || "").trim() || target.subcategory_name,
          mobile_event_id: t.event_id,
          tags: t.tags ? [...t.tags] : [],
          is_pending: true,
        });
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
      projectedLedger.push({
        event_key: `pending-mov:${mov.event_id}`,
        subcategory_id: src.subcategory_id,
        event_type: "WITHDRAWAL",
        event_date: mov.movement_date,
        signed_amount: -amt,
        amount: amt,
        description: (mov.description || "").trim() || `Retirada de ${src.subcategory_name}`,
        mobile_event_id: mov.event_id,
        is_pending: true,
      });
    } else if (mov.action_type === "TRANSFER" && src && mov.to_subcategory_id && amt > 0) {
      const dst = byId.get(mov.to_subcategory_id);
      src.transfers_out = round2(src.transfers_out + amt);
      src.available_balance = round2(Math.max(0, src.available_balance - amt));
      projectedLedger.push({
        event_key: `pending-tr-out:${mov.event_id}`,
        subcategory_id: src.subcategory_id,
        event_type: "TRANSFER_OUT",
        event_date: mov.movement_date,
        signed_amount: -amt,
        amount: amt,
        description:
          (mov.description || "").trim() ||
          `Traspaso hacia ${mov.to_subcategory_name || dst?.subcategory_name || "hucha"}`,
        mobile_event_id: mov.event_id,
        is_pending: true,
      });
      if (dst) {
        dst.transfers_in = round2(dst.transfers_in + amt);
        dst.available_balance = round2(dst.available_balance + amt);
        projectedLedger.push({
          event_key: `pending-tr-in:${mov.event_id}`,
          subcategory_id: dst.subcategory_id,
          event_type: "TRANSFER_IN",
          event_date: mov.movement_date,
          signed_amount: amt,
          amount: amt,
          description:
            (mov.description || "").trim() ||
            `Traspaso desde ${mov.subcategory_name || src.subcategory_name}`,
          mobile_event_id: mov.event_id,
          is_pending: true,
        });
      }
    } else if (mov.action_type === "CONFIG" && src) {
      const nextTarget = mov.target_amount && mov.target_amount > 0 ? round2(mov.target_amount) : null;
      src.target_amount = nextTarget;
    }
  });

  projectedLedger.sort((a, b) => {
    const cmpDate = a.event_date.localeCompare(b.event_date);
    if (cmpDate !== 0) return cmpDate;
    const ordA = LEDGER_EVENT_TYPE_ORDER[a.event_type] ?? 99;
    const ordB = LEDGER_EVENT_TYPE_ORDER[b.event_type] ?? 99;
    if (ordA !== ordB) return ordA - ordB;
    return a.event_key.localeCompare(b.event_key);
  });

  // 3. Recalcular porcentajes y totales globales
  let totalSavings = 0;
  let totalWants = 0;
  let totalNeeds = 0;
  baseFunds.forEach((f) => {
    if (f.target_amount && f.target_amount > 0) {
      f.progress_percentage = Math.min(100, Math.round((f.available_balance / f.target_amount) * 1000) / 10);
    } else {
      f.progress_percentage = null;
    }
    if (f.category_block === "SAVINGS") {
      totalSavings = round2(totalSavings + f.available_balance);
    } else if (f.category_block === "WANTS") {
      totalWants = round2(totalWants + f.available_balance);
    } else if (f.category_block === "NEEDS") {
      totalNeeds = round2(totalNeeds + f.available_balance);
    }
  });

  return {
    total_available: round2(totalSavings + totalWants + totalNeeds),
    total_savings_funds: totalSavings,
    total_wants_reserves: totalWants,
    total_needs_reserves: totalNeeds,
    total_withdrawn: round2((cachedOverview?.total_withdrawn || 0) + extraWithdrawn),
    funds: baseFunds,
    movements: cachedOverview?.movements || [],
    ledger_events: projectedLedger,
    app_start_date: cachedOverview?.app_start_date ?? null,
    emergency_fund_status: cachedOverview?.emergency_fund_status || null,
  };
};
