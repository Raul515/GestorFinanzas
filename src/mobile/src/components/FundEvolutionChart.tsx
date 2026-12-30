import { useEffect, useMemo, useState } from "react";
import { PersonalFundItem, PersonalFundLedgerEvent } from "../types";
import { buildFundEvolutionSeries, FundRangeKey } from "../utils/fundAnalytics";
import { formatCompactDateAxisEs } from "../utils/financialCycle";
import { formatCompactEuro, formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface FundEvolutionChartProps {
  fund: PersonalFundItem;
  ledgerEvents: PersonalFundLedgerEvent[];
  appStartDate?: string | null;
}

const RANGES: Array<{ key: FundRangeKey; label: string }> = [
  { key: "1S", label: "1S" },
  { key: "1M", label: "1M" },
  { key: "3M", label: "3M" },
  { key: "6M", label: "6M" },
  { key: "1A", label: "1A" },
  { key: "ALL", label: "Todo" },
];

const MONTHS_SHORT_ES = [
  "Ene", "Feb", "Mar", "Abr", "May", "Jun",
  "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
];

const WIDTH = 320;
const HEIGHT = 188;
const PAD_LEFT = 44;
const PAD_RIGHT = 14;
const PAD_TOP = 18;
const PAD_BOTTOM = 28;

export const FundEvolutionChart = ({
  fund,
  ledgerEvents,
  appStartDate,
}: FundEvolutionChartProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const [range, setRange] = useState<FundRangeKey>("1A");

  const evolution = useMemo(
    () => buildFundEvolutionSeries(fund, ledgerEvents, range, appStartDate),
    [fund, ledgerEvents, range, appStartDate]
  );

  const [activeIndex, setActiveIndex] = useState<number | null>(
    evolution.points.length > 0 ? evolution.points.length - 1 : null
  );

  useEffect(() => {
    setActiveIndex(evolution.points.length > 0 ? evolution.points.length - 1 : null);
  }, [range, evolution.points.length, fund.subcategory_id]);

  const isSavings = fund.category_block === "SAVINGS";
  const isWants = fund.category_block === "WANTS";
  const accentHex = isSavings ? "#38BDF8" : isWants ? "#F59E0B" : "#10B981";
  const accentTextClass = isSavings
    ? "text-sky-400"
    : isWants
    ? "text-amber-400"
    : "text-emerald-400";
  const accentSoftBg = isSavings
    ? "bg-sky-500/15"
    : isWants
    ? "bg-amber-500/15"
    : "bg-emerald-500/15";
  const accentBorder = isSavings
    ? "border-sky-500/40"
    : isWants
    ? "border-amber-500/40"
    : "border-emerald-500/40";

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

  const resolvedActiveIdx =
    activeIndex !== null && points[activeIndex] ? activeIndex : points.length - 1;
  const activePoint = points[resolvedActiveIdx] || null;

  const formatAxisLabel = (isoDate: string, idx: number, total: number): string => {
    const parts = isoDate.split("-");
    const yy = (parts[0] || "").slice(2, 4);
    const mIdx = Math.max(0, Math.min(11, Number(parts[1] || 1) - 1));
    const mShort = MONTHS_SHORT_ES[mIdx] || parts[1];

    if (range === "1A") {
      // Diferenciar año en los extremos (ej. Dic 25 .. Dic 26) y meses limpios en el centro
      return idx === 0 || idx === total - 1 ? `${mShort} ${yy}` : mShort;
    }
    if (range === "6M") {
      return mShort;
    }
    if (range === "ALL" && evolution.spanDays >= 180) {
      return idx === 0 || idx === total - 1 ? `${mShort} ${yy}` : mShort;
    }
    return formatCompactDateAxisEs(isoDate);
  };

  // Índices de etiquetas X a pintar sin solapamiento
  const visibleAxisIndices = useMemo(() => {
    const n = points.length;
    if (n <= 0) return [];
    const usesShortMonths =
      range === "6M" || range === "1A" || (range === "ALL" && evolution.spanDays >= 180);
    if (usesShortMonths || n <= 4) {
      return Array.from({ length: n }, (_, i) => i);
    }
    // Para DD/MM con 5–7 puntos: mostrar extremos e intermedios equidistantes (ej. 0, 2, 4, 6)
    if (n === 7) return [0, 2, 4, 6];
    if (n === 6) return [0, 2, 4, 5];
    if (n === 5) return [0, 2, 4];
    return [0, n - 1];
  }, [points.length, range, evolution.spanDays]);

  return (
    <div className="flex flex-col gap-2.5">
      <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3 shadow-sm">
        {/* Cabecera + Barra completa de 6 rangos (1S | 1M | 3M | 6M | 1A | Todo) */}
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-black text-slate-200">Evolución del Saldo</span>
            <span className="text-[10px] text-slate-500 font-semibold">
              {range === "1S"
                ? "Día a día"
                : range === "1M"
                ? "Cada ~5 días"
                : range === "3M"
                ? "Por quincena"
                : range === "6M"
                ? "Por mes"
                : range === "1A"
                ? "Cada 2 meses"
                : "Desde el inicio"}
            </span>
          </div>

          <div className="grid grid-cols-6 gap-0.5 p-0.5 rounded-xl bg-[#070B12] border border-white/[0.08]">
            {RANGES.map((r) => {
              const active = range === r.key;
              return (
                <button
                  key={r.key}
                  type="button"
                  onClick={() => setRange(r.key)}
                  className={`py-1 rounded-lg text-[10px] font-bold transition-all text-center ${
                    active
                      ? `${accentSoftBg} ${accentTextClass} border ${accentBorder}`
                      : "text-slate-400 border border-transparent hover:text-slate-200"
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
                {resolvedActiveIdx === 0
                  ? "Saldo al inicio del periodo"
                  : activePoint.stepDelta !== 0
                  ? `En este tramo: ${activePoint.stepDelta > 0 ? "+" : "-"}${formatEuro(Math.abs(activePoint.stepDelta))}`
                  : "Sin cambios en este tramo"}
              </span>
            </div>
            <span className={`text-sm font-black font-mono ${accentTextClass}`}>
              {formatEuro(activePoint.balanceAfter)}
            </span>
          </div>
        )}

        {/* Gráfico SVG con puntos fijos equiespaciados */}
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

            {/* Línea guía vertical punteada en el punto activo */}
            {activePoint && (
              <line
                x1={getX(resolvedActiveIdx)}
                x2={getX(resolvedActiveIdx)}
                y1={PAD_TOP}
                y2={PAD_TOP + chartH}
                stroke={accentHex}
                strokeOpacity={0.35}
                strokeWidth={1}
                strokeDasharray="3 3"
              />
            )}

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

            {/* Puntos fijos visibles + áreas táctiles */}
            {points.map((p, i) => {
              const x = getX(i);
              const y = getY(p.balanceAfter);
              const isSelected = i === resolvedActiveIdx;
              const sliceW = points.length > 1 ? chartW / (points.length - 1) : chartW;

              return (
                <g key={`${p.isoDate}-${i}`}>
                  <circle
                    cx={x}
                    cy={y}
                    r={isSelected ? 4.8 : 2.8}
                    fill={isSelected ? accentHex : "#0F172A"}
                    stroke={accentHex}
                    strokeWidth={isSelected ? 2 : 1.8}
                  />
                  <rect
                    x={x - sliceW / 2}
                    y={PAD_TOP}
                    width={Math.max(sliceW, 20)}
                    height={chartH + 10}
                    fill="transparent"
                    className="cursor-pointer"
                    onClick={() => setActiveIndex(i)}
                  />
                </g>
              );
            })}

            {/* Etiquetas limpias en Eje X */}
            {visibleAxisIndices.map((idx) => (
              <text
                key={idx}
                x={getX(idx)}
                y={HEIGHT - 7}
                textAnchor={
                  idx === 0
                    ? "start"
                    : idx === points.length - 1
                    ? "end"
                    : "middle"
                }
                className={`text-[8.5px] font-mono ${
                  idx === resolvedActiveIdx ? "fill-slate-200 font-bold" : "fill-slate-400"
                }`}
              >
                {formatAxisLabel(points[idx].isoDate, idx, points.length)}
              </text>
            ))}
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
