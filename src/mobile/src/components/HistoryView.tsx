import { useMemo, useState } from "react";
import { RefreshCw, Trash2, CheckCircle2, Clock, Download, ArrowUpRight, AlertTriangle, Camera } from "lucide-react";
import { MobileTransaction } from "../types";
import { getSubcategoryEmoji } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import { getReceiptImageUrl } from "../services/api";
import { isLinkedMobileReimbursement } from "../services/offlineEngine";
import { ReceiptViewerModal } from "./ReceiptViewerModal";

interface HistoryViewProps {
  transactions: MobileTransaction[];
  isSyncing: boolean;
  onTriggerSync: () => void;
  onDeleteTransaction: (tx: MobileTransaction) => void;
  onExportJson: () => void;
}

export const HistoryView = ({
  transactions,
  isSyncing,
  onTriggerSync,
  onDeleteTransaction,
  onExportJson,
}: HistoryViewProps) => {
  usePrivacyMode();
  const [txToDelete, setTxToDelete] = useState<MobileTransaction | null>(null);
  const [viewingReceipt, setViewingReceipt] = useState<string | null>(null);

  const pendingTx = transactions.filter((t) => t.status === "PENDING_SYNC");
  const errorTx = transactions.filter((t) => t.status === "SYNC_ERROR");
  const syncedTx = transactions.filter((t) => t.status === "SYNCED");

  const localReimbByEvt = useMemo(() => {
    const map = new Map<string, number>();
    for (const t of transactions) {
      if (t.status === "SYNC_ERROR" || !isLinkedMobileReimbursement(t)) continue;
      if (t.reimburses_mobile_event_id) {
        const k = t.reimburses_mobile_event_id.trim();
        map.set(k, Math.round(((map.get(k) || 0) + (Number(t.amount) || 0)) * 100) / 100);
      }
    }
    return map;
  }, [transactions]);

  const totalExpenses = transactions
    .filter((t) => t.status !== "SYNC_ERROR" && t.type !== "INCOME" && !isLinkedMobileReimbursement(t))
    .reduce((sum, t) => {
      const reimb = t.event_id ? localReimbByEvt.get(t.event_id) || 0 : 0;
      return sum + Math.max(0, (Number(t.amount) || 0) - reimb);
    }, 0);
  const totalIncome = transactions
    .filter((t) => t.status !== "SYNC_ERROR" && t.type === "INCOME" && !isLinkedMobileReimbursement(t))
    .reduce((sum, t) => sum + (Number(t.amount) || 0), 0);

  const handleConfirmDelete = () => {
    if (txToDelete) {
      onDeleteTransaction(txToDelete);
      setTxToDelete(null);
    }
  };

  return (
    <div className="flex-1 flex flex-col max-w-sm mx-auto w-full px-3 py-2.5 overflow-y-auto no-scrollbar gap-3.5 relative">
      {/* Tarjeta de Resumen y Estado de Sincronización */}
      <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex flex-col gap-3 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-[11px] text-slate-400 font-medium">Gastos en Memoria Local</div>
            <div className="text-xl font-black text-slate-100 font-mono tracking-tight mt-0.5">
              -{formatEuro(totalExpenses)}
            </div>
            {totalIncome > 0 && (
              <div className="text-[10.5px] font-bold text-emerald-400 font-mono mt-0.5">
                Ingresos: +{formatEuro(totalIncome)}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={isSyncing || pendingTx.length === 0}
            onClick={onTriggerSync}
            className={`flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl text-xs font-black transition-all shadow-sm ${
              pendingTx.length > 0
                ? "bg-emerald-500 hover:bg-emerald-400 text-slate-950 active:scale-95 shadow-[0_0_12px_rgba(16,185,129,0.3)]"
                : "bg-[#172033] text-slate-500 cursor-not-allowed border border-white/[0.04]"
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? "animate-spin" : ""}`} />
            <span>{isSyncing ? "Enviando..." : pendingTx.length > 0 ? `Subir (${pendingTx.length})` : "Al día"}</span>
          </button>
        </div>

        {/* Barra de estado y exportación JSON */}
        <div className="pt-2.5 border-t border-white/[0.06] flex items-center justify-between text-xs text-slate-400">
          <span className="flex items-center gap-1.5">
            <span
              className={`w-2 h-2 rounded-full ${
                pendingTx.length > 0 ? "bg-amber-400 animate-pulse shadow-[0_0_6px_rgba(251,191,36,0.6)]" : "bg-emerald-400"
              }`}
            />
            <span className="text-[11.5px] font-medium text-slate-300">
              {pendingTx.length > 0 ? `${pendingTx.length} pendientes de subir` : "Todo sincronizado"}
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

      {/* Sección 1: Gastos Pendientes de Sincronizar */}
      <div>
        <div className="flex items-center justify-between px-1 mb-2">
          <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5" />
            <span>Pendientes de Subir ({pendingTx.length})</span>
          </h4>
        </div>

        {pendingTx.length === 0 ? (
          <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.06] text-center text-xs text-slate-500">
            No hay movimientos pendientes en la memoria local.
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {pendingTx.map((tx) => {
              const emoji = getSubcategoryEmoji(tx.subcategory_name);
              return (
                <div
                  key={tx.event_id}
                  className="p-3 rounded-2xl bg-[#0F172A] border border-amber-500/25 flex items-center justify-between gap-3 shadow-sm"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="w-9 h-9 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-lg shrink-0">
                      {emoji}
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-slate-100 truncate flex items-center gap-1.5">
                        <span className="truncate">{tx.description}</span>
                        {isLinkedMobileReimbursement(tx) ? (
                          <span className="px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[9px] font-extrabold shrink-0">
                            💸 Reembolso
                          </span>
                        ) : tx.is_reimbursable ? (
                          <span className="px-1.5 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/25 text-sky-300 text-[9px] font-bold shrink-0">
                            🤝
                          </span>
                        ) : null}
                      </div>
                      <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5 mt-0.5">
                        <span className="truncate">{tx.subcategory_name}</span>
                        <span className="text-slate-600">•</span>
                        <span>{formatDateDisplay(tx.date)}</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {tx.receipt_base64 && (
                      <button
                        type="button"
                        onClick={() => setViewingReceipt(tx.receipt_base64 || null)}
                        className="p-1.5 rounded-xl text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 hover:bg-emerald-500/20 active:scale-95 transition-all"
                        title="Ver foto del ticket"
                      >
                        <Camera className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {(() => {
                      const isReimb = isLinkedMobileReimbursement(tx);
                      const reimbAmt = !isReimb && tx.type !== "INCOME" ? localReimbByEvt.get(tx.event_id) || 0 : 0;
                      const netAmt = Math.max(0, tx.amount - reimbAmt);
                      return (
                        <div className="text-right">
                          <span className={`font-mono font-black text-sm ${isReimb ? "text-sky-400" : tx.type === "INCOME" ? "text-emerald-400" : "text-amber-300"}`}>
                            {tx.type === "INCOME" || isReimb ? "+" : "-"}{formatEuro(reimbAmt > 0 ? netAmt : tx.amount)}
                          </span>
                          {reimbAmt > 0 && (
                            <div className="text-[9.5px] text-slate-400 font-mono">
                              Bruto: {formatEuro(tx.amount)}
                            </div>
                          )}
                        </div>
                      );
                    })()}
                    <button
                      type="button"
                      title="Eliminar gasto"
                      onClick={() => setTxToDelete(tx)}
                      className="p-1.5 rounded-xl text-slate-500 hover:text-rose-400 active:bg-white/[0.06] transition-colors"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Sección 1b: Errores de Validación (Cola Envenenada) */}
      {errorTx.length > 0 && (
        <div>
          <div className="flex items-center justify-between px-1 mb-2">
            <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-rose-400 flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>Rechazados por Validación ({errorTx.length})</span>
            </h4>
          </div>
          <div className="flex flex-col gap-2">
            {errorTx.map((tx) => {
              const emoji = getSubcategoryEmoji(tx.subcategory_name);
              return (
                <div
                  key={tx.event_id}
                  className="p-3 rounded-2xl bg-[#0F172A] border border-rose-500/35 flex items-center justify-between gap-3 shadow-sm"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="w-9 h-9 rounded-xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center text-lg shrink-0">
                      {emoji}
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-slate-100 truncate">{tx.description}</div>
                      <div className="text-[10.5px] text-rose-300/80 flex items-center gap-1.5 mt-0.5">
                        <span className="truncate">{tx.subcategory_name}</span>
                        <span>•</span>
                        <span>{formatDateDisplay(tx.date)}</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="font-mono font-black text-sm text-rose-400">
                      {tx.type === "INCOME" ? "+" : "-"}{formatEuro(tx.amount)}
                    </span>
                    <button
                      type="button"
                      title="Eliminar apunte con error"
                      onClick={() => setTxToDelete(tx)}
                      className="p-1.5 rounded-xl text-rose-400 hover:text-rose-300 active:bg-white/[0.06] transition-colors"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Sección 2: Gastos Sincronizados y Confirmados */}
      <div>
        <div className="flex items-center justify-between px-1 mb-2">
          <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>Confirmados en Base de Datos ({syncedTx.length})</span>
          </h4>
        </div>

        {syncedTx.length === 0 ? (
          <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.06] text-center text-xs text-slate-500">
            Los movimientos subidos al PC aparecerán aquí.
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {syncedTx.map((tx) => {
              const emoji = getSubcategoryEmoji(tx.subcategory_name);
              return (
                <div
                  key={tx.event_id}
                  className="p-3 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex items-center justify-between gap-3 text-xs shadow-sm"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="w-9 h-9 rounded-xl bg-[#172033] border border-white/[0.06] flex items-center justify-center text-base shrink-0">
                      {emoji}
                    </div>
                    <div className="min-w-0">
                      <div className="font-bold text-xs text-slate-200 truncate flex items-center gap-1.5">
                        <span className="truncate">{tx.description}</span>
                        {isLinkedMobileReimbursement(tx) ? (
                          <span className="px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[9px] font-extrabold shrink-0">
                            💸 Reembolso
                          </span>
                        ) : tx.is_reimbursable ? (
                          <span className="px-1.5 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/25 text-sky-300 text-[9px] font-bold shrink-0">
                            🤝
                          </span>
                        ) : null}
                      </div>
                      <div className="text-[10px] text-slate-400 flex items-center gap-1 mt-0.5">
                        <span className="truncate">{tx.subcategory_name}</span>
                        <span className="text-slate-600">•</span>
                        <span>{formatDateDisplay(tx.date)}</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {(tx.receipt_base64 || tx.receipt_filename) && (
                      <button
                        type="button"
                        onClick={() =>
                          setViewingReceipt(
                            tx.receipt_base64 || getReceiptImageUrl(tx.receipt_filename) || null
                          )
                        }
                        className="p-1.5 rounded-xl text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 hover:bg-emerald-500/20 active:scale-95 transition-all"
                        title="Ver foto del ticket"
                      >
                        <Camera className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {(() => {
                      const isReimb = isLinkedMobileReimbursement(tx);
                      const reimbAmt = !isReimb && tx.type !== "INCOME" ? localReimbByEvt.get(tx.event_id) || 0 : 0;
                      const netAmt = Math.max(0, tx.amount - reimbAmt);
                      return (
                        <div className="text-right">
                          <div className="flex items-center justify-end gap-1 font-mono font-black text-sm">
                            <span className={isReimb ? "text-sky-400" : tx.type === "INCOME" ? "text-emerald-400" : "text-slate-200"}>
                              {tx.type === "INCOME" || isReimb ? "+" : "-"}{formatEuro(reimbAmt > 0 ? netAmt : tx.amount)}
                            </span>
                            <ArrowUpRight className={`w-3 h-3 ${tx.type === "INCOME" || isReimb ? "text-emerald-400" : "text-emerald-500"}`} />
                          </div>
                          {reimbAmt > 0 && (
                            <div className="text-[9.5px] text-slate-400 font-mono">
                              Bruto: {formatEuro(tx.amount)}
                            </div>
                          )}
                        </div>
                      );
                    })()}
                    <button
                      type="button"
                      title="Eliminar gasto sincronizado"
                      onClick={() => setTxToDelete(tx)}
                      className="p-1.5 rounded-xl text-slate-500 hover:text-rose-400 active:bg-white/[0.06] transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Modal Táctil de Confirmación de Borrado */}
      {txToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div className="w-full max-w-xs rounded-2xl bg-[#0F172A] border border-rose-500/40 p-5 shadow-2xl flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/25 text-rose-400 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-sm font-extrabold text-slate-100">¿Eliminar gasto?</h3>
                <p className="text-[11px] text-slate-400 leading-tight mt-0.5">
                  {txToDelete.status === "PENDING_SYNC"
                    ? "Se borrará de la memoria local del teléfono."
                    : "Se revertirá en la base de datos del ordenador."}
                </p>
              </div>
            </div>

            <div className="p-3 rounded-xl bg-[#070B12] border border-white/[0.08] flex items-center justify-between">
              <div className="min-w-0">
                <div className="text-xs font-bold text-slate-200 truncate">{txToDelete.description}</div>
                <div className="text-[10px] text-slate-400">{txToDelete.subcategory_name} • {formatDateDisplay(txToDelete.date)}</div>
              </div>
              <div className="text-sm font-black font-mono text-rose-400 shrink-0">
                {txToDelete.type === "INCOME" ? "+" : "-"}{formatEuro(txToDelete.amount)}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                onClick={() => setTxToDelete(null)}
                className="py-2.5 px-3 rounded-xl bg-[#172033] hover:bg-[#202b44] text-slate-300 text-xs font-bold transition-all active:scale-95 border border-white/[0.08]"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                className="py-2.5 px-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold transition-all shadow-md shadow-rose-950/50 active:scale-95 flex items-center justify-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Eliminar</span>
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

