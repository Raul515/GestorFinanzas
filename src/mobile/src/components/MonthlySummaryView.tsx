import { useState, useEffect, useCallback, useMemo, ChangeEvent } from "react";
import { RefreshCw, ShieldCheck, AlertTriangle, TrendingUp, PieChart, Briefcase, ChevronRight, Compass } from "lucide-react";
import {
  HistoricalTransactionItem,
  MobileCycleRuleItem,
  MobileMonthlySummary,
  MobileTransaction,
  SubcategoryItem,
} from "../types";
import { fetchMonthlySummary } from "../services/api";
import { getOfflineMonthlySummary } from "../services/storage";
import { ExpenseBudgetBlock } from "../utils/categories";
import {
  getCurrentFinancialMonthString,
  getCycleDateRange,
} from "../utils/financialCycle";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import {
  buildCalendarMatrix,
  buildDonutChartData,
  CalendarDayCell,
  getBlockFixedBudget,
  getPreviousMonthString,
  mergeMonthTransactions,
} from "../utils/monthlyAnalytics";
import { CategoryDetailModal } from "./CategoryDetailModal";
import { DayTransactionsSheet } from "./DayTransactionsSheet";
import { MonthlyCalendar } from "./MonthlyCalendar";
import { MonthlyDonutChart } from "./MonthlyDonutChart";

interface MonthlySummaryViewProps {
  isServerOnline: boolean;
  transactions: MobileTransaction[];
  historyCache: HistoricalTransactionItem[];
  subcategories: SubcategoryItem[];
  cycleRules?: MobileCycleRuleItem[];
  cachedSummariesMap: Record<string, MobileMonthlySummary>;
  onSummaryLoaded: (summary: MobileMonthlySummary) => void;
  onRequestReconnect: () => Promise<boolean> | void;
  onOpenFixedCommitments: (monthStr: string, monthLabel: string) => void;
  onOpenGuidelines: (monthStr: string, monthLabel: string) => void;
}

const MONTH_NAMES_ES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

const formatMonthLabelEs = (monthStr: string) => {
  const parts = (monthStr || "").split("-");
  if (parts.length !== 2) return monthStr;
  const idx = parseInt(parts[1], 10) - 1;
  return `${MONTH_NAMES_ES[idx] || parts[1]} ${parts[0]}`;
};

export const MonthlySummaryView = ({
  isServerOnline,
  transactions,
  historyCache,
  subcategories,
  cycleRules,
  cachedSummariesMap,
  onSummaryLoaded,
  onRequestReconnect,
  onOpenFixedCommitments,
  onOpenGuidelines,
}: MonthlySummaryViewProps) => {
  usePrivacyMode();
  const initialCycleMonth = getCurrentFinancialMonthString(cycleRules);
  const [currentMonth, setCurrentMonth] = useState(() => initialCycleMonth);
  const [showFixedOnCalendar, setShowFixedOnCalendar] = useState<boolean>(() => {
    try {
      return localStorage.getItem("gestor_mobile_calendar_show_fixed") === "true";
    } catch {
      return false;
    }
  });

  const handleToggleFixedOnCalendar = useCallback(() => {
    setShowFixedOnCalendar((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("gestor_mobile_calendar_show_fixed", next ? "true" : "false");
      } catch {
        // Ignorar restricciones de storage
      }
      return next;
    });
  }, []);

  const [summary, setSummary] = useState<MobileMonthlySummary | null>(
    () =>
      cachedSummariesMap[initialCycleMonth] ||
      getOfflineMonthlySummary(initialCycleMonth, transactions, subcategories)
  );
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [selectedDayCell, setSelectedDayCell] = useState<CalendarDayCell | null>(null);
  const [detailBlock, setDetailBlock] = useState<ExpenseBudgetBlock | null>(null);

  const loadData = useCallback(
    async (monthStr: string, forceReconnect = false) => {
      const localFallback =
        cachedSummariesMap[monthStr] || getOfflineMonthlySummary(monthStr, transactions, subcategories);
      setSummary(localFallback);

      let online = isServerOnline;
      if (forceReconnect) {
        const reconnected = await onRequestReconnect();
        if (typeof reconnected === "boolean") {
          online = reconnected;
        }
      }

      if (!online) {
        setErrorMessage(null);
        return;
      }

      setLoading(true);
      setErrorMessage(null);
      try {
        const data = await fetchMonthlySummary(monthStr);
        if (data) {
          setSummary(data);
          onSummaryLoaded(data);
        } else {
          setSummary(localFallback);
        }
      } catch {
        setSummary(localFallback);
      } finally {
        setLoading(false);
      }
    },
    [isServerOnline, cachedSummariesMap, transactions, subcategories, onSummaryLoaded, onRequestReconnect]
  );

  useEffect(() => {
    loadData(currentMonth, false);
    setSelectedDayCell(null);
    setDetailBlock(null);
  }, [currentMonth, isServerOnline]);

  // Mantener sincronizada la vista si cambian las transacciones pendientes en el mes actual
  const effectiveSummary = cachedSummariesMap[currentMonth] || summary;

  const activeCycleRange = useMemo(() => {
    if (effectiveSummary?.cycle_start_date && effectiveSummary?.cycle_end_date) {
      const nat = getCycleDateRange(currentMonth);
      return {
        startDate: effectiveSummary.cycle_start_date,
        endDate: effectiveSummary.cycle_end_date,
        cycleStartDay: effectiveSummary.cycle_start_day || 1,
        isNaturalMonth:
          effectiveSummary.cycle_start_date === nat.startDate &&
          effectiveSummary.cycle_end_date === nat.endDate,
      };
    }
    return getCycleDateRange(currentMonth, cycleRules);
  }, [currentMonth, effectiveSummary, cycleRules]);

  const monthTransactions = useMemo(
    () =>
      mergeMonthTransactions(
        currentMonth,
        effectiveSummary,
        historyCache,
        transactions,
        subcategories,
        cycleRules
      ),
    [currentMonth, effectiveSummary, historyCache, transactions, subcategories, cycleRules]
  );

  const donutData = useMemo(
    () => (effectiveSummary ? buildDonutChartData(effectiveSummary) : null),
    [effectiveSummary]
  );

  const globalCalendarWeeks = useMemo(
    () => buildCalendarMatrix(currentMonth, monthTransactions, subcategories, undefined, activeCycleRange),
    [currentMonth, monthTransactions, subcategories, activeCycleRange]
  );

  const totalFixedBudget = useMemo(() => {
    if (!effectiveSummary) return 0;
    const sum =
      getBlockFixedBudget(effectiveSummary, "NEEDS", subcategories) +
      getBlockFixedBudget(effectiveSummary, "WANTS", subcategories) +
      getBlockFixedBudget(effectiveSummary, "SAVINGS", subcategories);
    return Math.round(sum * 100) / 100;
  }, [effectiveSummary, subcategories]);

  const prevSummary = cachedSummariesMap[getPreviousMonthString(currentMonth)] || null;

  const getMonthOptions = (activeMonth: string) => {
    const now = new Date();
    const opts: string[] = [];
    const seen = new Set<string>();
    for (let offset = 3; offset >= -24; offset--) {
      const d = new Date(now.getFullYear(), now.getMonth() + offset, 1);
      const val = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
      if (!seen.has(val)) {
        seen.add(val);
        opts.push(val);
      }
    }
    if (activeMonth && !seen.has(activeMonth)) {
      opts.push(activeMonth);
      opts.sort((a, b) => b.localeCompare(a));
    }
    return opts;
  };

  const shiftMonth = (delta: number) => {
    const [y, m] = currentMonth.split("-").map(Number);
    if (Number.isNaN(y) || Number.isNaN(m)) return;
    const d = new Date(y, m - 1 + delta, 1);
    setCurrentMonth(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
  };

  return (
    <div className="flex-1 flex flex-col max-w-sm mx-auto w-full px-3 py-2 overflow-y-auto overflow-x-hidden no-scrollbar gap-2.5 text-slate-100">
      {/* 1. Cabecera apilada con selector de mes universal (compatible iOS/Android) y botón de refresco */}
      <div className="flex flex-col pt-0.5 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="p-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 shrink-0">
            <PieChart className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h2 className="font-black text-sm tracking-tight text-slate-100">Mi Mes</h2>
            <p className="text-[10px] text-slate-400 font-medium">
              {!activeCycleRange.isNaturalMonth
                ? `${formatDateDisplay(activeCycleRange.startDate)} – ${formatDateDisplay(activeCycleRange.endDate)}`
                : "Análisis, distribución y calendario"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 w-full">
          <button
            type="button"
            onClick={() => shiftMonth(-1)}
            className="px-2.5 py-1.5 rounded-lg bg-[#0F172A] border border-white/[0.08] text-slate-300 text-xs font-bold active:scale-95 shrink-0"
            title="Mes anterior"
          >
            ◀
          </button>
          <select
            value={currentMonth}
            onChange={(e: ChangeEvent<HTMLSelectElement>) => setCurrentMonth(e.target.value)}
            className="flex-1 min-w-0 bg-[#0F172A] border border-white/[0.08] text-xs font-bold rounded-xl px-2.5 py-1.5 text-slate-200 text-center focus:outline-none focus:border-emerald-500/60"
          >
            {getMonthOptions(currentMonth).map((mVal) => (
              <option key={mVal} value={mVal}>
                {formatMonthLabelEs(mVal)}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => shiftMonth(1)}
            className="px-2.5 py-1.5 rounded-lg bg-[#0F172A] border border-white/[0.08] text-slate-300 text-xs font-bold active:scale-95 shrink-0"
            title="Mes siguiente"
          >
            ▶
          </button>
          <button
            type="button"
            onClick={() => loadData(currentMonth, true)}
            disabled={loading}
            className="p-1.5 rounded-xl bg-[#0F172A] border border-white/[0.08] text-slate-400 hover:text-emerald-400 active:scale-95 disabled:opacity-50 transition-all shadow-sm shrink-0"
            title={isServerOnline ? "Recargar métricas" : "Reconectar y recargar"}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-emerald-400" : ""}`} />
          </button>
        </div>
      </div>

      {!isServerOnline && (
        <div className="p-2.5 bg-amber-500/10 border border-amber-500/25 text-amber-300 rounded-xl text-[11px] flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-400" />
            <span className="truncate">Modo Offline: métricas locales ({currentMonth})</span>
          </div>
          <button
            type="button"
            onClick={() => loadData(currentMonth, true)}
            className="text-[11px] font-bold text-amber-300 underline shrink-0"
          >
            Reconectar
          </button>
        </div>
      )}

      {errorMessage && (
        <div className="p-3 bg-rose-500/10 border border-rose-500/20 text-rose-300 rounded-2xl text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
          <span className="leading-tight">{errorMessage}</span>
        </div>
      )}

      {loading && !effectiveSummary && (
        <div className="py-14 flex flex-col items-center justify-center gap-2 text-slate-500 text-xs">
          <RefreshCw className="w-6 h-6 animate-spin text-emerald-400" />
          <span className="font-medium">Calculando métricas del mes...</span>
        </div>
      )}

      {effectiveSummary && (
        <>
          {/* Acceso rápido a 💼 Nómina y Fijos (Spec 023) — altura equiparada a tarjetas de balance */}
          <button
            type="button"
            onClick={() => onOpenFixedCommitments(currentMonth, formatMonthLabelEs(currentMonth))}
            className="w-full min-h-[84px] bg-[#0F172A] hover:bg-[#141E33] border border-white/[0.08] rounded-2xl p-3.5 flex items-center justify-between gap-3 active:scale-[0.99] transition-all shadow-sm"
          >
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-10 h-10 rounded-xl bg-sky-500/10 text-sky-400 border border-sky-500/20 flex items-center justify-center shrink-0">
                <Briefcase className="w-5 h-5" />
              </div>
              <div className="text-left min-w-0 flex flex-col justify-center">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-sky-400/90">
                  Compromisos del Ciclo
                </span>
                <div className="text-sm font-black text-slate-100 truncate mt-0.5">
                  Nómina y Gastos Fijos
                </div>
                <div className="text-[11px] text-slate-400 truncate mt-0.5">
                  {(() => {
                    const count = (effectiveSummary.fixed_commitments || []).length;
                    if (count === 0) return "Configura tu nómina y pagos fijos mensuales";
                    return `${count} partida${count === 1 ? "" : "s"} en ${formatMonthLabelEs(currentMonth)} · Ver o ajustar`;
                  })()}
                </div>
              </div>
            </div>
            <ChevronRight className="w-5 h-5 text-slate-400 shrink-0" />
          </button>

          {/* Tarjeta siempre visible de 🧭 Pautas y Cierre de Ciclo (Spec 024 — Opción 1A) */}
          {(() => {
            const gBadge = effectiveSummary.guidelines_badge;
            const isSweepReady = Boolean(gBadge?.is_sweep_ready);
            const hasAppliedSweep = Boolean(gBadge?.has_applied_sweep);
            const sev = gBadge?.status_severity || "info";
            const actionableCount = gBadge?.actionable_guidelines_count || 0;

            let cardBorder = "border-white/[0.08]";
            let iconBox = "bg-indigo-500/10 text-indigo-400 border-indigo-500/20";
            let eyebrowText = "text-indigo-400/90";
            let eyebrow = "Pautas y Cierre de Ciclo";
            let title = "Pautas 50/30/20 y Barrido";
            let subtitle = "Consulta el diagnóstico y cierre del ciclo";

            if (gBadge?.is_empty_month) {
              subtitle = "Sin movimientos ni fijos en este ciclo";
            } else if (isSweepReady) {
              cardBorder = "border-emerald-500/40 shadow-[0_0_12px_rgba(16,185,129,0.12)]";
              iconBox = "bg-emerald-500/15 text-emerald-300 border-emerald-500/35";
              eyebrowText = "text-emerald-400";
              eyebrow = "🧹 Cierre de Ciclo Activo";
              title = "Barrido disponible";
              subtitle = `${formatEuro(gBadge?.unassigned_amount || 0)} sin asignar listos para tus huchas`;
            } else if (actionableCount > 0 && sev === "alert") {
              cardBorder = "border-rose-500/35";
              iconBox = "bg-rose-500/15 text-rose-300 border-rose-500/30";
              eyebrowText = "text-rose-400";
              eyebrow = "🚨 Desviación Detectada";
              title = `${actionableCount} pauta${actionableCount === 1 ? "" : "s"} recomendada${actionableCount === 1 ? "" : "s"}`;
              subtitle = "Ver opciones de compensación y ajuste";
            } else if (actionableCount > 0 && sev === "warning") {
              cardBorder = "border-amber-500/35";
              iconBox = "bg-amber-500/15 text-amber-300 border-amber-500/30";
              eyebrowText = "text-amber-400";
              eyebrow = "⚠️ Atención en el Ciclo";
              title = `${actionableCount} pauta${actionableCount === 1 ? "" : "s"} activa${actionableCount === 1 ? "" : "s"}`;
              subtitle =
                gBadge?.primary_delta_amount && gBadge.primary_delta_amount > 0
                  ? `Diferencia de ${formatEuro(gBadge.primary_delta_amount)} · Ver opciones`
                  : "Revisa las recomendaciones 50/30/20";
            } else if (actionableCount > 0) {
              cardBorder = "border-indigo-500/35";
              iconBox = "bg-indigo-500/15 text-indigo-300 border-indigo-500/30";
              eyebrowText = "text-indigo-400";
              eyebrow = "💡 Excedente Operable";
              title = `${actionableCount} estrategia${actionableCount === 1 ? "" : "s"} disponible${actionableCount === 1 ? "" : "s"}`;
              subtitle =
                gBadge?.primary_delta_amount && gBadge.primary_delta_amount > 0
                  ? `+${formatEuro(gBadge.primary_delta_amount)} disponibles para FIRE / Sinking / 80-20`
                  : "Optimiza tu excedente del ciclo";
            } else if (hasAppliedSweep) {
              cardBorder = "border-emerald-500/25";
              iconBox = "bg-emerald-500/10 text-emerald-400 border-emerald-500/25";
              eyebrowText = "text-emerald-400/90";
              eyebrow = "✅ Cierre Completado";
              title = "Barrido ejecutado";
              subtitle = `${formatEuro(gBadge?.applied_sweep_amount || 0)} transferidos · Ver o deshacer`;
            } else if (gBadge && !gBadge.is_sweep_allowed && gBadge.sweep_window_start_date) {
              const daysTxt =
                gBadge.days_until_sweep_window === 1
                  ? "mañana"
                  : `en ${gBadge.days_until_sweep_window} días`;
              subtitle = `En orden · Barrido desde ${formatDateDisplay(gBadge.sweep_window_start_date)} (${daysTxt})`;
            } else if (gBadge) {
              subtitle = "Cumplimiento 50/30/20 en orden · Ver detalle";
            }

            return (
              <button
                type="button"
                onClick={() => onOpenGuidelines(currentMonth, formatMonthLabelEs(currentMonth))}
                className={`w-full min-h-[80px] bg-[#0F172A] hover:bg-[#141E33] border ${cardBorder} rounded-2xl p-3.5 flex items-center justify-between gap-3 active:scale-[0.99] transition-all shadow-sm`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${iconBox}`}>
                    <Compass className="w-5 h-5" />
                  </div>
                  <div className="text-left min-w-0 flex flex-col justify-center">
                    <span className={`text-[9.5px] font-bold uppercase tracking-wider ${eyebrowText}`}>
                      {eyebrow}
                    </span>
                    <div className="text-sm font-black text-slate-100 truncate mt-0.5">
                      {title}
                    </div>
                    <div className="text-[11px] text-slate-400 truncate mt-0.5">
                      {subtitle}
                    </div>
                  </div>
                </div>
                <ChevronRight className="w-5 h-5 text-slate-400 shrink-0" />
              </button>
            );
          })()}

          {/* 2. Tarjetas Gemelas de Balance Financiero */}
          <div className="grid grid-cols-2 gap-2">
            <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col justify-between shadow-sm">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Gastado Total</span>
              <span className="text-xl font-black text-rose-400 mt-1 font-mono tracking-tight">
                {formatEuro(effectiveSummary.total_spent)}
              </span>
              <span className="text-[10px] text-slate-500 font-medium mt-1 truncate">
                Ingresos: {formatEuro(effectiveSummary.total_income)}
              </span>
            </div>

            <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col justify-between shadow-sm">
              <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">Disponible</span>
              <span
                className={`text-xl font-black mt-1 font-mono tracking-tight ${
                  effectiveSummary.remaining_budget >= 0 ? "text-emerald-400" : "text-amber-400"
                }`}
              >
                {formatEuro(effectiveSummary.remaining_budget)}
              </span>
              <span className="text-[10px] text-slate-500 font-medium mt-1">
                {effectiveSummary.remaining_budget >= 0 ? "✓ Margen positivo" : "⚠️ Presupuesto excedido"}
              </span>
            </div>
          </div>

          {/* 3. Bloque Regla 50/30/20 (Conservado por Opción 1B encima del Donut) */}
          <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3 shadow-sm">
            <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
              <div className="flex items-center gap-1.5">
                <TrendingUp className="w-4 h-4 text-emerald-400" />
                <span className="text-xs font-black text-slate-200">Presupuesto 50 / 30 / 20</span>
              </div>
              <span className="text-[10px] font-semibold text-emerald-400/90 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">
                Objetivo Saludable
              </span>
            </div>

            {/* Necesidades 50% */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-1.5">
                  <span className="text-sm">🛒</span>
                  <span className="font-bold text-slate-200 text-[11.5px]">Necesidades (50%)</span>
                </div>
                <span className="text-slate-300 font-mono text-[11px] font-semibold">
                  {formatEuro(effectiveSummary.needs.spent)} <span className="text-slate-600 font-normal">/</span> {formatEuro(effectiveSummary.needs.budget)}
                </span>
              </div>
              <div className="w-full bg-[#070B12] h-2 rounded-full overflow-hidden border border-white/[0.06]">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    effectiveSummary.needs.progress_percentage > 100
                      ? "bg-rose-500"
                      : "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.4)]"
                  }`}
                  style={{ width: `${Math.min(effectiveSummary.needs.progress_percentage, 100)}%` }}
                />
              </div>
              <div className="flex justify-between text-[10px] text-slate-400 font-medium">
                <span>{effectiveSummary.needs.progress_percentage.toFixed(0)}% consumido</span>
                <span>Restante: {formatEuro(effectiveSummary.needs.remaining)}</span>
              </div>
            </div>

            {/* Deseos 30% */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-1.5">
                  <span className="text-sm">☕</span>
                  <span className="font-bold text-slate-200 text-[11.5px]">Deseos (30%)</span>
                </div>
                <span className="text-slate-300 font-mono text-[11px] font-semibold">
                  {formatEuro(effectiveSummary.wants.spent)} <span className="text-slate-600 font-normal">/</span> {formatEuro(effectiveSummary.wants.budget)}
                </span>
              </div>
              <div className="w-full bg-[#070B12] h-2 rounded-full overflow-hidden border border-white/[0.06]">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    effectiveSummary.wants.progress_percentage >= 100
                      ? "bg-rose-500 shadow-[0_0_8px_rgba(244,63,94,0.4)]"
                      : "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.4)]"
                  }`}
                  style={{ width: `${Math.min(effectiveSummary.wants.progress_percentage, 100)}%` }}
                />
              </div>
              <div className="flex justify-between text-[10px] text-slate-400 font-medium">
                <span>{effectiveSummary.wants.progress_percentage.toFixed(0)}% consumido</span>
                <span>Restante: {formatEuro(effectiveSummary.wants.remaining)}</span>
              </div>
            </div>

            {/* Ahorro 20% */}
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-1.5">
                  <span className="text-sm">📈</span>
                  <span className="font-bold text-slate-200 text-[11.5px]">Ahorro e Inversión (20%)</span>
                </div>
                <span className="text-slate-300 font-mono text-[11px] font-semibold">
                  {formatEuro(effectiveSummary.savings.spent)} <span className="text-slate-600 font-normal">/</span> {formatEuro(effectiveSummary.savings.budget)}
                </span>
              </div>
              <div className="w-full bg-[#070B12] h-2 rounded-full overflow-hidden border border-white/[0.06]">
                <div
                  className="h-full bg-indigo-400 rounded-full transition-all duration-500 shadow-[0_0_8px_rgba(129,140,248,0.4)]"
                  style={{ width: `${Math.min(effectiveSummary.savings.progress_percentage, 100)}%` }}
                />
              </div>
              <div className="flex justify-between text-[10px] text-slate-400 font-medium">
                <span>{effectiveSummary.savings.progress_percentage.toFixed(0)}% alcanzado</span>
                <span>Meta mensual: {formatEuro(effectiveSummary.savings.budget)}</span>
              </div>
            </div>
          </div>

          {/* 4. Gráfico Circular Interactivo (Donut SVG) */}
          {donutData && (
            <MonthlyDonutChart
              data={donutData}
              onOpenBlockDetail={(block) => setDetailBlock(block)}
            />
          )}

          {/* 5. Calendario Mensual Global (con conmutador opcional 📌 Fijos) */}
          <MonthlyCalendar
            title="Calendario Mensual Global"
            weeks={globalCalendarWeeks}
            fixedBudgetNoticeAmount={totalFixedBudget}
            fixedCommitments={effectiveSummary.fixed_commitments || []}
            showFixedReminders={showFixedOnCalendar}
            onToggleFixedReminders={handleToggleFixedOnCalendar}
            onOpenFixedCommitments={() =>
              onOpenFixedCommitments(currentMonth, formatMonthLabelEs(currentMonth))
            }
            selectedDate={selectedDayCell?.isoDate || null}
            onSelectDay={(cell) => setSelectedDayCell(cell)}
          />

          {/* 6. Tarjeta Acorazada del Fondo de Emergencia (Salvaguarda Constitucional) */}
          <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-2.5 shadow-sm mb-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div
                  className={`p-1.5 rounded-xl border ${
                    effectiveSummary.emergency_fund.is_funded
                      ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                      : "bg-amber-500/10 text-amber-400 border-amber-500/20"
                  }`}
                >
                  <ShieldCheck className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-xs font-black text-slate-100">Fondo de Seguridad</div>
                  <div className="text-[10px] text-slate-400 font-medium">Reserva patrimonial blindada</div>
                </div>
              </div>

              <span
                className={`text-[10.5px] font-extrabold px-2.5 py-0.5 rounded-full border ${
                  effectiveSummary.emergency_fund.is_funded
                    ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                    : "bg-amber-500/10 text-amber-400 border-amber-500/30"
                }`}
              >
                {effectiveSummary.emergency_fund.months_covered.toFixed(1)} meses
              </span>
            </div>

            <div className="flex items-baseline justify-between pt-1">
              <span className="text-base font-black text-slate-100 font-mono tracking-tight">
                {formatEuro(effectiveSummary.emergency_fund.current_amount)}
              </span>
              <span className="text-[11px] text-slate-400 font-medium">
                Meta (3 meses): {formatEuro(effectiveSummary.emergency_fund.target_amount)}
              </span>
            </div>

            <div className="w-full bg-[#070B12] h-1.5 rounded-full overflow-hidden border border-white/[0.06]">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  effectiveSummary.emergency_fund.is_funded
                    ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.4)]"
                    : "bg-amber-400 shadow-[0_0_8px_rgba(251,191,36,0.4)]"
                }`}
                style={{
                  width: `${Math.min(
                    effectiveSummary.emergency_fund.target_amount > 0
                      ? (effectiveSummary.emergency_fund.current_amount / effectiveSummary.emergency_fund.target_amount) * 100
                      : 0,
                    100
                  )}%`,
                }}
              />
            </div>
          </div>

          {/* Popover de movimientos del día (Calendario Global) */}
          <DayTransactionsSheet
            dayCell={selectedDayCell}
            subcategories={subcategories}
            fixedItems={
              showFixedOnCalendar && selectedDayCell
                ? (effectiveSummary.fixed_commitments || []).filter(
                    (fc) => fc.due_date === selectedDayCell.isoDate && fc.amount > 0
                  )
                : []
            }
            onClose={() => setSelectedDayCell(null)}
          />

          {/* Modal de detalle multi-pantalla con swipe por categoría */}
          {detailBlock && (
            <CategoryDetailModal
              block={detailBlock}
              monthStr={currentMonth}
              monthLabel={formatMonthLabelEs(currentMonth)}
              cycleRange={activeCycleRange}
              summary={effectiveSummary}
              prevSummary={prevSummary}
              monthTransactions={monthTransactions}
              subcategories={subcategories}
              showFixedReminders={showFixedOnCalendar}
              onToggleFixedReminders={handleToggleFixedOnCalendar}
              onOpenFixedCommitments={() => {
                setDetailBlock(null);
                onOpenFixedCommitments(currentMonth, formatMonthLabelEs(currentMonth));
              }}
              onClose={() => setDetailBlock(null)}
            />
          )}
        </>
      )}
    </div>
  );
};
