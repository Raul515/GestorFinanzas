import { TouchEvent, useMemo, useRef, useState } from "react";
import { ArrowLeft, BarChart3, Calendar, TrendingUp } from "lucide-react";
import { HistoricalTransactionItem, MobileMonthlySummary, SubcategoryItem } from "../types";
import { ExpenseBudgetBlock, getSubcategoryEmoji } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import {
  ANALYTICS_BLOCK_COLORS,
  buildBlockEvolutionSeries,
  buildBlockSubcategoryBreakdown,
  buildCalendarMatrix,
  CalendarDayCell,
  computeBlockKPIs,
  getBlockFixedBudget,
  getBlockSummary,
  getTransactionBlock,
} from "../utils/monthlyAnalytics";
import { CategoryLineChart } from "./CategoryLineChart";
import { DayTransactionsSheet } from "./DayTransactionsSheet";
import { MonthlyCalendar } from "./MonthlyCalendar";

interface CategoryDetailModalProps {
  block: ExpenseBudgetBlock;
  monthStr: string;
  monthLabel: string;
  cycleRange?: { startDate: string; endDate: string; isNaturalMonth?: boolean };
  summary: MobileMonthlySummary;
  prevSummary?: MobileMonthlySummary | null;
  monthTransactions: HistoricalTransactionItem[];
  subcategories: SubcategoryItem[];
  showFixedReminders?: boolean;
  onToggleFixedReminders?: () => void;
  onOpenFixedCommitments?: () => void;
  onClose: () => void;
}

const PANES = [
  { key: "calendar", label: "Calendario", icon: Calendar },
  { key: "evolution", label: "Evolución", icon: TrendingUp },
  { key: "breakdown", label: "Desglose", icon: BarChart3 },
] as const;

export const CategoryDetailModal = ({
  block,
  monthStr,
  monthLabel,
  cycleRange,
  summary,
  prevSummary,
  monthTransactions,
  subcategories,
  showFixedReminders = false,
  onToggleFixedReminders,
  onOpenFixedCommitments,
  onClose,
}: CategoryDetailModalProps) => {
  usePrivacyMode();
  const [paneIndex, setPaneIndex] = useState(0);
  const [selectedDay, setSelectedDay] = useState<CalendarDayCell | null>(null);
  const touchStartXRef = useRef<number | null>(null);

  const meta = ANALYTICS_BLOCK_COLORS[block];
  const blockSummary = getBlockSummary(summary, block);
  const fixedBudget = useMemo(
    () => getBlockFixedBudget(summary, block, subcategories),
    [summary, block, subcategories]
  );

  const blockTxs = useMemo(
    () => monthTransactions.filter((t) => getTransactionBlock(t, subcategories) === block),
    [monthTransactions, subcategories, block]
  );

  const calendarWeeks = useMemo(
    () => buildCalendarMatrix(monthStr, blockTxs, subcategories, block, cycleRange),
    [monthStr, blockTxs, subcategories, block, cycleRange]
  );

  const blockFixedCommitments = useMemo(
    () => (summary.fixed_commitments || []).filter((fc) => fc.block === block && fc.amount > 0),
    [summary.fixed_commitments, block]
  );

  const evolutionSeries = useMemo(
    () => buildBlockEvolutionSeries(monthStr, blockTxs, fixedBudget, cycleRange, blockFixedCommitments),
    [monthStr, blockTxs, fixedBudget, cycleRange, blockFixedCommitments]
  );

  const breakdown = useMemo(
    () => buildBlockSubcategoryBreakdown(summary, block, blockTxs, subcategories),
    [summary, block, blockTxs, subcategories]
  );

  const kpis = useMemo(
    () =>
      computeBlockKPIs(
        monthStr,
        block,
        blockTxs,
        fixedBudget,
        blockSummary.spent,
        prevSummary,
        cycleRange
      ),
    [monthStr, block, blockTxs, fixedBudget, blockSummary.spent, prevSummary, cycleRange]
  );

  const handleTouchStart = (e: TouchEvent<HTMLDivElement>) => {
    touchStartXRef.current = e.touches[0]?.clientX ?? null;
  };

  const handleTouchEnd = (e: TouchEvent<HTMLDivElement>) => {
    if (touchStartXRef.current === null) return;
    const endX = e.changedTouches[0]?.clientX ?? touchStartXRef.current;
    const delta = endX - touchStartXRef.current;
    touchStartXRef.current = null;
    if (Math.abs(delta) < 48) return;
    if (delta < 0 && paneIndex < PANES.length - 1) {
      setPaneIndex((p) => p + 1);
    } else if (delta > 0 && paneIndex > 0) {
      setPaneIndex((p) => p - 1);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-[#070B12] flex flex-col text-slate-100">
      {/* Cabecera */}
      <header className="pt-[max(env(safe-area-inset-top,0px),12px)] pb-2.5 px-3 border-b border-white/[0.08] bg-[#0F172A]/95 backdrop-blur-md flex items-center justify-between gap-2 max-w-sm mx-auto w-full shrink-0">
        <button
          type="button"
          onClick={onClose}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800/80 border border-white/[0.08] text-xs font-bold text-slate-200 active:scale-95 shrink-0"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Volver</span>
        </button>

        <div className="text-right min-w-0">
          <div className={`text-xs font-black truncate ${meta.textClass}`}>
            {meta.label}
          </div>
          <div className="text-[10px] text-slate-400 font-medium">
            {monthLabel} · {formatEuro(blockSummary.spent)}
          </div>
        </div>
      </header>

      {/* Selector de 3 pantallas */}
      <div className="px-3 pt-2.5 pb-1 max-w-sm mx-auto w-full shrink-0">
        <div className="grid grid-cols-3 gap-1 p-1 rounded-2xl bg-[#0F172A] border border-white/[0.08]">
          {PANES.map((pane, idx) => {
            const Icon = pane.icon;
            const active = paneIndex === idx;
            return (
              <button
                key={pane.key}
                type="button"
                onClick={() => setPaneIndex(idx)}
                className={`py-2 px-1.5 rounded-xl flex items-center justify-center gap-1 text-[10.5px] font-bold transition-all ${
                  active
                    ? `${meta.bgSoftClass} ${meta.textClass} border ${meta.borderClass}`
                    : "text-slate-400 border border-transparent"
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{pane.label}</span>
              </button>
            );
          })}
        </div>
        <div className="flex items-center justify-center gap-1.5 pt-2">
          {PANES.map((pane, idx) => (
            <span
              key={pane.key}
              className={`h-1 rounded-full transition-all ${
                paneIndex === idx ? `w-5 ${meta.dotClass}` : "w-1.5 bg-slate-700"
              }`}
            />
          ))}
        </div>
      </div>

      {/* Área con swipe horizontal */}
      <div
        className="flex-1 overflow-y-auto px-3 py-2 max-w-sm mx-auto w-full"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
      >
        {paneIndex === 0 && (
          <div className="flex flex-col gap-2.5">
            <MonthlyCalendar
              title={`Calendario de ${meta.shortLabel}`}
              weeks={calendarWeeks}
              fixedBudgetNoticeAmount={fixedBudget}
              fixedCommitments={summary.fixed_commitments || []}
              showFixedReminders={showFixedReminders}
              onToggleFixedReminders={onToggleFixedReminders}
              onOpenFixedCommitments={onOpenFixedCommitments}
              highlightBlock={block}
              selectedDate={selectedDay?.isoDate || null}
              onSelectDay={(cell) => setSelectedDay(cell)}
            />
            {blockTxs.length === 0 && (
              <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-center text-[11px] text-slate-400">
                No hay transacciones con fecha en este bloque durante {monthLabel}.
              </div>
            )}
          </div>
        )}

        {paneIndex === 1 && (
          <div className="flex flex-col gap-2.5">
            <CategoryLineChart
              block={block}
              series={evolutionSeries}
              targetAmount={blockSummary.budget}
              fixedBudget={fixedBudget}
              useDateAxisLabels={cycleRange ? cycleRange.isNaturalMonth === false : false}
              showFixedReminders={showFixedReminders}
              hasFixedCommitments={blockFixedCommitments.length > 0}
              onToggleFixedReminders={onToggleFixedReminders}
            />
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Real Acumulado
                </span>
                <div className={`text-base font-black font-mono mt-0.5 ${meta.textClass}`}>
                  {formatEuro(blockSummary.spent)}
                </div>
              </div>
              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Objetivo 50/30/20
                </span>
                <div className="text-base font-black font-mono text-slate-100 mt-0.5">
                  {formatEuro(blockSummary.budget)}
                </div>
              </div>
            </div>
          </div>
        )}

        {paneIndex === 2 && (
          <div className="flex flex-col gap-2.5 pb-4">
            {/* KPIs */}
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Movimientos
                </span>
                <div className="text-base font-black font-mono text-slate-100 mt-0.5">
                  {kpis.txCount}
                </div>
                <span className="text-[9.5px] text-slate-500">
                  en {kpis.activeDays} día{kpis.activeDays === 1 ? "" : "s"}
                </span>
              </div>
              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Media Diaria
                </span>
                <div className="text-base font-black font-mono text-slate-100 mt-0.5">
                  {formatEuro(kpis.avgDaily)}
                </div>
                <span className="text-[9.5px] text-slate-500">fijo + variable</span>
              </div>

              {kpis.maxDayDate && (
                <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                  <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                    Pico Máximo
                  </span>
                  <div className={`text-sm font-black font-mono mt-0.5 ${meta.textClass}`}>
                    {formatEuro(kpis.maxDayAmount)}
                  </div>
                  <span className="text-[9.5px] text-slate-500">
                    {formatDateDisplay(kpis.maxDayDate)}
                  </span>
                </div>
              )}

              {kpis.projectedEndOfMonth !== null && (
                <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                  <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                    Proyección Mes
                  </span>
                  <div className="text-sm font-black font-mono text-slate-100 mt-0.5">
                    {formatEuro(kpis.projectedEndOfMonth)}
                  </div>
                  <span className="text-[9.5px] text-slate-500">al ritmo actual</span>
                </div>
              )}

              {kpis.vsPrevMonthDelta !== null && (
                <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3 col-span-2 flex items-center justify-between">
                  <div>
                    <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                      Vs Mes Anterior
                    </span>
                    <div className="text-[10px] text-slate-500">
                      {kpis.vsPrevMonthPct !== null
                        ? `${kpis.vsPrevMonthPct > 0 ? "+" : ""}${kpis.vsPrevMonthPct.toFixed(1)}% variación`
                        : "Sin base previa"}
                    </div>
                  </div>
                  <span
                    className={`text-sm font-black font-mono ${
                      kpis.vsPrevMonthDelta <= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {kpis.vsPrevMonthDelta > 0 ? "+" : ""}
                    {formatEuro(kpis.vsPrevMonthDelta)}
                  </span>
                </div>
              )}
            </div>

            {/* Ranking de subcategorías */}
            <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3.5 flex flex-col gap-2.5">
              <div className="text-xs font-black text-slate-200 border-b border-white/[0.06] pb-2">
                Desglose por Subcategoría
              </div>
              {breakdown.length === 0 ? (
                <div className="text-[11px] text-slate-500 text-center py-4">
                  Sin importes registrados en este bloque.
                </div>
              ) : (
                <div className="flex flex-col gap-2.5">
                  {breakdown.map((item) => (
                    <div key={item.subcategoryId} className="flex flex-col gap-1">
                      <div className="flex items-center justify-between text-xs gap-2">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="text-sm shrink-0">
                            {getSubcategoryEmoji(item.subcategoryName)}
                          </span>
                          <span className="font-bold text-slate-200 truncate text-[11.5px]">
                            {item.subcategoryName}
                          </span>
                        </div>
                        <span className="font-mono font-bold text-slate-100 text-[11.5px] shrink-0">
                          {formatEuro(item.realTotal)}
                        </span>
                      </div>
                      <div className="w-full h-1.5 bg-[#070B12] rounded-full overflow-hidden border border-white/[0.05]">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min(100, item.percentOfBlock)}%`,
                            backgroundColor: meta.hex,
                          }}
                        />
                      </div>
                      <div className="flex items-center justify-between text-[9.5px] text-slate-400">
                        <span>
                          {item.fixedBudget > 0 ? `Fijo: ${formatEuro(item.fixedBudget)}` : "Sin fijo"}
                          {" · "}
                          {item.txAmount > 0 ? `Txs: ${formatEuro(item.txAmount)}` : "Sin txs"}
                        </span>
                        <span className="font-mono font-semibold">
                          {item.percentOfBlock.toFixed(1)}%
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      <DayTransactionsSheet
        dayCell={selectedDay}
        subcategories={subcategories}
        showIncomeSummary={false}
        fixedItems={
          showFixedReminders && selectedDay
            ? (summary.fixed_commitments || []).filter(
                (fc) => fc.block === block && fc.due_date === selectedDay.isoDate && fc.amount > 0
              )
            : []
        }
        onClose={() => setSelectedDay(null)}
      />
    </div>
  );
};
