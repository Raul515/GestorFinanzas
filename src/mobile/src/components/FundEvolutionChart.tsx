import { useEffect, useMemo, useState } from "react";
import { PersonalFundItem, PersonalFundLedgerEvent } from "../types";
import { buildFundEvolutionSeries, FundRangeKey } from "../utils/fundAnalytics";
import { formatCompactDateAxisEs } from "../utils/financialCycle";
import { formatCompactEuro, formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface FundEvolutionChartProps {
  fund: PersonalFundItem;
  ledgerEvents: PersonalFundLedgerEvent[];
}

const RANGES: Array<{ key: FundRangeKey; label: string }> = [
  { key: "3M", label: "3M" },
  { key: "6M", label: "6M" },
  { key: "1A", label: "1A" },
  { key: "ALL", label: "Todo" },
];

const WIDTH = 320;
const HEIGHT = 184;
const PAD_LEFT = 44;
const PAD_RIGHT = 12;
const PAD_TOP = 18;
const PAD_BOTTOM = 26;

export const FundEvolutionChart = ({ fund, ledgerEvents }: FundEvolutionChartProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const [range, setRange] = useState<FundRangeKey>("1A");

  const evolution = useMemo(
    () => buildFundEvolutionSeries(fund, ledgerEvents, range),
    [fund, ledgerEvents, range]
  );

  const [activeIndex, setActiveIndex] = useState<number | null>(
    evolution.points.length > 0 ? evolution.points.length - 1 : null
  );

  useEffect(() => {
    setActiveIndex(evolution.points.length > 0 ? evolution.points.length - 1 : null);
  }, [range, evolution.points.length, fund.subcategory_id]);

  const isSavings = fund.category_block === "SAVINGS";
  const accentHex = isSavings ? "#38BDF8" : "#F59E0B";
  const accentTextClass = isSavings ? "text-sky-400" : "text-amber-400";
  const accentSoftBg = isSavings ? "bg-sky-500/15" : "bg-amber-500/15";
  const accentBorder = isSavings ? "border-sky-500/40" : "border-amber-500/40";

  const targetAmount = fund.target_amount && fund.target_amount > 0 ? fund.target_amount : 0;
  const points = evolution.points;
  const chartW = WIDTH - PAD_LEFT - PAD_RIGHT;
  const chartH = HEIGHT - PAD_TOP - PAD_BOTTOM;

  const rawMax = Math.max(
    ...points.map((p) => p.balanceAfter),
    targetAmount,
    10
  );
  const maxVal = Math.ceil(rawMax * 1.12);

  const getX = (idx: number) =>
    points.length <= 1
      ? PAD_LEFT + chartW / 2
      : PAD_LEFT + (idx / (points.length - 1)) * chartW;
  const getY = (val: number) => PAD_TOP + chartH - (Math.max(0, val) / maxVal) * chartH;

  const linePath = points
    .map((p, i) => `${i === 0 ? "M" : "L"} ${getX(i).toFixed(1)} ${getY(p.balanceAfter).toFixed(1)}`)
    .join(" ");

  const areaPath =
    points.length > 0
      ? `${linePath} L ${getX(points.length - 1).toFixed(1)} ${(PAD_TOP + chartH).toFixed(1)} L ${getX(0).toFixed(1)} ${(PAD_TOP + chartH).toFixed(1)} Z`
      : "";

  const activePoint =
    activeIndex !== null && points[activeIndex] ? points[activeIndex] : points[points.length - 1] || null;

  const formatAxisDate = (isoDate: string): string => {
    if (range === "ALL" && points.length >= 2) {
      const startYear = points[0].isoDate.slice(0, 4);
      const endYear = points[points.length - 1].isoDate.slice(0, 4);
      if (startYear !== endYear) {
        const [, mm, ] = isoDate.split("-");
        return `${mm}/${isoDate.slice(2, 4)}`;
      }
    }
    return formatCompactDateAxisEs(isoDate);
  };

  return (
    <div className="flex flex-col gap-2.5">
      <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3 shadow-sm">
        {/* Cabecera + Píldoras de Rango (3M | 6M | 1A | Todo) */}
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-black text-slate-200">Evolución del Saldo</span>
          <div className="flex p-0.5 rounded-xl bg-[#070B12] border border-white/[0.08]">
            {RANGES.map((r) => {
              const active = range === r.key;
              return (
                <button
                  key={r.key}
                  type="button"
                  onClick={() => setRange(r.key)}
                  className={`px-2 py-1 rounded-lg text-[10px] font-bold transition-all ${
                    active
                      ? `${accentSoftBg} ${accentTextClass} border ${accentBorder}`
                      : "text-slate-400 border border-transparent"
                  }`}
                >
                  {r.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Tooltip del punto seleccionado */}
        {activePoint && (
          <div className="flex items-center justify-between px-3 py-2 rounded-xl bg-[#070B12] border border-white/[0.07]">
            <div className="flex flex-col">
              <span className="text-[10.5px] text-slate-300 font-bold">
                {formatDateDisplay(activePoint.isoDate)}
              </span>
              <span className="text-[9.5px] text-slate-500">
                {activePoint.dayDelta !== 0
                  ? `Variación día: ${activePoint.dayDelta > 0 ? "+" : "-"}${formatEuro(Math.abs(activePoint.dayDelta))}`
                  : "Saldo acumulado en esta fecha"}
              </span>
            </div>
            <span className={`text-sm font-black font-mono ${accentTextClass}`}>
              {formatEuro(activePoint.balanceAfter)}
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

            {/* Línea horizontal punteada de Meta (si targetAmount > 0) */}
            {targetAmount > 0 && (
              <g>
                <line
                  x1={PAD_LEFT}
                  x2={WIDTH - PAD_RIGHT}
                  y1={getY(targetAmount)}
                  y2={getY(targetAmount)}
                  stroke="#34D399"
                  strokeWidth={1.3}
                  strokeDasharray="4 4"
                />
                <text
                  x={WIDTH - PAD_RIGHT}
                  y={Math.max(PAD_TOP - 4, getY(targetAmount) - 4)}
                  textAnchor="end"
                  className="fill-emerald-300 text-[8.5px] font-bold"
                >
                  Meta: {formatEuro(targetAmount)}
                </text>
              </g>
            )}

            {/* Área sombreada */}
            {areaPath && <path d={areaPath} fill={accentHex} fillOpacity={0.14} />}

            {/* Curva principal */}
            {linePath && (
              <path
                d={linePath}
                fill="none"
                stroke={accentHex}
                strokeWidth={2.4}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            )}

            {/* Áreas táctiles y marcadores */}
            {points.map((p, i) => {
              const x = getX(i);
              const y = getY(p.balanceAfter);
              const isSelected = i === activeIndex;
              const sliceW = points.length > 1 ? chartW / (points.length - 1) : chartW;

              return (
                <g key={`${p.isoDate}-${i}`}>
                  {(isSelected || !p.isBoundary) && (
                    <circle
                      cx={x}
                      cy={y}
                      r={isSelected ? 4.5 : 2.3}
                      fill={accentHex}
                      stroke="#0F172A"
                      strokeWidth={1.5}
                    />
                  )}
                  <rect
                    x={x - sliceW / 2}
                    y={PAD_TOP}
                    width={Math.max(sliceW, 12)}
                    height={chartH + 8}
                    fill="transparent"
                    className="cursor-pointer"
                    onClick={() => setActiveIndex(i)}
                  />
                </g>
              );
            })}

            {/* Eje X: inicio, mitad, fin */}
            {points.length > 0 &&
              Array.from(new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])).map(
                (idx) => (
                  <text
                    key={idx}
                    x={getX(idx)}
                    y={HEIGHT - 6}
                    textAnchor={idx === 0 ? "start" : idx === points.length - 1 ? "end" : "middle"}
                    className="fill-slate-400 text-[9px] font-mono"
                  >
                    {formatAxisDate(points[idx].isoDate)}
                  </text>
                )
              )}
          </svg>
        </div>
      </div>

      {/* Tarjetas de síntesis del periodo */}
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
          <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
            Variación ({range === "ALL" ? "Total" : range})
          </span>
          <div
            className={`text-base font-black font-mono mt-0.5 ${
              evolution.periodDelta >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {evolution.periodDelta > 0 ? "+" : evolution.periodDelta < 0 ? "-" : ""}
            {formatEuro(Math.abs(evolution.periodDelta))}
          </div>
        </div>

        <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
          <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
            {targetAmount > 0 ? "Meta Objetivo" : "Máximo Periodo"}
          </span>
          <div className="text-base font-black font-mono text-slate-100 mt-0.5">
            {formatEuro(targetAmount > 0 ? targetAmount : evolution.periodMaxBalance)}
          </div>
        </div>
      </div>
    </div>
  );
};
