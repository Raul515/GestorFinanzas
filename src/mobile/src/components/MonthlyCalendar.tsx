import { Calendar, ChevronRight, Pin } from "lucide-react";
import { ANALYTICS_BLOCK_COLORS, CalendarDayCell } from "../utils/monthlyAnalytics";
import { ExpenseBudgetBlock } from "../utils/categories";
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

  const datedFixedByIso: Record<string, MonthlyFixedCommitmentItem[]> = {};
  let hasAnyDatedFixed = false;
  fixedCommitments.forEach((fc) => {
    if (!fc.due_date || fc.amount <= 0) return;
    if (highlightBlock && fc.block !== highlightBlock) return;
    if (!datedFixedByIso[fc.due_date]) datedFixedByIso[fc.due_date] = [];
    datedFixedByIso[fc.due_date].push(fc);
    hasAnyDatedFixed = true;
  });

  return (
    <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-2.5 shadow-sm">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-1.5 min-w-0">
          <Calendar className="w-4 h-4 text-emerald-400 shrink-0" />
          <span className="text-xs font-black text-slate-200 truncate">{title}</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {onToggleFixedReminders && hasAnyDatedFixed && (
            <button
              type="button"
              onClick={onToggleFixedReminders}
              className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border transition-all active:scale-95 ${
                showFixedReminders
                  ? "bg-sky-500/15 text-sky-300 border-sky-500/40"
                  : "bg-slate-800/80 text-slate-400 border-white/[0.08]"
              }`}
              title="Mostrar u ocultar recordatorios de recibos fijos con día configurado"
            >
              <Pin className="w-2.5 h-2.5" />
              <span>Fijos</span>
            </button>
          )}
          <span className="text-[10px] text-slate-400 font-medium">Pulsa un día</span>
        </div>
      </div>

      {/* Aviso informativo de partidas fijas presupuestadas (pulsable para abrir 💼 Nómina y Fijos) */}
      {fixedBudgetNoticeAmount > 0 &&
        (onOpenFixedCommitments ? (
          <button
            type="button"
            onClick={onOpenFixedCommitments}
            className="w-full text-left px-2.5 py-2 rounded-xl bg-slate-800/60 hover:bg-slate-800/90 border border-white/[0.08] text-[10.5px] text-slate-300 leading-snug flex items-center justify-between gap-2 active:scale-[0.99] transition-all"
          >
            <span>
              📌 <span className="font-bold text-slate-100">+{formatEuro(fixedBudgetNoticeAmount)}</span> en partidas fijas de este ciclo (toca para ver o ajustar).
            </span>
            <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          </button>
        ) : (
          <div className="px-2.5 py-2 rounded-xl bg-slate-800/60 border border-white/[0.06] text-[10.5px] text-slate-300 leading-snug">
            📌 <span className="font-bold text-slate-100">+{formatEuro(fixedBudgetNoticeAmount)}</span> en partidas fijas presupuestadas este ciclo.
          </div>
        ))}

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

          return (
            <button
              key={cell.isoDate}
              type="button"
              disabled={!cell.inCurrentMonth || !isInteractive}
              onClick={() => onSelectDay(cell)}
              className={`relative min-h-[42px] rounded-xl border flex flex-col items-center justify-center gap-1 transition-all ${
                !cell.inCurrentMonth
                  ? "border-transparent opacity-20 cursor-default"
                  : isSelected
                  ? "bg-emerald-500/15 border-emerald-500/60 shadow-[0_0_8px_rgba(16,185,129,0.2)]"
                  : isInteractive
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
                  className="absolute top-0.5 right-1 text-[8px] leading-none text-sky-300"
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

              {/* Indicadores por bloque */}
              {hasActivity ? (
                highlightBlock && blockColor ? (
                  <span className={`text-[8.5px] font-mono font-bold leading-none ${blockColor.textClass}`}>
                    {formatCompactEuro(cell.totalExpense, isPrivacyMode)}
                  </span>
                ) : (
                  <div className="flex items-center justify-center gap-0.5 flex-wrap px-0.5">
                    {cell.blocksPresent.map((b) => (
                      <span
                        key={b}
                        className="w-1.5 h-1.5 rounded-full"
                        style={{ backgroundColor: ANALYTICS_BLOCK_COLORS[b].hex }}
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
          {(["NEEDS", "WANTS", "SAVINGS", "INCOME"] as const).map((b) => (
            <div key={b} className="flex items-center gap-1 text-[9.5px] text-slate-400 font-medium">
              <span
                className="w-2 h-2 rounded-full"
                style={{ backgroundColor: ANALYTICS_BLOCK_COLORS[b].hex }}
              />
              <span>{ANALYTICS_BLOCK_COLORS[b].shortLabel}</span>
            </div>
          ))}
          {showFixedReminders && hasAnyDatedFixed && (
            <div className="flex items-center gap-1 text-[9.5px] text-sky-300 font-medium">
              <span>📌</span>
              <span>Fijo</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
