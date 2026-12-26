import { Calendar } from "lucide-react";
import { ANALYTICS_BLOCK_COLORS, CalendarDayCell } from "../utils/monthlyAnalytics";
import { ExpenseBudgetBlock } from "../utils/categories";
import { formatCompactEuro, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface MonthlyCalendarProps {
  title?: string;
  weeks: CalendarDayCell[][];
  fixedBudgetNoticeAmount?: number;
  selectedDate?: string | null;
  highlightBlock?: ExpenseBudgetBlock;
  onSelectDay: (cell: CalendarDayCell) => void;
}

const WEEKDAYS = ["L", "M", "X", "J", "V", "S", "D"];

export const MonthlyCalendar = ({
  title = "Calendario del Mes",
  weeks,
  fixedBudgetNoticeAmount = 0,
  selectedDate = null,
  highlightBlock,
  onSelectDay,
}: MonthlyCalendarProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const showGlobalLegend = !highlightBlock;

  return (
    <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-2.5 shadow-sm">
      <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-1.5">
          <Calendar className="w-4 h-4 text-emerald-400" />
          <span className="text-xs font-black text-slate-200">{title}</span>
        </div>
        <span className="text-[10px] text-slate-400 font-medium">Pulsa un día</span>
      </div>

      {/* Opción 2A: aviso informativo de partidas fijas presupuestadas (sin fecha concreta) */}
      {fixedBudgetNoticeAmount > 0 && (
        <div className="px-2.5 py-2 rounded-xl bg-slate-800/60 border border-white/[0.06] text-[10.5px] text-slate-300 leading-snug">
          📌 <span className="font-bold text-slate-100">+{formatEuro(fixedBudgetNoticeAmount)}</span> en partidas fijas presupuestadas este mes (sin fecha diaria).
        </div>
      )}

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
          const hasActivity = cell.inCurrentMonth && cell.transactions.length > 0;
          const isSelected = selectedDate === cell.isoDate && cell.inCurrentMonth;
          const blockColor = highlightBlock
            ? ANALYTICS_BLOCK_COLORS[highlightBlock]
            : null;

          return (
            <button
              key={cell.isoDate}
              type="button"
              disabled={!cell.inCurrentMonth || !hasActivity}
              onClick={() => onSelectDay(cell)}
              className={`min-h-[42px] rounded-xl border flex flex-col items-center justify-center gap-1 transition-all ${
                !cell.inCurrentMonth
                  ? "border-transparent opacity-20 cursor-default"
                  : isSelected
                  ? "bg-emerald-500/15 border-emerald-500/60 shadow-[0_0_8px_rgba(16,185,129,0.2)]"
                  : hasActivity
                  ? "bg-[#141E33] border-white/[0.09] hover:border-white/[0.2] active:scale-95 cursor-pointer"
                  : cell.isToday
                  ? "bg-[#0B1120] border-sky-500/40 cursor-default"
                  : "bg-[#070B12]/60 border-white/[0.04] cursor-default"
              }`}
              aria-label={
                hasActivity
                  ? `Día ${cell.day}, ${cell.transactions.length} movimientos`
                  : `Día ${cell.day}`
              }
            >
              <span
                className={`font-bold leading-none ${
                  cell.monthTag ? "text-[9px] tracking-tight" : "text-[11px]"
                } ${
                  cell.isToday
                    ? "text-sky-400"
                    : hasActivity
                    ? "text-slate-100"
                    : "text-slate-500"
                }`}
              >
                {cell.monthTag || cell.day}
              </span>

              {/* Indicadores por bloque (modificable a 🔴/🟢 simple en el futuro si se desea) */}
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
        </div>
      )}
    </div>
  );
};
