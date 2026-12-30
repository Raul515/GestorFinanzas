import { useState, useMemo, ChangeEvent, KeyboardEvent } from "react";
import { Search, X, Tag, Hash, Sparkles, AlertTriangle } from "lucide-react";
import {
  HistoricalTransactionItem,
  MobileTransaction,
  QueuedTransactionEdit,
  SubcategoryItem,
  UnifiedTransactionItem,
} from "../types";
import { classifyBudgetBlock } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { isLinkedMobileReimbursement } from "../services/offlineEngine";
import { usePrivacyMode } from "../context/PrivacyContext";
import { ReceiptViewerModal } from "./ReceiptViewerModal";
import { SwipeableTransactionCard } from "./SwipeableTransactionCard";

interface SearchViewProps {
  isServerOnline: boolean;
  frequentConcepts: string[];
  frequentTags?: string[];
  subcategories: SubcategoryItem[];
  localTransactions: MobileTransaction[];
  historyCache: HistoricalTransactionItem[];
  pendingEdits?: QueuedTransactionEdit[];
  onSearchServer?: (query: string) => Promise<HistoricalTransactionItem[]>;
  onEditTransaction: (item: UnifiedTransactionItem) => void;
  onDeleteTransaction: (item: UnifiedTransactionItem) => void;
  onCreatePreset?: (item: UnifiedTransactionItem) => void;
  onToggleReimbursable?: (item: UnifiedTransactionItem, nextValue: boolean) => Promise<void> | void;
}

export const SearchView = ({
  isServerOnline,
  frequentConcepts,
  frequentTags = [],
  subcategories,
  localTransactions,
  historyCache,
  pendingEdits = [],
  onSearchServer,
  onEditTransaction,
  onDeleteTransaction,
  onCreatePreset,
  onToggleReimbursable,
}: SearchViewProps) => {
  usePrivacyMode();
  const [query, setQuery] = useState("");
  const [serverResults, setServerResults] = useState<HistoricalTransactionItem[] | null>(null);
  const [isSearchingServer, setIsSearchingServer] = useState(false);
  const [viewingReceipt, setViewingReceipt] = useState<string | null>(null);
  const [openSwipeKey, setOpenSwipeKey] = useState<string | null>(null);
  const [itemToDelete, setItemToDelete] = useState<UnifiedTransactionItem | null>(null);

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

  // Recopilar etiquetas disponibles (catálogo + caché local + transacciones pendientes)
  const availableTags = useMemo(() => {
    const counts = new Map<string, number>();
    frequentTags.forEach((t, idx) => {
      const k = t.trim().toLowerCase();
      if (k) counts.set(k, Math.max(counts.get(k) || 0, 100 - idx));
    });
    localTransactions.forEach((tx) => {
      (tx.tags || []).forEach((t) => {
        const k = t.trim().toLowerCase();
        if (k) counts.set(k, (counts.get(k) || 0) + 1);
      });
    });
    historyCache.forEach((h) => {
      (h.tags || []).forEach((t) => {
        const k = t.trim().toLowerCase();
        if (k) counts.set(k, (counts.get(k) || 0) + 1);
      });
    });
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([tag]) => tag)
      .slice(0, 16);
  }, [frequentTags, localTransactions, historyCache]);

  const mapServerToUnified = (h: HistoricalTransactionItem): UnifiedTransactionItem => {
    const pendingEdit =
      (h.mobile_event_id ? pendingEditMap.get(h.mobile_event_id) : undefined) ||
      pendingEditMap.get(String(h.id));
    const isReimb = h.reimburses_transaction_id != null || Boolean(h.reimburses_mobile_event_id);
    const effAmount = pendingEdit?.amount ?? h.amount;
    const reimbAmt = isReimb || h.type === "INCOME" ? 0 : Number(h.reimbursed_amount || 0);

    return {
      key: h.mobile_event_id ? `search-srv:${h.mobile_event_id}` : `search-id:${h.id}`,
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
      reimbursed_amount: reimbAmt,
      net_amount: isReimb ? effAmount : Math.round(Math.max(0, effAmount - reimbAmt) * 100) / 100,
      tags: pendingEdit?.tags ?? h.tags ?? [],
      applied_strategy_id: h.applied_strategy_id ?? null,
      origin: h.mobile_event_id ? "MOBILE" : "PC",
      rawServer: h,
    };
  };

  // 1. Filtrado instantáneo en memoria sobre transacciones locales y caché histórica (0 ms latencia)
  const localResults = useMemo<UnifiedTransactionItem[]>(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const tagNoHash = q.replace(/^#+/, "");

    const seenEventIds = new Set(localTransactions.map((t) => t.event_id).filter(Boolean));
    const dedupedHistory = historyCache.filter(
      (item) => !item.mobile_event_id || !seenEventIds.has(item.mobile_event_id)
    );

    const serverMetaByEvt = new Map<string, HistoricalTransactionItem>();
    historyCache.forEach((h) => {
      if (h.mobile_event_id) serverMetaByEvt.set(h.mobile_event_id, h);
    });

    const localReimbByEvt = new Map<string, number>();
    for (const lt of localTransactions) {
      if (lt.status === "SYNC_ERROR" || !isLinkedMobileReimbursement(lt)) continue;
      if (lt.reimburses_mobile_event_id) {
        const k = lt.reimburses_mobile_event_id.trim();
        localReimbByEvt.set(k, (localReimbByEvt.get(k) || 0) + (Number(lt.amount) || 0));
      }
    }

    const combined: UnifiedTransactionItem[] = [
      ...localTransactions
        .filter((t) => t.status !== "SYNC_ERROR")
        .map((t) => {
          const srv = serverMetaByEvt.get(t.event_id);
          const pendingEdit = pendingEditMap.get(t.event_id) || (srv?.id ? pendingEditMap.get(String(srv.id)) : undefined);
          const isReimb = isLinkedMobileReimbursement(t);
          const effAmount = pendingEdit?.amount ?? t.amount;
          const reimb =
            !isReimb && t.type !== "INCOME"
              ? Math.min(effAmount, (Number(srv?.reimbursed_amount) || 0) + (localReimbByEvt.get(t.event_id) || 0))
              : 0;
          const subObj = subcatById.get(pendingEdit?.subcategory_id ?? t.subcategory_id);

          return {
            key: `search-mob:${t.event_id}`,
            identifier: t.event_id,
            serverId: srv?.id ?? null,
            mobileEventId: t.event_id,
            date: pendingEdit?.date ?? t.date,
            amount: effAmount,
            description: pendingEdit?.description ?? t.description,
            type: pendingEdit?.type ?? (isReimb || t.type === "INCOME" ? "INCOME" : "EXPENSE"),
            subcategory_id: pendingEdit?.subcategory_id ?? t.subcategory_id,
            subcategory_name: pendingEdit?.subcategory_name ?? t.subcategory_name,
            category_name: subObj?.category_name || srv?.category_name || "Cuenta Personal",
            status: t.status,
            hasPendingEdit: Boolean(pendingEdit),
            receipt_base64: pendingEdit?.remove_receipt ? null : pendingEdit?.receipt_base64 ?? t.receipt_base64,
            receipt_filename: pendingEdit?.remove_receipt ? null : t.receipt_filename ?? srv?.receipt_filename,
            receipt_url: pendingEdit?.remove_receipt ? null : srv?.receipt_url,
            is_reimbursable: pendingEdit?.is_reimbursable ?? Boolean(t.is_reimbursable),
            reimburses_transaction_id: t.reimburses_transaction_id ?? null,
            reimburses_mobile_event_id: t.reimburses_mobile_event_id ?? null,
            reimbursed_amount: reimb,
            net_amount: isReimb ? effAmount : Math.round(Math.max(0, effAmount - reimb) * 100) / 100,
            tags: pendingEdit?.tags ?? t.tags ?? srv?.tags ?? [],
            applied_strategy_id: srv?.applied_strategy_id ?? null,
            origin: "MOBILE" as const,
            rawLocal: t,
            rawServer: srv,
          };
        }),
      ...dedupedHistory.map(mapServerToUnified),
    ];

    const filtered = combined.filter((item) => {
      const matchDesc = item.description?.toLowerCase().includes(q);
      const matchSub = item.subcategory_name?.toLowerCase().includes(q);
      const matchTag = (item.tags || []).some((tg) => {
        const tl = tg.toLowerCase();
        return tl.includes(q) || (tagNoHash.length > 0 && tl.includes(tagNoHash));
      });
      return matchDesc || matchSub || matchTag;
    });

    return filtered.sort((a, b) => b.date.localeCompare(a.date));
  }, [query, localTransactions, historyCache, pendingEditMap, subcatById]);

  const displayResults: UnifiedTransactionItem[] = useMemo(() => {
    if (serverResults !== null) {
      return serverResults.map(mapServerToUnified);
    }
    return localResults;
  }, [serverResults, localResults, pendingEditMap]);

  // Tarjeta Resumen de Evento cuando se filtra por #etiqueta (RF-3)
  const eventSummary = useMemo(() => {
    const trimmed = query.trim();
    if (!trimmed.startsWith("#") || displayResults.length === 0) return null;

    let netSpent = 0;
    let totalIncome = 0;
    let needs = 0;
    let wants = 0;
    let savings = 0;
    const dates: string[] = [];

    for (const item of displayResults) {
      if (item.date) dates.push(item.date);
      const isReimb =
        item.reimburses_transaction_id != null || Boolean(item.reimburses_mobile_event_id);
      if (isReimb) continue;

      if (item.type === "INCOME") {
        totalIncome += item.amount;
        continue;
      }
      const net = typeof item.net_amount === "number" ? item.net_amount : item.amount;
      netSpent += net;
      const subObj = subcatById.get(item.subcategory_id);
      const blk = classifyBudgetBlock(
        subObj || { category_id: 0, category_name: item.category_name }
      );
      if (blk === "NEEDS") needs += net;
      else if (blk === "SAVINGS") savings += net;
      else wants += net;
    }

    dates.sort();
    return {
      tag: trimmed.toLowerCase(),
      count: displayResults.length,
      netSpent: Math.round(netSpent * 100) / 100,
      totalIncome: Math.round(totalIncome * 100) / 100,
      needs: Math.round(needs * 100) / 100,
      wants: Math.round(wants * 100) / 100,
      savings: Math.round(savings * 100) / 100,
      minDate: dates[0] || "",
      maxDate: dates[dates.length - 1] || "",
    };
  }, [query, displayResults, subcatById]);

  const handleSearchOnline = async () => {
    if (!query.trim() || !onSearchServer || !isServerOnline) return;
    setIsSearchingServer(true);
    try {
      const results = await onSearchServer(query.trim());
      setServerResults(results);
    } catch {
      // fallback a resultados locales
    } finally {
      setIsSearchingServer(false);
    }
  };

  const handleClear = () => {
    setQuery("");
    setServerResults(null);
    setOpenSwipeKey(null);
  };

  const isDeleteBlocked = Number(itemToDelete?.reimbursed_amount || 0) > 0;

  return (
    <div className="flex-1 flex flex-col max-w-sm mx-auto w-full px-3 py-2.5 overflow-y-auto no-scrollbar gap-3">
      {/* Barra de Búsqueda Estilo Spotlight Táctil */}
      <div className="relative flex items-center">
        <div className="absolute left-3.5 text-slate-400 pointer-events-none">
          <Search className="w-4 h-4" />
        </div>
        <input
          type="text"
          value={query}
          onChange={(e: ChangeEvent<HTMLInputElement>) => {
            setQuery(e.target.value);
            if (serverResults !== null) setServerResults(null);
          }}
          onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => {
            if (e.key === "Enter") handleSearchOnline();
          }}
          placeholder="Buscar concepto o #etiqueta (ej. #viaje-roma)..."
          autoFocus
          className="w-full bg-[#0F172A] border border-white/[0.08] focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/30 rounded-2xl pl-10 pr-10 py-3 text-xs text-slate-100 placeholder-slate-500 font-medium shadow-sm transition-all outline-none"
        />
        {query && (
          <button
            type="button"
            onClick={handleClear}
            className="absolute right-3 p-1.5 rounded-full text-slate-400 hover:text-slate-100 active:bg-white/[0.06] transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {/* Sugerencias Rápidas cuando no hay texto */}
      {!query && (
        <div className="flex flex-col gap-3 pt-0.5">
          {/* Bloque Tus Etiquetas (#) */}
          {availableTags.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center gap-1.5 px-1 text-[11px] font-bold text-indigo-300 uppercase tracking-wider">
                <Hash className="w-3.5 h-3.5 text-indigo-400" />
                <span>Tus Etiquetas (#)</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {availableTags.map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    onClick={() => setQuery(tag)}
                    className="px-3 py-1.5 rounded-xl bg-indigo-500/10 border border-indigo-500/30 hover:border-indigo-400/60 text-indigo-200 text-xs font-bold active:scale-95 transition-all shadow-sm"
                  >
                    {tag}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Bloque Consultas Frecuentes */}
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center gap-1.5 px-1 text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              <Tag className="w-3.5 h-3.5 text-emerald-400" />
              <span>Consultas Frecuentes</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[...new Set([...frequentConcepts, "Gasolina", "Supermercado", "Restaurante", "Farmacia"])]
                .filter((c) => !c.toLowerCase().startsWith("[pauta"))
                .slice(0, 8)
                .map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    onClick={() => setQuery(tag)}
                    className="px-3 py-1.5 rounded-xl bg-[#0F172A] border border-white/[0.08] hover:border-emerald-500/30 text-slate-300 text-xs font-medium active:scale-95 transition-all shadow-sm"
                  >
                    {tag}
                  </button>
                ))}
            </div>
          </div>

          <div className="mt-1 p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex flex-col gap-2 shadow-sm">
            <div className="flex items-center gap-2 text-slate-200">
              <div className="p-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                <Sparkles className="w-4 h-4" />
              </div>
              <div className="text-xs font-black">Eventos y Memoria Instantánea</div>
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed pl-0.5">
              Pulsa una <span className="text-indigo-300 font-semibold">#etiqueta</span> para ver el coste neto total de un viaje o evento cruzando subcategorías, o escribe cualquier comercio para consultar tu histórico al instante.
            </p>
          </div>
        </div>
      )}

      {/* Resultados de Búsqueda */}
      {query && (
        <div className="flex flex-col gap-2.5 pb-2">
          {/* Tarjeta Resumen del Evento (cuando se busca por #etiqueta) */}
          {eventSummary && (
            <div className="p-3.5 rounded-2xl bg-gradient-to-br from-indigo-950/60 to-[#0F172A] border border-indigo-500/35 shadow-sm flex flex-col gap-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[10px] font-extrabold">
                    🏷️ Evento {eventSummary.tag}
                  </span>
                  <div className="text-[10.5px] text-slate-400 mt-1">
                    {eventSummary.count} movimiento{eventSummary.count === 1 ? "" : "s"}
                    {eventSummary.minDate && (
                      <>
                        {" · "}
                        {eventSummary.minDate === eventSummary.maxDate
                          ? formatDateDisplay(eventSummary.minDate)
                          : `${formatDateDisplay(eventSummary.minDate)} – ${formatDateDisplay(eventSummary.maxDate)}`}
                      </>
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-[9.5px] uppercase tracking-wider font-bold text-indigo-300/80">
                    Gasto Neto Total
                  </div>
                  <div className="text-lg font-black font-mono text-slate-100 leading-tight">
                    -{formatEuro(eventSummary.netSpent)}
                  </div>
                  {eventSummary.totalIncome > 0 && (
                    <div className="text-[10px] font-bold font-mono text-emerald-400">
                      Ingresos: +{formatEuro(eventSummary.totalIncome)}
                    </div>
                  )}
                </div>
              </div>

              {(eventSummary.needs > 0 || eventSummary.wants > 0 || eventSummary.savings > 0) && (
                <div className="pt-2 border-t border-white/[0.08] grid grid-cols-3 gap-1.5 text-center">
                  <div className="rounded-xl bg-[#070B12]/70 border border-emerald-500/20 px-1.5 py-1">
                    <div className="text-[9px] text-emerald-400 font-bold uppercase">Necesidades</div>
                    <div className="text-[11px] font-mono font-black text-slate-200">
                      {formatEuro(eventSummary.needs)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#070B12]/70 border border-amber-500/20 px-1.5 py-1">
                    <div className="text-[9px] text-amber-400 font-bold uppercase">Deseos</div>
                    <div className="text-[11px] font-mono font-black text-slate-200">
                      {formatEuro(eventSummary.wants)}
                    </div>
                  </div>
                  <div className="rounded-xl bg-[#070B12]/70 border border-indigo-500/20 px-1.5 py-1">
                    <div className="text-[9px] text-indigo-400 font-bold uppercase">Ahorro</div>
                    <div className="text-[11px] font-mono font-black text-slate-200">
                      {formatEuro(eventSummary.savings)}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="flex items-center justify-between px-1 text-xs text-slate-400">
            <span className="font-medium text-[11.5px]">
              {displayResults.length} resultado{displayResults.length === 1 ? "" : "s"} para{" "}
              <span className="text-slate-200 font-semibold">"{query}"</span>
            </span>
            {isServerOnline && onSearchServer && serverResults === null && (
              <button
                type="button"
                disabled={isSearchingServer}
                onClick={handleSearchOnline}
                className="text-[11px] font-bold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-1 rounded-full hover:bg-emerald-500/20 active:scale-95 transition-all"
              >
                {isSearchingServer ? "Buscando..." : "Búsqueda profunda"}
              </button>
            )}
          </div>

          {displayResults.length === 0 ? (
            <div className="p-6 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-center flex flex-col items-center gap-1.5 shadow-sm">
              <span className="text-2xl">🔎</span>
              <span className="font-bold text-slate-300 text-xs">No se encontraron movimientos</span>
              <span className="text-[11px] text-slate-500 max-w-[220px]">
                No hay coincidencias en los últimos 12 meses para "{query}".
              </span>
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {displayResults.map((item, index) => (
                <SwipeableTransactionCard
                  key={`${item.key}-${index}`}
                  item={item}
                  isOpen={openSwipeKey === `${item.key}-${index}`}
                  onOpenChange={(open) => setOpenSwipeKey(open ? `${item.key}-${index}` : null)}
                  showDate
                  isLatestBadge={index === 0}
                  onEdit={onEditTransaction}
                  onDelete={(it) => setItemToDelete(it)}
                  onCreatePreset={onCreatePreset}
                  onToggleReimbursable={onToggleReimbursable}
                  onViewReceipt={(url) => setViewingReceipt(url)}
                />
              ))}
            </div>
          )}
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
                  Se eliminará del histórico y se actualizarán los totales.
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
                reembolsos Bizum vinculados. Elimina primero los reembolsos asociados.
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
                onClick={() => {
                  if (itemToDelete && !isDeleteBlocked) {
                    onDeleteTransaction(itemToDelete);
                    setItemToDelete(null);
                  }
                }}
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
