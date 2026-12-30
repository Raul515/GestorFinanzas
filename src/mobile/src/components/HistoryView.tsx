import { useMemo, useState } from "react";
import {
  RefreshCw,
  CheckCircle2,
  Clock,
  Download,
  AlertTriangle,
  Camera,
  Users,
  CalendarRange,
  Compass,
} from "lucide-react";
import {
  HistoricalTransactionItem,
  MobileCycleRuleItem,
  MobileTransaction,
  QueuedTransactionEdit,
  SubcategoryItem,
  UnifiedTransactionItem,
} from "../types";
import { classifyBudgetBlock, ExpenseBudgetBlock } from "../utils/categories";
import { formatDateDisplay, formatEuro, getLocalDateString } from "../utils/formatters";
import { getCurrentFinancialMonthString, getCycleDateRange } from "../utils/financialCycle";
import { usePrivacyMode } from "../context/PrivacyContext";
import { isLinkedMobileReimbursement } from "../services/offlineEngine";
import { ReceiptViewerModal } from "./ReceiptViewerModal";
import { SwipeableTransactionCard } from "./SwipeableTransactionCard";

interface HistoryViewProps {
  transactions: MobileTransaction[];
  historyCache?: HistoricalTransactionItem[];
  subcategories: SubcategoryItem[];
  cycleRules?: MobileCycleRuleItem[];
  pendingEdits?: QueuedTransactionEdit[];
  isSyncing: boolean;
  onTriggerSync: () => void;
  onEditTransaction: (item: UnifiedTransactionItem) => void;
  onDeleteTransaction: (item: UnifiedTransactionItem) => void;
  onCreatePreset?: (item: UnifiedTransactionItem) => void;
  onToggleReimbursable?: (item: UnifiedTransactionItem, nextValue: boolean) => Promise<void> | void;
  onExportJson: () => void;
}

const getDayLabel = (isoDate: string, todayIso: string, yesterdayIso: string): string => {
  if (isoDate === todayIso) return "Hoy";
  if (isoDate === yesterdayIso) return "Ayer";
  return formatDateDisplay(isoDate);
};

export const HistoryView = ({
  transactions,
  historyCache = [],
  subcategories,
  cycleRules,
  pendingEdits = [],
  isSyncing,
  onTriggerSync,
  onEditTransaction,
  onDeleteTransaction,
  onCreatePreset,
  onToggleReimbursable,
  onExportJson,
}: HistoryViewProps) => {
  usePrivacyMode();
  const [itemToDelete, setItemToDelete] = useState<UnifiedTransactionItem | null>(null);
  const [viewingReceipt, setViewingReceipt] = useState<string | null>(null);
  const [openSwipeKey, setOpenSwipeKey] = useState<string | null>(null);

  // Filtros rápidos (RF-2)
  const [scopeFilter, setScopeFilter] = useState<"CYCLE" | "ALL_12M">("CYCLE");
  const [onlyWithReceipt, setOnlyWithReceipt] = useState(false);
  const [onlyIncome, setOnlyIncome] = useState(false);
  const [onlyShared, setOnlyShared] = useState(false);
  const [onlyGuidelines, setOnlyGuidelines] = useState(false);
  const [blockFilter, setBlockFilter] = useState<ExpenseBudgetBlock | null>(null);

  const todayIso = useMemo(() => getLocalDateString(), []);
  const yesterdayIso = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() - 1);
    return getLocalDateString(d);
  }, []);

  const activeCycleRange = useMemo(() => {
    const curMonth = getCurrentFinancialMonthString(cycleRules);
    return getCycleDateRange(curMonth, cycleRules);
  }, [cycleRules]);

  const subcatById = useMemo(
    () => new Map(subcategories.map((s) => [s.id, s])),
    [subcategories]
  );

  const pendingEditMap = useMemo(() => {
    const map = new Map<string, QueuedTransactionEdit>();
    pendingEdits.forEach((e) => {
      map.set(e.identifier, e);
      if (e.mobile_event_id) map.set(e.mobile_event_id, e);
      if (e.server_id) map.set(String(e.server_id), e);
    });
    return map;
  }, [pendingEdits]);

  const serverMetaByEvt = useMemo(() => {
    const map = new Map<string, HistoricalTransactionItem>();
    for (const h of historyCache) {
      if (h.mobile_event_id) map.set(h.mobile_event_id, h);
    }
    return map;
  }, [historyCache]);

  const localPendingReimbByEvt = useMemo(() => {
    const map = new Map<string, number>();
    for (const t of transactions) {
      if (t.status !== "PENDING_SYNC" || !isLinkedMobileReimbursement(t)) continue;
      if (t.reimburses_mobile_event_id) {
        const k = t.reimburses_mobile_event_id.trim();
        map.set(k, Math.round(((map.get(k) || 0) + (Number(t.amount) || 0)) * 100) / 100);
      }
    }
    return map;
  }, [transactions]);

  const localPendingReimbById = useMemo(() => {
    const map = new Map<number, number>();
    for (const t of transactions) {
      if (t.status !== "PENDING_SYNC" || !isLinkedMobileReimbursement(t)) continue;
      if (t.reimburses_transaction_id && t.reimburses_transaction_id > 0) {
        const idK = Number(t.reimburses_transaction_id);
        map.set(idK, Math.round(((map.get(idK) || 0) + (Number(t.amount) || 0)) * 100) / 100);
      }
    }
    return map;
  }, [transactions]);

  // Convertir transacciones locales en formato unificado
  const buildLocalUnified = (tx: MobileTransaction): UnifiedTransactionItem => {
    const srv = tx.event_id ? serverMetaByEvt.get(tx.event_id) : undefined;
    const isReimb = isLinkedMobileReimbursement(tx);
    const srvReimb = Number(srv?.reimbursed_amount || 0);
    const localReimb =
      (tx.event_id ? localPendingReimbByEvt.get(tx.event_id) || 0 : 0) +
      (srv?.id ? localPendingReimbById.get(srv.id) || 0 : 0);
    const effReimb =
      isReimb || tx.type === "INCOME"
        ? 0
        : Math.round(Math.min(tx.amount, srvReimb + localReimb) * 100) / 100;
    const subObj = subcatById.get(tx.subcategory_id);
    const pendingEdit = pendingEditMap.get(tx.event_id) || (srv?.id ? pendingEditMap.get(String(srv.id)) : undefined);
    const effAmount = pendingEdit?.amount ?? tx.amount;

    return {
      key: `mob:${tx.event_id}`,
      identifier: tx.event_id,
      serverId: srv?.id ?? null,
      mobileEventId: tx.event_id,
      date: pendingEdit?.date ?? tx.date,
      amount: effAmount,
      description: pendingEdit?.description ?? tx.description,
      type: pendingEdit?.type ?? (isReimb || tx.type === "INCOME" ? "INCOME" : "EXPENSE"),
      subcategory_id: pendingEdit?.subcategory_id ?? tx.subcategory_id,
      subcategory_name: pendingEdit?.subcategory_name ?? tx.subcategory_name,
      category_name: subObj?.category_name || srv?.category_name || "Cuenta Personal",
      status: tx.status,
      hasPendingEdit: Boolean(pendingEdit),
      receipt_base64: pendingEdit?.remove_receipt ? null : pendingEdit?.receipt_base64 ?? tx.receipt_base64,
      receipt_filename: pendingEdit?.remove_receipt ? null : tx.receipt_filename ?? srv?.receipt_filename,
      receipt_url: pendingEdit?.remove_receipt ? null : srv?.receipt_url,
      is_reimbursable: pendingEdit?.is_reimbursable ?? Boolean(tx.is_reimbursable),
      reimburses_transaction_id: tx.reimburses_transaction_id ?? null,
      reimburses_mobile_event_id: tx.reimburses_mobile_event_id ?? null,
      reimbursed_amount: effReimb,
      net_amount: isReimb ? effAmount : Math.round(Math.max(0, effAmount - effReimb) * 100) / 100,
      tags: pendingEdit?.tags ?? tx.tags ?? srv?.tags ?? [],
      applied_strategy_id: srv?.applied_strategy_id ?? null,
      origin: "MOBILE",
      rawLocal: tx,
      rawServer: srv,
    };
  };

  const pendingItems = useMemo(
    () =>
      transactions
        .filter((t) => t.status === "PENDING_SYNC")
        .map(buildLocalUnified)
        .sort((a, b) => b.date.localeCompare(a.date)),
    [transactions, serverMetaByEvt, localPendingReimbByEvt, localPendingReimbById, pendingEditMap, subcatById]
  );

  const errorItems = useMemo(
    () => transactions.filter((t) => t.status === "SYNC_ERROR").map(buildLocalUnified),
    [transactions, serverMetaByEvt, pendingEditMap, subcatById]
  );

  // Feed Unificado PC + Móvil (Opción 1A: combina historyCache + transacciones sincronizadas/locales deduplicadas)
  const unifiedFeed = useMemo(() => {
    const byEventId = new Set<string>();
    const list: UnifiedTransactionItem[] = [];

    // 1. Incluir todos los registros del servidor (PC + Móvil ya sincronizados)
    for (const h of historyCache) {
      if (h.mobile_event_id) byEventId.add(h.mobile_event_id);
      const pendingEdit =
        (h.mobile_event_id ? pendingEditMap.get(h.mobile_event_id) : undefined) ||
        pendingEditMap.get(String(h.id));
      const isReimb = h.reimburses_transaction_id != null || Boolean(h.reimburses_mobile_event_id);
      const localExtraReimb =
        (h.mobile_event_id ? localPendingReimbByEvt.get(h.mobile_event_id) || 0 : 0) +
        (h.id > 0 ? localPendingReimbById.get(h.id) || 0 : 0);
      const effAmount = pendingEdit?.amount ?? h.amount;
      const effReimb =
        isReimb || h.type === "INCOME"
          ? 0
          : Math.round(Math.min(effAmount, (Number(h.reimbursed_amount) || 0) + localExtraReimb) * 100) / 100;

      list.push({
        key: h.mobile_event_id ? `srv:${h.mobile_event_id}` : `srv-id:${h.id}`,
        identifier: h.mobile_event_id || String(h.id),
        serverId: h.id,
        mobileEventId: h.mobile_event_id || null,
        date: pendingEdit?.date ?? h.date,
        amount: effAmount,
        description: pendingEdit?.description ?? h.description,
        type: pendingEdit?.type ?? (h.type === "INCOME" || isReimb ? "INCOME" : "EXPENSE"),
        subcategory_id: pendingEdit?.subcategory_id ?? h.subcategory_id,
        subcategory_name: pendingEdit?.subcategory_name ?? h.subcategory_name,
        category_name: h.category_name,
        status: "SYNCED",
        hasPendingEdit: Boolean(pendingEdit),
        receipt_base64: pendingEdit?.remove_receipt ? null : pendingEdit?.receipt_base64 ?? null,
        receipt_filename: pendingEdit?.remove_receipt ? null : h.receipt_filename,
        receipt_url: pendingEdit?.remove_receipt ? null : h.receipt_url,
        is_reimbursable: pendingEdit?.is_reimbursable ?? Boolean(h.is_reimbursable),
        reimburses_transaction_id: h.reimburses_transaction_id ?? null,
        reimburses_mobile_event_id: h.reimburses_mobile_event_id ?? null,
        reimbursed_amount: effReimb,
        net_amount: isReimb ? effAmount : Math.round(Math.max(0, effAmount - effReimb) * 100) / 100,
        tags: pendingEdit?.tags ?? h.tags ?? [],
        applied_strategy_id: h.applied_strategy_id ?? null,
        origin: h.mobile_event_id ? "MOBILE" : "PC",
        rawServer: h,
      });
    }

    // 2. Añadir transacciones locales SYNCED que aún no hayan entrado en historyCache
    for (const tx of transactions) {
      if (tx.status !== "SYNCED" || byEventId.has(tx.event_id)) continue;
      byEventId.add(tx.event_id);
      list.push(buildLocalUnified(tx));
    }

    return list.sort((a, b) => {
      const cmpDate = b.date.localeCompare(a.date);
      if (cmpDate !== 0) return cmpDate;
      return (b.serverId || 0) - (a.serverId || 0);
    });
  }, [historyCache, transactions, pendingEditMap, localPendingReimbByEvt, localPendingReimbById, subcatById]);

  // Aplicar filtros rápidos sobre el feed unificado
  const filteredFeed = useMemo(() => {
    return unifiedFeed.filter((item) => {
      if (scopeFilter === "CYCLE") {
        if (item.date < activeCycleRange.startDate || item.date > activeCycleRange.endDate) {
          return false;
        }
      }
      if (onlyWithReceipt && !(item.receipt_base64 || item.receipt_filename || item.receipt_url)) {
        return false;
      }
      if (onlyIncome && item.type !== "INCOME") {
        return false;
      }
      if (onlyShared && !item.is_reimbursable) {
        return false;
      }
      if (onlyGuidelines) {
        const isGuideline =
          item.applied_strategy_id != null || (item.description || "").trim().startsWith("[Pauta");
        if (!isGuideline) return false;
      }
      if (blockFilter) {
        if (item.type === "INCOME") return false;
        const subObj = subcatById.get(item.subcategory_id);
        const blk = classifyBudgetBlock(
          subObj || { category_id: 0, category_name: item.category_name }
        );
        if (blk !== blockFilter) return false;
      }
      return true;
    });
  }, [unifiedFeed, scopeFilter, activeCycleRange, onlyWithReceipt, onlyIncome, onlyShared, onlyGuidelines, blockFilter, subcatById]);

  // Agrupación por día con cálculo neto diario
  const groupedByDay = useMemo(() => {
    const groups: Array<{
      date: string;
      label: string;
      dayNetExpenses: number;
      dayIncome: number;
      items: UnifiedTransactionItem[];
    }> = [];
    const map = new Map<string, (typeof groups)[number]>();

    for (const item of filteredFeed) {
      let group = map.get(item.date);
      if (!group) {
        group = {
          date: item.date,
          label: getDayLabel(item.date, todayIso, yesterdayIso),
          dayNetExpenses: 0,
          dayIncome: 0,
          items: [],
        };
        map.set(item.date, group);
        groups.push(group);
      }
      group.items.push(item);

      const isReimb =
        item.reimburses_transaction_id != null || Boolean(item.reimburses_mobile_event_id);
      if (!isReimb) {
        if (item.type === "INCOME") {
          group.dayIncome = Math.round((group.dayIncome + item.amount) * 100) / 100;
        } else {
          const net = typeof item.net_amount === "number" ? item.net_amount : item.amount;
          group.dayNetExpenses = Math.round((group.dayNetExpenses + net) * 100) / 100;
        }
      }
    }
    return groups;
  }, [filteredFeed, todayIso, yesterdayIso]);

  // Totales de la vista filtrada (incluyendo pendientes locales si caen en el alcance)
  const visibleTotals = useMemo(() => {
    let expenses = 0;
    let income = 0;
    const allForSummary = [
      ...pendingItems.filter((p) =>
        scopeFilter === "CYCLE"
          ? p.date >= activeCycleRange.startDate && p.date <= activeCycleRange.endDate
          : true
      ),
      ...filteredFeed,
    ];
    for (const item of allForSummary) {
      const isReimb =
        item.reimburses_transaction_id != null || Boolean(item.reimburses_mobile_event_id);
      if (isReimb) continue;
      if (item.type === "INCOME") {
        income += item.amount;
      } else {
        expenses += typeof item.net_amount === "number" ? item.net_amount : item.amount;
      }
    }
    return {
      expenses: Math.round(expenses * 100) / 100,
      income: Math.round(income * 100) / 100,
    };
  }, [pendingItems, filteredFeed, scopeFilter, activeCycleRange]);

  const totalPendingOps = pendingItems.length + pendingEdits.length;
  const isDeleteBlocked = Number(itemToDelete?.reimbursed_amount || 0) > 0;

  const handleConfirmDelete = () => {
    if (itemToDelete && !isDeleteBlocked) {
      onDeleteTransaction(itemToDelete);
      setItemToDelete(null);
    }
  };

  return (
    <div className="flex-1 flex flex-col max-w-sm mx-auto w-full px-3 py-2.5 overflow-y-auto no-scrollbar gap-3 relative">
      {/* Tarjeta de Resumen y Sincronización */}
      <div className="p-3.5 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex flex-col gap-2.5 shadow-sm">
        <div className="flex items-center justify-between gap-2">
          <div>
            <div className="text-[10.5px] text-slate-400 font-semibold">
              {scopeFilter === "CYCLE" ? "Gasto Neto en Este Ciclo" : "Gasto Neto (12 meses)"}
            </div>
            <div className="text-xl font-black text-slate-100 font-mono tracking-tight mt-0.5">
              -{formatEuro(visibleTotals.expenses)}
            </div>
            {visibleTotals.income > 0 && (
              <div className="text-[10.5px] font-bold text-emerald-400 font-mono mt-0.5">
                Ingresos: +{formatEuro(visibleTotals.income)}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={isSyncing || totalPendingOps === 0}
            onClick={onTriggerSync}
            className={`flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl text-xs font-black transition-all shadow-sm shrink-0 ${
              totalPendingOps > 0
                ? "bg-emerald-500 hover:bg-emerald-400 text-slate-950 active:scale-95 shadow-[0_0_12px_rgba(16,185,129,0.3)]"
                : "bg-[#172033] text-slate-500 cursor-not-allowed border border-white/[0.04]"
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? "animate-spin" : ""}`} />
            <span>
              {isSyncing
                ? "Enviando..."
                : totalPendingOps > 0
                ? `Subir (${totalPendingOps})`
                : "Al día"}
            </span>
          </button>
        </div>

        <div className="pt-2 border-t border-white/[0.06] flex items-center justify-between text-xs text-slate-400">
          <span className="flex items-center gap-1.5">
            <span
              className={`w-2 h-2 rounded-full ${
                totalPendingOps > 0
                  ? "bg-amber-400 animate-pulse shadow-[0_0_6px_rgba(251,191,36,0.6)]"
                  : "bg-emerald-400"
              }`}
            />
            <span className="text-[11px] font-medium text-slate-300">
              {totalPendingOps > 0
                ? `${pendingItems.length} nuevos · ${pendingEdits.length} edic. pendientes`
                : "Todo sincronizado"}
            </span>
          </span>
          <button
            type="button"
            onClick={onExportJson}
            className="flex items-center gap-1 text-slate-400 hover:text-emerald-400 active:underline py-0.5 text-[11px] font-medium transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Exportar JSON</span>
          </button>
        </div>
      </div>

      {/* Bloque superior: Pendientes de sincronizar (solo si existen) */}
      {pendingItems.length > 0 && (
        <div>
          <div className="flex items-center justify-between px-1 mb-1.5">
            <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5" />
              <span>Pendientes de Subir ({pendingItems.length})</span>
            </h4>
          </div>
          <div className="flex flex-col gap-2">
            {pendingItems.map((item) => (
              <SwipeableTransactionCard
                key={item.key}
                item={item}
                isOpen={openSwipeKey === item.key}
                onOpenChange={(open) => setOpenSwipeKey(open ? item.key : null)}
                showDate
                onEdit={onEditTransaction}
                onDelete={(it) => setItemToDelete(it)}
                onCreatePreset={onCreatePreset}
                onToggleReimbursable={onToggleReimbursable}
                onViewReceipt={(url) => setViewingReceipt(url)}
              />
            ))}
          </div>
        </div>
      )}

      {/* Errores de validación (Cola Envenenada) */}
      {errorItems.length > 0 && (
        <div>
          <div className="flex items-center justify-between px-1 mb-1.5">
            <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-rose-400 flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>Rechazados por Validación ({errorItems.length})</span>
            </h4>
          </div>
          <div className="flex flex-col gap-2">
            {errorItems.map((item) => (
              <SwipeableTransactionCard
                key={item.key}
                item={item}
                isOpen={openSwipeKey === item.key}
                onOpenChange={(open) => setOpenSwipeKey(open ? item.key : null)}
                showDate
                onEdit={onEditTransaction}
                onDelete={(it) => setItemToDelete(it)}
                onViewReceipt={(url) => setViewingReceipt(url)}
              />
            ))}
          </div>
        </div>
      )}

      {/* Barra de Filtros Rápidos (Alcance + Tipo + Bloque) */}
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
          <button
            type="button"
            onClick={() => setScopeFilter(scopeFilter === "CYCLE" ? "ALL_12M" : "CYCLE")}
            className="px-2.5 py-1 rounded-full text-[10.5px] font-extrabold border bg-emerald-500/15 border-emerald-500/35 text-emerald-300 whitespace-nowrap shrink-0 flex items-center gap-1 active:scale-95 transition-all"
          >
            <CalendarRange className="w-3 h-3" />
            <span>{scopeFilter === "CYCLE" ? "Este ciclo" : "Últimos 12 meses"}</span>
          </button>

          <button
            type="button"
            onClick={() => setOnlyWithReceipt((v) => !v)}
            className={`px-2.5 py-1 rounded-full text-[10.5px] font-bold border whitespace-nowrap shrink-0 flex items-center gap-1 active:scale-95 transition-all ${
              onlyWithReceipt
                ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-200"
                : "bg-[#0F172A] border-white/[0.08] text-slate-400"
            }`}
          >
            <Camera className="w-3 h-3" />
            <span>Ticket</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setOnlyIncome((v) => !v);
              if (!onlyIncome) setBlockFilter(null);
            }}
            className={`px-2.5 py-1 rounded-full text-[10.5px] font-bold border whitespace-nowrap shrink-0 active:scale-95 transition-all ${
              onlyIncome
                ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-200"
                : "bg-[#0F172A] border-white/[0.08] text-slate-400"
            }`}
          >
            Ingresos
          </button>

          <button
            type="button"
            onClick={() => setOnlyShared((v) => !v)}
            className={`px-2.5 py-1 rounded-full text-[10.5px] font-bold border whitespace-nowrap shrink-0 flex items-center gap-1 active:scale-95 transition-all ${
              onlyShared
                ? "bg-sky-500/20 border-sky-400/50 text-sky-200"
                : "bg-[#0F172A] border-white/[0.08] text-slate-400"
            }`}
          >
            <Users className="w-3 h-3" />
            <span>Compartidos</span>
          </button>

          <button
            type="button"
            onClick={() => setOnlyGuidelines((v) => !v)}
            className={`px-2.5 py-1 rounded-full text-[10.5px] font-bold border whitespace-nowrap shrink-0 flex items-center gap-1 active:scale-95 transition-all ${
              onlyGuidelines
                ? "bg-indigo-500/20 border-indigo-400/50 text-indigo-200"
                : "bg-[#0F172A] border-white/[0.08] text-slate-400"
            }`}
          >
            <Compass className="w-3 h-3" />
            <span>Pautas</span>
          </button>

          {(
            [
              { key: "NEEDS", label: "Necesidad", activeCls: "bg-emerald-500/20 border-emerald-400/50 text-emerald-200" },
              { key: "WANTS", label: "Deseo", activeCls: "bg-amber-500/20 border-amber-400/50 text-amber-200" },
              { key: "SAVINGS", label: "Ahorro", activeCls: "bg-indigo-500/20 border-indigo-400/50 text-indigo-200" },
            ] as const
          ).map((b) => (
            <button
              key={b.key}
              type="button"
              onClick={() => {
                setOnlyIncome(false);
                setBlockFilter((prev) => (prev === b.key ? null : b.key));
              }}
              className={`px-2.5 py-1 rounded-full text-[10.5px] font-bold border whitespace-nowrap shrink-0 active:scale-95 transition-all ${
                blockFilter === b.key
                  ? b.activeCls
                  : "bg-[#0F172A] border-white/[0.08] text-slate-400"
              }`}
            >
              {b.label}
            </button>
          ))}
        </div>

        <div className="flex items-center justify-between px-1">
          <h4 className="text-[10.5px] font-extrabold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>Historial Unificado ({filteredFeed.length})</span>
          </h4>
          <span className="text-[9.5px] text-slate-500">Desliza ← o pulsa ⋯</span>
        </div>
      </div>

      {/* Feed Agrupado por Día */}
      {groupedByDay.length === 0 ? (
        <div className="p-5 rounded-2xl bg-[#0F172A] border border-white/[0.06] text-center text-xs text-slate-500">
          No hay movimientos confirmados para los filtros actuales.
        </div>
      ) : (
        <div className="flex flex-col gap-3 pb-2">
          {groupedByDay.map((group) => (
            <div key={group.date} className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between px-1.5 pt-0.5">
                <span className="text-[11px] font-extrabold text-slate-300 tracking-tight">
                  {group.label}
                </span>
                <div className="flex items-center gap-2 font-mono text-[11px] font-bold">
                  {group.dayIncome > 0 && (
                    <span className="text-emerald-400">+{formatEuro(group.dayIncome)}</span>
                  )}
                  {group.dayNetExpenses > 0 && (
                    <span className="text-slate-300">-{formatEuro(group.dayNetExpenses)}</span>
                  )}
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                {group.items.map((item) => (
                  <SwipeableTransactionCard
                    key={item.key}
                    item={item}
                    isOpen={openSwipeKey === item.key}
                    onOpenChange={(open) => setOpenSwipeKey(open ? item.key : null)}
                    showDate={false}
                    onEdit={onEditTransaction}
                    onDelete={(it) => setItemToDelete(it)}
                    onCreatePreset={onCreatePreset}
                    onToggleReimbursable={onToggleReimbursable}
                    onViewReceipt={(url) => setViewingReceipt(url)}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Modal Táctil de Confirmación de Borrado */}
      {itemToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div className="w-full max-w-xs rounded-2xl bg-[#0F172A] border border-rose-500/40 p-5 shadow-2xl flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/25 text-rose-400 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-sm font-extrabold text-slate-100">¿Eliminar movimiento?</h3>
                <p className="text-[11px] text-slate-400 leading-tight mt-0.5">
                  {itemToDelete.status === "PENDING_SYNC"
                    ? "Se borrará de la memoria local del teléfono."
                    : "Se revertirá en la base de datos del ordenador."}
                </p>
              </div>
            </div>

            <div className="p-3 rounded-xl bg-[#070B12] border border-white/[0.06] flex justify-between items-center text-xs">
              <div className="min-w-0 pr-2">
                <div className="font-bold text-slate-200 truncate">{itemToDelete.description}</div>
                <div className="text-[10.5px] text-slate-500">
                  {itemToDelete.subcategory_name} · {formatDateDisplay(itemToDelete.date)}
                </div>
              </div>
              <div className="font-mono font-black text-rose-400 shrink-0">
                {itemToDelete.type === "INCOME" ? "+" : "-"}
                {formatEuro(itemToDelete.amount)}
              </div>
            </div>

            {isDeleteBlocked && (
              <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-[11px] leading-snug">
                🔒 <strong>Borrado bloqueado:</strong> este gasto tiene{" "}
                <strong>{formatEuro(Number(itemToDelete.reimbursed_amount || 0))}</strong> en
                reembolsos Bizum vinculados. Elimina primero los reembolsos asociados para no
                distorsionar tus Ingresos Netos.
              </div>
            )}

            {!isDeleteBlocked &&
              (itemToDelete.applied_strategy_id != null ||
                (itemToDelete.description || "").trim().startsWith("[Pauta")) && (
                <div className="p-2.5 rounded-xl bg-indigo-500/15 border border-indigo-500/35 text-indigo-200 text-[11px] leading-snug">
                  🧭 <strong>Movimiento de Pauta / Barrido:</strong> al borrarlo se revertirá de forma
                  atómica toda la estrategia o barrido vinculado y se restaurará el saldo del Fondo de
                  Emergencia.
                </div>
              )}

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setItemToDelete(null)}
                className="flex-1 py-2.5 rounded-xl bg-[#172033] hover:bg-slate-800 border border-white/[0.06] text-slate-300 font-bold text-xs active:scale-95 transition-all"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={isDeleteBlocked}
                onClick={handleConfirmDelete}
                className={`flex-1 py-2.5 rounded-xl font-black text-xs transition-all ${
                  isDeleteBlocked
                    ? "bg-slate-800 text-slate-500 cursor-not-allowed border border-white/[0.06]"
                    : "bg-rose-500 hover:bg-rose-600 text-white active:scale-95 shadow-lg shadow-rose-500/25"
                }`}
              >
                {isDeleteBlocked ? "Bloqueado" : "Sí, Eliminar"}
              </button>
            </div>
          </div>
        </div>
      )}

      <ReceiptViewerModal
        imageUrl={viewingReceipt}
        onClose={() => setViewingReceipt(null)}
      />
    </div>
  );
};
