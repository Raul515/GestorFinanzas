import { Calendar, ChevronRight, Pin } from "lucide-react";
import { ANALYTICS_BLOCK_COLORS, CalendarDayCell } from "../utils/monthlyAnalytics";
import { BudgetBlock, ExpenseBudgetBlock } from "../utils/categories";
import { MonthlyFixedCommitmentItem } from "../types";
import { formatCompactEuro, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface MonthlyCalendarProps {
  title?: string;
  weeks: CalendarDayCell[][];
  fixedBudgetNoticeAmount?: number;
  fixedCommitments?: MonthlyFixedCommitmentItem[];
  showFixedReminders?: boolean;
  onToggleFixedReminders?: () => void;
  onOpenFixedCommitments?: () => void;
  selectedDate?: string | null;
  highlightBlock?: ExpenseBudgetBlock;
  onSelectDay: (cell: CalendarDayCell) => void;
}

const WEEKDAYS = ["L", "M", "X", "J", "V", "S", "D"];
const BLOCK_ORDER: BudgetBlock[] = ["NEEDS", "WANTS", "SAVINGS", "INCOME"];

export const MonthlyCalendar = ({
  title = "Calendario del Mes",
  weeks,
  fixedBudgetNoticeAmount = 0,
  fixedCommitments = [],
  showFixedReminders = false,
  onToggleFixedReminders,
  onOpenFixedCommitments,
  selectedDate = null,
  highlightBlock,
  onSelectDay,
}: MonthlyCalendarProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const showGlobalLegend = !highlightBlock;

  const relevantFixed = fixedCommitments.filter((fc) => {
    if (fc.amount <= 0) return false;
    if (highlightBlock && fc.block !== highlightBlock) return false;
    return true;
  });

  const datedFixedByIso: Record<string, MonthlyFixedCommitmentItem[]> = {};
  let datedCount = 0;
  let undatedSum = 0;
  relevantFixed.forEach((fc) => {
    if (fc.due_date) {
      if (!datedFixedByIso[fc.due_date]) datedFixedByIso[fc.due_date] = [];
      datedFixedByIso[fc.due_date].push(fc);
      datedCount++;
    } else {
      undatedSum = Math.round((undatedSum + fc.amount) * 100) / 100;
    }
  });

  const hasAnyFixed = relevantFixed.length > 0 || fixedBudgetNoticeAmount > 0;

  return (
    <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-2.5 shadow-sm">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-1.5 min-w-0">
          <Calendar className="w-4 h-4 text-emerald-400 shrink-0" />
          <span className="text-xs font-black text-slate-200 truncate">{title}</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {onToggleFixedReminders && hasAnyFixed && (
            <button
              type="button"
              onClick={onToggleFixedReminders}
              className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-extrabold border transition-all active:scale-95 ${
                showFixedReminders
                  ? "bg-sky-500/20 text-sky-200 border-sky-400/50 shadow-[0_0_8px_rgba(56,189,248,0.2)]"
                  : "bg-slate-800/80 text-slate-400 border-white/[0.1]"
              }`}
              title="Activar o desactivar los gastos fijos en el calendario"
            >
              <Pin className="w-3 h-3" />
              <span>Fijos {showFixedReminders ? "ON" : "OFF"}</span>
            </button>
          )}
        </div>
      </div>

      {/* Nota informativa inteligente según estado de 📌 Fijos y si hay fijos sin día */}
      {showFixedReminders && datedCount === 0 && hasAnyFixed ? (
        onOpenFixedCommitments ? (
          <button
            type="button"
            onClick={onOpenFixedCommitments}
            className="w-full text-left px-2.5 py-2 rounded-xl bg-amber-500/10 border border-amber-500/25 text-[10.5px] text-amber-200 leading-snug flex items-center justify-between gap-2 active:scale-[0.99]"
          >
            <span>
              📅 Tus fijos aún no tienen <strong>día habitual (1–28)</strong> asignado. Toca aquí para ponerles día y verlos en el calendario.
            </span>
            <ChevronRight className="w-3.5 h-3.5 text-amber-300 shrink-0" />
          </button>
        ) : null
      ) : showFixedReminders && undatedSum > 0 ? (
        <div className="px-2.5 py-1.5 rounded-xl bg-slate-800/60 border border-white/[0.06] text-[10px] text-slate-300 leading-snug">
          📌 <span className="font-bold text-slate-100">{formatEuro(undatedSum)}</span> en fijos sin día habitual asignado (no se ubican en un día concreto).
        </div>
      ) : !showFixedReminders && fixedBudgetNoticeAmount > 0 ? (
        <div className="px-2.5 py-2 rounded-xl bg-slate-800/50 border border-white/[0.06] text-[10px] text-slate-400 leading-snug flex items-center justify-between gap-2">
          <span>
            📌 <span className="font-bold text-slate-200">+{formatEuro(fixedBudgetNoticeAmount)}</span> en partidas fijas este ciclo. Activa <strong className="text-sky-300">Fijos</strong> arriba para marcarlos por día.
          </span>
        </div>
      ) : null}

      {/* Cabecera L–D */}
      <div className="grid grid-cols-7 gap-1 text-center">
        {WEEKDAYS.map((wd) => (
          <div key={wd} className="text-[10px] font-extrabold text-slate-500 py-0.5">
            {wd}
          </div>
        ))}
      </div>

      {/* Días del mes */}
      <div className="grid grid-cols-7 gap-1">
        {weeks.flat().map((cell) => {
          const dayFixed = showFixedReminders ? datedFixedByIso[cell.isoDate] || [] : [];
          const hasFixed = cell.inCurrentMonth && dayFixed.length > 0;
          const hasActivity = cell.inCurrentMonth && cell.transactions.length > 0;
          const isInteractive = hasActivity || hasFixed;
          const isSelected = selectedDate === cell.isoDate && cell.inCurrentMonth;
          const blockColor = highlightBlock
            ? ANALYTICS_BLOCK_COLORS[highlightBlock]
            : null;

          const dayFixedExpenseSum = hasFixed
            ? Math.round(
                dayFixed
                  .filter((fc) => fc.block !== "INCOME")
                  .reduce((acc, fc) => acc + fc.amount, 0) * 100
              ) / 100
            : 0;
          const fixedBlocksPresent = hasFixed
            ? BLOCK_ORDER.filter((b) => dayFixed.some((fc) => fc.block === b))
            : [];

          const combinedHighlightAmount = Math.round((cell.totalExpense + dayFixedExpenseSum) * 100) / 100;

          return (
            <button
              key={cell.isoDate}
              type="button"
              disabled={!cell.inCurrentMonth || !isInteractive}
              onClick={() => onSelectDay(cell)}
              className={`relative min-h-[44px] rounded-xl border flex flex-col items-center justify-center gap-1 transition-all ${
                !cell.inCurrentMonth
                  ? "border-transparent opacity-20 cursor-default"
                  : isSelected
                  ? "bg-emerald-500/15 border-emerald-500/60 shadow-[0_0_8px_rgba(16,185,129,0.2)]"
                  : hasFixed && !hasActivity
                  ? "bg-sky-500/[0.08] border-dashed border-sky-400/45 hover:border-sky-300/70 active:scale-95 cursor-pointer"
                  : hasFixed && hasActivity
                  ? "bg-[#141E33] border-dashed border-sky-400/50 hover:border-sky-300/70 active:scale-95 cursor-pointer"
                  : hasActivity
                  ? "bg-[#141E33] border-white/[0.09] hover:border-white/[0.2] active:scale-95 cursor-pointer"
                  : cell.isToday
                  ? "bg-[#0B1120] border-sky-500/40 cursor-default"
                  : "bg-[#070B12]/60 border-white/[0.04] cursor-default"
              }`}
              aria-label={
                isInteractive
                  ? `Día ${cell.day}, ${cell.transactions.length} movimientos${hasFixed ? `, ${dayFixed.length} fijos` : ""}`
                  : `Día ${cell.day}`
              }
            >
              {hasFixed && (
                <span
                  className="absolute top-0.5 right-0.5 text-[7.5px] leading-none opacity-90"
                  aria-hidden="true"
                >
                  📌
                </span>
              )}
              <span
                className={`font-bold leading-none ${
                  cell.monthTag ? "text-[9px] tracking-tight" : "text-[11px]"
                } ${
                  cell.isToday
                    ? "text-sky-400"
                    : isInteractive
                    ? "text-slate-100"
                    : "text-slate-500"
                }`}
              >
                {cell.monthTag || cell.day}
              </span>

              {/* Indicadores: círculo relleno = transacción diaria · rombo/tono claro = gasto fijo */}
              {isInteractive ? (
                highlightBlock && blockColor ? (
                  <span
                    className={`text-[8.5px] font-mono font-bold leading-none ${
                      hasFixed && !hasActivity ? blockColor.fixedTextClass : blockColor.textClass
                    }`}
                  >
                    {formatCompactEuro(combinedHighlightAmount, isPrivacyMode)}
                  </span>
                ) : (
                  <div className="flex items-center justify-center gap-0.5 flex-wrap px-0.5">
                    {cell.blocksPresent.map((b) => (
                      <span
                        key={`tx-${b}`}
                        className="w-1.5 h-1.5 rounded-full"
                        style={{ backgroundColor: ANALYTICS_BLOCK_COLORS[b].hex }}
                      />
                    ))}
                    {fixedBlocksPresent.map((b) => (
                      <span
                        key={`fx-${b}`}
                        className="w-1.5 h-1.5 rotate-45 rounded-[1.5px] border"
                        style={{
                          borderColor: ANALYTICS_BLOCK_COLORS[b].fixedHex,
                          backgroundColor: `${ANALYTICS_BLOCK_COLORS[b].fixedHex}44`,
                        }}
                      />
                    ))}
                  </div>
                )
              ) : (
                <span className="h-1.5" />
              )}
            </button>
          );
        })}
      </div>

      {/* Leyenda del calendario global */}
      {showGlobalLegend && (
        <div className="flex items-center justify-center flex-wrap gap-x-3 gap-y-1 pt-1 border-t border-white/[0.05]">
          {BLOCK_ORDER.map((b) => (
            <div key={b} className="flex items-center gap-1 text-[9.5px] text-slate-400 font-medium">
              <span
                className="w-2 h-2 rounded-full"
                style={{ backgroundColor: ANALYTICS_BLOCK_COLORS[b].hex }}
              />
              <span>{ANALYTICS_BLOCK_COLORS[b].shortLabel}</span>
            </div>
          ))}
          {showFixedReminders && datedCount > 0 && (
            <div className="flex items-center gap-1 text-[9.5px] text-sky-300 font-bold">
              <span className="w-2 h-2 rotate-45 rounded-[1.5px] border border-sky-300 bg-sky-300/30 inline-block" />
              <span>📌 Fijo</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
