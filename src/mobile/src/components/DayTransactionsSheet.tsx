import { MouseEvent, useState } from "react";
import { Camera, X } from "lucide-react";
import { HistoricalTransactionItem, MonthlyFixedCommitmentItem, SubcategoryItem } from "../types";
import { getReceiptImageUrl } from "../services/api";
import { getSubcategoryEmoji } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import {
  ANALYTICS_BLOCK_COLORS,
  CalendarDayCell,
  getEffectiveNetAmount,
  getTransactionBlock,
  isHistoricalReimbursement,
} from "../utils/monthlyAnalytics";
import { ReceiptViewerModal } from "./ReceiptViewerModal";

interface DayTransactionsSheetProps {
  dayCell: CalendarDayCell | null;
  subcategories: SubcategoryItem[];
  showIncomeSummary?: boolean;
  fixedItems?: MonthlyFixedCommitmentItem[];
  onClose: () => void;
}

export const DayTransactionsSheet = ({
  dayCell,
  subcategories,
  showIncomeSummary = true,
  fixedItems = [],
  onClose,
}: DayTransactionsSheetProps) => {
  usePrivacyMode();
  const [viewingReceipt, setViewingReceipt] = useState<string | null>(null);

  if (!dayCell) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-end justify-center p-2 sm:items-center"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm bg-[#0F172A] border border-white/[0.1] rounded-3xl p-4 shadow-2xl max-h-[78vh] flex flex-col gap-3"
        onClick={(e: MouseEvent) => e.stopPropagation()}
      >
        {/* Cabecera DD/MM/AAAA */}
        <div className="flex items-center justify-between border-b border-white/[0.06] pb-2.5">
          <div>
            <h3 className="text-sm font-black text-slate-100">
              {formatDateDisplay(dayCell.isoDate)}
            </h3>
            <p className="text-[10.5px] text-slate-400 font-medium">
              {dayCell.transactions.length} movimiento{dayCell.transactions.length === 1 ? "" : "s"}
              {fixedItems.length > 0
                ? ` · ${fixedItems.length} fijo${fixedItems.length === 1 ? "" : "s"}`
                : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-300 active:scale-95"
            aria-label="Cerrar detalle del día"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Resumen del día */}
        {showIncomeSummary ? (
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-xl bg-[#070B12] border border-white/[0.06] px-3 py-2 flex flex-col">
              <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                Gastos
              </span>
              <span className="text-sm font-black font-mono text-rose-400">
                -{formatEuro(dayCell.totalExpense)}
              </span>
            </div>
            <div className="rounded-xl bg-[#070B12] border border-white/[0.06] px-3 py-2 flex flex-col">
              <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                Ingresos
              </span>
              <span className="text-sm font-black font-mono text-sky-400">
                +{formatEuro(dayCell.totalIncome)}
              </span>
            </div>
          </div>
        ) : (
          <div className="rounded-xl bg-[#070B12] border border-white/[0.06] px-3 py-2.5 flex items-center justify-between">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Total gastos del día
            </span>
            <span className="text-sm font-black font-mono text-rose-400">
              -{formatEuro(dayCell.totalExpense)}
            </span>
          </div>
        )}

        {/* Listado de movimientos */}
        <div className="flex-1 overflow-y-auto flex flex-col gap-2 pr-0.5">
          {dayCell.transactions.map((tx: HistoricalTransactionItem, idx: number) => {
            const block = getTransactionBlock(tx, subcategories);
            const blockMeta = ANALYTICS_BLOCK_COLORS[block];
            const emoji = getSubcategoryEmoji(tx.subcategory_name);
            const isReimb = isHistoricalReimbursement(tx);
            const isIncome = isReimb || block === "INCOME";
            const reimbAmt = Number(tx.reimbursed_amount) || 0;
            const displayAmt = isIncome ? tx.amount : getEffectiveNetAmount(tx);
            const receiptSrc = tx.receipt_filename || tx.receipt_url;

            return (
              <div
                key={`${tx.id}-${idx}`}
                className="p-2.5 rounded-2xl bg-[#070B12]/90 border border-white/[0.07] flex items-center justify-between gap-2.5"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="w-8 h-8 rounded-xl bg-[#172033] border border-white/[0.06] flex items-center justify-center text-base shrink-0">
                    {emoji}
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-slate-100 truncate flex items-center gap-1.5">
                      <span className="truncate">{tx.description || tx.subcategory_name}</span>
                      {isReimb && (
                        <span className="text-[9px] font-extrabold px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 shrink-0">
                          💸 Reembolso
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <span className={`text-[9.5px] font-bold px-1.5 py-0.5 rounded-md border ${blockMeta.bgSoftClass} ${blockMeta.textClass} ${blockMeta.borderClass}`}>
                        {blockMeta.shortLabel}
                      </span>
                      <span className="text-[10px] text-slate-400 truncate">
                        {tx.subcategory_name}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  {receiptSrc && (
                    <button
                      type="button"
                      onClick={() => setViewingReceipt(getReceiptImageUrl(receiptSrc) ?? null)}
                      className="p-1.5 rounded-xl text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 active:scale-95"
                      title="Ver foto del ticket"
                    >
                      <Camera className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <div className="text-right">
                    <span
                      className={`font-mono font-black text-xs ${
                        isIncome ? "text-sky-400" : "text-slate-100"
                      }`}
                    >
                      {isIncome ? "+" : "-"}
                      {formatEuro(displayAmt)}
                    </span>
                    {!isReimb && reimbAmt > 0 && (
                      <div className="text-[9px] text-slate-400 font-mono">
                        Pagado: {formatEuro(tx.amount)}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}

          {fixedItems.length > 0 && (
            <div className="mt-1 pt-2.5 border-t border-white/[0.08] flex flex-col gap-1.5">
              <div className="flex items-center justify-between px-1">
                <span className="text-[10px] font-black uppercase tracking-wider text-sky-300">
                  📌 Recibos fijos previstos este día
                </span>
              </div>
              <p className="text-[9.5px] text-slate-400 px-1 leading-snug">
                Informativos · ya descontados desde el inicio del ciclo (no se suman dos veces).
              </p>
              {fixedItems.map((fc) => {
                const blockMeta = ANALYTICS_BLOCK_COLORS[fc.block];
                const isInc = fc.block === "INCOME";
                return (
                  <div
                    key={`fc-${fc.id}`}
                    className="p-2.5 rounded-2xl bg-sky-500/[0.06] border border-sky-500/20 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-slate-100 truncate">
                        📌 {fc.name}
                      </div>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span
                          className={`text-[9px] font-bold px-1.5 py-0.5 rounded-md border ${blockMeta.bgSoftClass} ${blockMeta.textClass} ${blockMeta.borderClass}`}
                        >
                          {blockMeta.shortLabel}
                        </span>
                        <span className="text-[10px] text-slate-400 truncate">
                          {fc.subcategory_name}
                        </span>
                      </div>
                    </div>
                    <span
                      className={`font-mono font-black text-xs shrink-0 ${
                        isInc ? "text-sky-400" : "text-slate-200"
                      }`}
                    >
                      {isInc ? "+" : "-"}
                      {formatEuro(fc.amount)}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <ReceiptViewerModal
        imageUrl={viewingReceipt}
        onClose={() => setViewingReceipt(null)}
      />
    </div>
  );
};
