import { useState } from "react";
import { ChevronRight, PieChart } from "lucide-react";
import { ExpenseBudgetBlock } from "../utils/categories";
import { formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import { DonutChartData, DonutSegment, DonutSegmentKey } from "../utils/monthlyAnalytics";

interface MonthlyDonutChartProps {
  data: DonutChartData;
  onOpenBlockDetail: (block: ExpenseBudgetBlock) => void;
}

const SIZE = 188;
const CENTER = SIZE / 2;
const RADIUS = 68;
const STROKE = 24;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export const MonthlyDonutChart = ({ data, onOpenBlockDetail }: MonthlyDonutChartProps) => {
  usePrivacyMode();
  const [selectedKey, setSelectedKey] = useState<DonutSegmentKey | null>(null);

  const activeSegment: DonutSegment | null =
    selectedKey && data.segments.some((s) => s.key === selectedKey)
      ? data.segments.find((s) => s.key === selectedKey) || null
      : null;

  const nonZeroSegments = data.segments.filter((s) => s.amount > 0);

  let cumulativeOffset = 0;

  return (
    <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3 shadow-sm">
      <div className="flex items-center justify-between pb-2 border-b border-white/[0.06]">
        <div className="flex items-center gap-1.5">
          <PieChart className="w-4 h-4 text-emerald-400" />
          <span className="text-xs font-black text-slate-200">Distribución Real del Mes</span>
        </div>
        <span className="text-[10px] text-slate-400 font-medium">Toca un sector</span>
      </div>

      {data.mode === "EMPTY" ? (
        <div className="py-8 flex flex-col items-center justify-center gap-1.5 text-center">
          <svg width={132} height={132} viewBox={`0 0 ${SIZE} ${SIZE}`} className="opacity-40">
            <circle
              cx={CENTER}
              cy={CENTER}
              r={RADIUS}
              fill="none"
              stroke="#1E293B"
              strokeWidth={STROKE}
            />
          </svg>
          <span className="text-xs font-bold text-slate-300 mt-1">Sin movimientos en este mes</span>
          <span className="text-[10.5px] text-slate-500">
            Registra un ingreso o gasto para ver el gráfico.
          </span>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-center relative">
            <svg
              width={SIZE}
              height={SIZE}
              viewBox={`0 0 ${SIZE} ${SIZE}`}
              className="overflow-visible select-none"
              role="img"
              aria-label="Gráfico circular de distribución mensual"
            >
              {/* Fondo del anillo */}
              <circle
                cx={CENTER}
                cy={CENTER}
                r={RADIUS}
                fill="none"
                stroke="#0B1120"
                strokeWidth={STROKE}
              />

              {/* Segmentos interactivos */}
              {nonZeroSegments.map((seg) => {
                const ratio = data.ringBase > 0 ? seg.amount / data.ringBase : 0;
                const dashLength = Math.max(0, ratio * CIRCUMFERENCE);
                const dashOffset = -cumulativeOffset;
                cumulativeOffset += dashLength;
                const isSelected = activeSegment?.key === seg.key;
                const isDimmed = activeSegment !== null && !isSelected;

                return (
                  <circle
                    key={seg.key}
                    cx={CENTER}
                    cy={CENTER}
                    r={RADIUS}
                    fill="none"
                    stroke={seg.color}
                    strokeWidth={isSelected ? STROKE + 5 : STROKE}
                    strokeDasharray={`${dashLength} ${CIRCUMFERENCE}`}
                    strokeDashoffset={dashOffset}
                    transform={`rotate(-90 ${CENTER} ${CENTER})`}
                    className="transition-all duration-300 cursor-pointer"
                    style={{
                      opacity: isDimmed ? 0.35 : 1,
                      filter: isSelected ? `drop-shadow(0 0 6px ${seg.color}88)` : "none",
                    }}
                    aria-label={`${seg.shortLabel}: ${formatEuro(seg.amount)} (${seg.percentage.toFixed(1)}%)`}
                    onClick={() =>
                      setSelectedKey((prev) => (prev === seg.key ? null : seg.key))
                    }
                  />
                );
              })}
            </svg>

            {/* Lectura central dinámica */}
            <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-6">
              {activeSegment ? (
                <>
                  <span className={`text-[10px] font-extrabold uppercase tracking-wider ${activeSegment.textClass}`}>
                    {activeSegment.shortLabel}
                  </span>
                  <span className="text-[15px] font-black text-slate-100 font-mono leading-tight mt-0.5">
                    {formatEuro(activeSegment.amount)}
                  </span>
                  <span className="text-[10px] text-slate-400 font-semibold mt-0.5">
                    {data.totalIncome > 0
                      ? `${activeSegment.incomePercentage.toFixed(1)}% ingresos`
                      : `${activeSegment.percentage.toFixed(1)}% gasto`}
                  </span>
                </>
              ) : data.mode === "DEFICIT" ? (
                <>
                  <span className="text-[9.5px] font-extrabold uppercase tracking-wider text-rose-400">
                    Déficit
                  </span>
                  <span className="text-[15px] font-black text-rose-400 font-mono leading-tight mt-0.5">
                    -{formatEuro(data.deficitAmount)}
                  </span>
                  <span className="text-[9.5px] text-slate-400 mt-0.5">
                    Gasto {">"} Ingresos
                  </span>
                </>
              ) : data.mode === "NO_INCOME" ? (
                <>
                  <span className="text-[9.5px] font-extrabold uppercase tracking-wider text-amber-400">
                    Sin ingresos aún
                  </span>
                  <span className="text-[15px] font-black text-slate-100 font-mono leading-tight mt-0.5">
                    {formatEuro(data.totalSpent)}
                  </span>
                  <span className="text-[9.5px] text-slate-400 mt-0.5">
                    gasto acumulado
                  </span>
                </>
              ) : (
                <>
                  <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                    Ingresos Reales
                  </span>
                  <span className="text-[15px] font-black text-slate-100 font-mono leading-tight mt-0.5">
                    {formatEuro(data.totalIncome)}
                  </span>
                  <span className="text-[9.5px] text-emerald-400 font-semibold mt-0.5">
                    {data.unassignedAmount > 0
                      ? `${formatEuro(data.unassignedAmount)} libre`
                      : "100% asignado"}
                  </span>
                </>
              )}
            </div>
          </div>

          {/* Leyenda táctil en rejilla */}
          <div className="grid grid-cols-2 gap-1.5">
            {data.segments.map((seg) => {
              const isSelected = activeSegment?.key === seg.key;
              return (
                <button
                  key={seg.key}
                  type="button"
                  onClick={() =>
                    setSelectedKey((prev) => (prev === seg.key ? null : seg.key))
                  }
                  className={`flex items-center justify-between gap-1.5 px-2.5 py-2 rounded-xl border text-left transition-all active:scale-95 ${
                    isSelected
                      ? `${seg.bgSoftClass} ${seg.borderClass}`
                      : "bg-[#070B12]/70 border-white/[0.06] hover:border-white/[0.14]"
                  }`}
                >
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: seg.color }}
                    />
                    <span className="text-[10.5px] font-bold text-slate-200 truncate">
                      {seg.shortLabel}
                    </span>
                  </div>
                  <span className="text-[10px] font-mono font-bold text-slate-300 shrink-0">
                    {data.totalIncome > 0
                      ? `${seg.incomePercentage.toFixed(0)}%`
                      : `${seg.percentage.toFixed(0)}%`}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Tarjeta contextual del sector seleccionado */}
          {activeSegment && (
            <div
              className={`rounded-2xl p-3 border flex flex-col gap-2 transition-all ${activeSegment.bgSoftClass} ${activeSegment.borderClass}`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className={`text-xs font-black ${activeSegment.textClass}`}>
                    {activeSegment.label}
                  </div>
                  <div className="text-[10.5px] text-slate-300 mt-0.5 font-medium">
                    {activeSegment.key === "UNASSIGNED"
                      ? `${activeSegment.incomePercentage.toFixed(1)}% de tus ingresos netos`
                      : data.totalIncome > 0
                      ? `${activeSegment.incomePercentage.toFixed(1)}% real vs ${activeSegment.targetPercentage}% objetivo`
                      : `${activeSegment.percentage.toFixed(1)}% del gasto total`}
                  </div>
                </div>
                <span className="text-base font-black font-mono text-slate-100 shrink-0">
                  {formatEuro(activeSegment.amount)}
                </span>
              </div>

              {activeSegment.key === "UNASSIGNED" ? (
                <p className="text-[10.5px] text-slate-300/90 leading-snug">
                  💡 Disponible para ahorro o pautas en PC.
                </p>
              ) : (
                <button
                  type="button"
                  onClick={() => onOpenBlockDetail(activeSegment.key as ExpenseBudgetBlock)}
                  className="w-full py-2 px-3 rounded-xl bg-slate-950/60 hover:bg-slate-950/80 border border-white/[0.1] text-xs font-bold text-slate-100 flex items-center justify-center gap-1.5 active:scale-[0.98] transition-all"
                >
                  <span>Ver detalle</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
};
