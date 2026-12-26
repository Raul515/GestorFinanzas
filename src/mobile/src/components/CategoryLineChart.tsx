import { useState } from "react";
import { ANALYTICS_BLOCK_COLORS, EvolutionPoint } from "../utils/monthlyAnalytics";
import { ExpenseBudgetBlock } from "../utils/categories";
import { formatCompactDateAxisEs } from "../utils/financialCycle";
import { formatCompactEuro, formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface CategoryLineChartProps {
  block: ExpenseBudgetBlock;
  series: EvolutionPoint[];
  targetAmount: number;
  fixedBudget: number;
  useDateAxisLabels?: boolean;
}

const WIDTH = 320;
const HEIGHT = 180;
const PAD_LEFT = 42;
const PAD_RIGHT = 12;
const PAD_TOP = 16;
const PAD_BOTTOM = 26;

export const CategoryLineChart = ({
  block,
  series,
  targetAmount,
  fixedBudget,
  useDateAxisLabels = false,
}: CategoryLineChartProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const [mode, setMode] = useState<"CUMULATIVE" | "DAILY">("CUMULATIVE");
  const [activeIndex, setActiveIndex] = useState<number | null>(
    series.length > 0 ? series.length - 1 : null
  );

  const meta = ANALYTICS_BLOCK_COLORS[block];
  const chartW = WIDTH - PAD_LEFT - PAD_RIGHT;
  const chartH = HEIGHT - PAD_TOP - PAD_BOTTOM;

  const values = series.map((p) =>
    mode === "CUMULATIVE" ? p.cumulativeAmount : p.dailyAmount
  );
  const rawMax = Math.max(
    ...values,
    mode === "CUMULATIVE" ? targetAmount : 0,
    10
  );
  const maxVal = Math.ceil(rawMax * 1.12);

  const getX = (idx: number) =>
    series.length <= 1
      ? PAD_LEFT + chartW / 2
      : PAD_LEFT + (idx / (series.length - 1)) * chartW;
  const getY = (val: number) => PAD_TOP + chartH - (Math.max(0, val) / maxVal) * chartH;

  const linePath = series
    .map((p, i) => {
      const val = mode === "CUMULATIVE" ? p.cumulativeAmount : p.dailyAmount;
      return `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(val).toFixed(1)}`;
    })
    .join(" ");

  const areaPath =
    series.length > 0
      ? `${linePath} L ${getX(series.length - 1).toFixed(1)} ${(PAD_TOP + chartH).toFixed(1)} L ${getX(0).toFixed(1)} ${(PAD_TOP + chartH).toFixed(1)} Z`
      : "";

  const activePoint =
    activeIndex !== null && series[activeIndex] ? series[activeIndex] : null;
  const activeValue = activePoint
    ? mode === "CUMULATIVE"
      ? activePoint.cumulativeAmount
      : activePoint.dailyAmount
    : 0;

  return (
    <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3 shadow-sm">
      {/* Selector Acumulado | Diario */}
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-black text-slate-200">Evolución del Mes</span>
        <div className="flex p-0.5 rounded-xl bg-[#070B12] border border-white/[0.08]">
          <button
            type="button"
            onClick={() => setMode("CUMULATIVE")}
            className={`px-2.5 py-1 rounded-lg text-[10px] font-bold transition-all ${
              mode === "CUMULATIVE"
                ? `${meta.bgSoftClass} ${meta.textClass} border ${meta.borderClass}`
                : "text-slate-400"
            }`}
          >
            Acumulado
          </button>
          <button
            type="button"
            onClick={() => setMode("DAILY")}
            className={`px-2.5 py-1 rounded-lg text-[10px] font-bold transition-all ${
              mode === "DAILY"
                ? `${meta.bgSoftClass} ${meta.textClass} border ${meta.borderClass}`
                : "text-slate-400"
            }`}
          >
            Diario
          </button>
        </div>
      </div>

      {/* Tooltip activo */}
      {activePoint && (
        <div className="flex items-center justify-between px-3 py-2 rounded-xl bg-[#070B12] border border-white/[0.07]">
          <div className="flex flex-col">
            <span className="text-[10px] text-slate-400 font-semibold">
              {formatDateDisplay(activePoint.isoDate)}
            </span>
            <span className="text-[9.5px] text-slate-500">
              {mode === "CUMULATIVE"
                ? fixedBudget > 0
                  ? `Incluye ${formatEuro(fixedBudget)} fijos`
                  : "Acumulado con transacciones"
                : "Gasto registrado ese día"}
            </span>
          </div>
          <span className={`text-sm font-black font-mono ${meta.textClass}`}>
            {formatEuro(activeValue)}
          </span>
        </div>
      )}

      {/* Gráfico SVG */}
      <div className="w-full overflow-hidden">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="w-full h-auto select-none">
          {/* Líneas guía Y */}
          {[0, 0.5, 1].map((frac) => {
            const val = maxVal * frac;
            const y = getY(val);
            return (
              <g key={frac}>
                <line
                  x1={PAD_LEFT}
                  x2={WIDTH - PAD_RIGHT}
                  y1={y}
                  y2={y}
                  stroke="#1E293B"
                  strokeWidth={1}
                />
                <text
                  x={PAD_LEFT - 5}
                  y={y + 3}
                  textAnchor="end"
                  className="fill-slate-500 text-[9px] font-mono"
                >
                  {formatCompactEuro(val, isPrivacyMode)}
                </text>
              </g>
            );
          })}

          {/* Línea horizontal punteada de objetivo (solo en modo acumulado) */}
          {mode === "CUMULATIVE" && targetAmount > 0 && (
            <g>
              <line
                x1={PAD_LEFT}
                x2={WIDTH - PAD_RIGHT}
                y1={getY(targetAmount)}
                y2={getY(targetAmount)}
                stroke="#94A3B8"
                strokeWidth={1.3}
                strokeDasharray="4 4"
              />
              <text
                x={WIDTH - PAD_RIGHT}
                y={Math.max(PAD_TOP - 4, getY(targetAmount) - 4)}
                textAnchor="end"
                className="fill-slate-300 text-[8.5px] font-bold"
              >
                Obj: {formatEuro(targetAmount)}
              </text>
            </g>
          )}

          {/* Área bajo curva */}
          {areaPath && (
            <path d={areaPath} fill={meta.hex} fillOpacity={0.14} />
          )}

          {/* Línea principal */}
          {linePath && (
            <path
              d={linePath}
              fill="none"
              stroke={meta.hex}
              strokeWidth={2.4}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {/* Áreas táctiles por día + punto activo */}
          {series.map((p, i) => {
            const x = getX(i);
            const val = mode === "CUMULATIVE" ? p.cumulativeAmount : p.dailyAmount;
            const y = getY(val);
            const isSelected = i === activeIndex;
            const sliceW = series.length > 1 ? chartW / (series.length - 1) : chartW;

            return (
              <g key={p.isoDate}>
                {(isSelected || (mode === "DAILY" && p.dailyAmount > 0)) && (
                  <circle
                    cx={x}
                    cy={y}
                    r={isSelected ? 4.5 : 2.5}
                    fill={meta.hex}
                    stroke="#0F172A"
                    strokeWidth={1.5}
                  />
                )}
                <rect
                  x={x - sliceW / 2}
                  y={PAD_TOP}
                  width={Math.max(sliceW, 10)}
                  height={chartH + 8}
                  fill="transparent"
                  className="cursor-pointer"
                  onClick={() => setActiveIndex(i)}
                />
              </g>
            );
          })}

          {/* Eje X: inicio, mitad, fin */}
          {series.length > 0 &&
            Array.from(new Set([0, Math.floor((series.length - 1) / 2), series.length - 1])).map(
              (idx) => {
                const isCrossMonth =
                  useDateAxisLabels ||
                  series[0].isoDate.slice(0, 7) !== series[series.length - 1].isoDate.slice(0, 7);
                const axisLabel = isCrossMonth
                  ? formatCompactDateAxisEs(series[idx].isoDate)
                  : `Día ${series[idx].day}`;
                return (
                  <text
                    key={idx}
                    x={getX(idx)}
                    y={HEIGHT - 6}
                    textAnchor={idx === 0 ? "start" : idx === series.length - 1 ? "end" : "middle"}
                    className="fill-slate-400 text-[9px] font-mono"
                  >
                    {axisLabel}
                  </text>
                );
              }
            )}
        </svg>
      </div>
    </div>
  );
};
