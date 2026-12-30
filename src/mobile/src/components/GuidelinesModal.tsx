import { ChangeEvent, useState, useEffect, useCallback, useMemo } from "react";
import {
  ArrowLeft,
  Compass,
  Sparkles,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  RotateCcw,
  Lock,
  CalendarClock,
  WifiOff,
  Trash2,
  Snowflake,
  Zap,
  ChevronRight,
  Plus,
} from "lucide-react";
import {
  MobileGuidelineSubcategoryOption,
  MobileMonthlyGuidelinesResponse,
  MonthlyGuidelineItem,
} from "../types";
import {
  applyMobileGuidelineStrategy,
  compensateMobileDeficit,
  deleteMobileTargetAdjustment,
  executeMobileSweep,
  fetchMobileGuidelines,
  loadCachedMobileGuidelines,
  revertMobileGuidelineStrategy,
} from "../services/api";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface GuidelinesModalProps {
  isOpen: boolean;
  monthStr: string;
  monthLabel?: string;
  isServerOnline: boolean;
  pendingSyncCount: number;
  syncErrorCount: number;
  onSyncPendingBeforeAction: () => Promise<void>;
  onClose: () => void;
  onDataChanged: (toastMessage: string) => Promise<void> | void;
}

type ModalTab = "sweep" | "guidelines";
type MarginMode = "FULL" | "LEAVE_20" | "LEAVE_50" | "CUSTOM";
type SweepSplitPreset = "SINGLE" | "SPLIT_50_50" | "SPLIT_80_20" | "CUSTOM";
type SurplusStrategyTab = "FIRE" | "SINKING_FUND" | "HYBRID_80_20";

const formatSweepFundLabel = (s: MobileGuidelineSubcategoryOption): string => {
  if (s.is_emergency_fund) return `🛡️ ${s.name}`;
  if (s.block === "WANTS") return `🏖️ ${s.name} (Deseos)`;
  if (s.block === "NEEDS") return `🛒 ${s.name} (Necesidades)`;
  return `💎 ${s.name}`;
};

const buildSweepAllocations = (
  totalAmount: number,
  rows: Array<{ subId: number; pct: number }>
): Array<{ subcategory_id: number; amount: number; percentage: number }> => {
  const total = Math.round(Math.max(0, totalAmount) * 100) / 100;
  let accumulated = 0;
  return rows.map((row, idx) => {
    let part: number;
    if (idx === rows.length - 1) {
      part = Math.round((total - accumulated) * 100) / 100;
    } else {
      part = Math.round((total * row.pct) / 100 * 100) / 100;
      accumulated = Math.round((accumulated + part) * 100) / 100;
    }
    return {
      subcategory_id: row.subId,
      amount: part,
      percentage: Math.round(row.pct * 100) / 100,
    };
  });
};

const MONTH_NAMES_ES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

const formatMonthLabelEs = (monthStr: string): string => {
  const parts = (monthStr || "").split("-");
  if (parts.length !== 2) return monthStr;
  const idx = parseInt(parts[1], 10) - 1;
  return `${MONTH_NAMES_ES[idx] || parts[1]} ${parts[0]}`;
};

const STRATEGY_LABEL_MAP: Record<string, string> = {
  FIRE: "Acelerador FIRE (100% Ahorro)",
  SINKING_FUND: "Sinking Fund (50% / 50%)",
  HYBRID_80_20: "Enfoque Híbrido (80/20)",
  EIGHTY_TWENTY: "Enfoque Híbrido (80/20)",
  EXTRAORDINARY_INCOME: "Regla de Ingreso Extraordinario",
};

const maskEurosInText = (text: string, isPrivate: boolean): string => {
  if (!isPrivate || !text) return text;
  return text.replace(/[+-]?\d[\d.,]*\s*€/g, "•••• €");
};

const defaultPercentagesForSplits = (count: number): number[] => {
  if (count === 2) return [10, 10];
  if (count === 3) return [10, 5, 5];
  return [5, 5, 5, 5];
};

export const GuidelinesModal = ({
  isOpen,
  monthStr,
  monthLabel,
  isServerOnline,
  pendingSyncCount,
  syncErrorCount,
  onSyncPendingBeforeAction,
  onClose,
  onDataChanged,
}: GuidelinesModalProps) => {
  const { isPrivacyMode } = usePrivacyMode();

  const [data, setData] = useState<MobileMonthlyGuidelinesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ModalTab>("guidelines");
  const [tabInitializedForMonth, setTabInitializedForMonth] = useState<string>("");

  // --- Estado de Barrido de Cierre (Margen + Reparto % Libre + Aviso Previo + Confirmación Deshacer) ---
  const [marginMode, setMarginMode] = useState<MarginMode>("FULL");
  const [customSweepInput, setCustomSweepInput] = useState<string>("");
  const [sweepMode, setSweepMode] = useState<"INHERIT_STRATEGY" | "DEFAULT_SAVINGS">("INHERIT_STRATEGY");
  const [sweepTargetSubId, setSweepTargetSubId] = useState<number>(0);
  const [sweepSplitPreset, setSweepSplitPreset] = useState<SweepSplitPreset>("SINGLE");
  const [sweepSplitRows, setSweepSplitRows] = useState<Array<{ subId: number; pct: number }>>([]);
  const [confirmDirectSweep, setConfirmDirectSweep] = useState(false);
  const [confirmUndoSweep, setConfirmUndoSweep] = useState(false);

  // --- Estado de Estrategias Positivas (NEEDS_SURPLUS + EXTRAORDINARY_INCOME) ---
  const [surplusIsPartial, setSurplusIsPartial] = useState<boolean>(true);
  const [surplusStrategyTab, setSurplusStrategyTab] = useState<SurplusStrategyTab>("FIRE");
  const [fireTargetSubId, setFireTargetSubId] = useState<number>(0);
  const [sinkingMedSubId, setSinkingMedSubId] = useState<number>(0);
  const [sinkingLongSubId, setSinkingLongSubId] = useState<number>(0);
  const [hybridSavSubId, setHybridSavSubId] = useState<number>(0);
  const [hybridSingleWantsId, setHybridSingleWantsId] = useState<number>(0);
  const [hybridSplitEnabled, setHybridSplitEnabled] = useState<boolean>(false);
  const [hybridSplitCount, setHybridSplitCount] = useState<number>(2);
  const [hybridSplits, setHybridSplits] = useState<Array<{ subId: number; pct: number }>>([]);

  // --- Estado de Bonus Extraordinario ---
  const [bonusInvSubId, setBonusInvSubId] = useState<number>(0);
  const [bonusWantsSubId, setBonusWantsSubId] = useState<number>(0);

  // --- Estado de Compensaciones de Déficit y Confirmaciones ---
  const [wantsCompTarget, setWantsCompTarget] = useState<string>("TARGET_30_PCT");
  const [needsAbsorbSubId, setNeedsAbsorbSubId] = useState<number>(0);
  const [confirmFreezeWants, setConfirmFreezeWants] = useState(false);
  const [confirmUndoScenario, setConfirmUndoScenario] = useState<string | null>(null);

  const displayMonthLabel = useMemo(() => {
    if (monthLabel && monthLabel.trim() && !/^\d{4}-\d{2}$/.test(monthLabel.trim())) {
      return monthLabel.trim();
    }
    return formatMonthLabelEs(monthStr);
  }, [monthLabel, monthStr]);

  const hydrateSelectorsFromResponse = useCallback(
    (res: MobileMonthlyGuidelinesResponse, resetDefaultTab: boolean) => {
      const sav = res.savings_subcategories || [];
      const resWants = res.reserve_wants_subcategories || [];
      const efId = res.emergency_fund_subcategory_id || (sav[0]?.id ?? 0);
      const firstSavId = sav[0]?.id ?? 0;
      const secondSavId = sav[1]?.id ?? firstSavId;
      const defaultSavTarget =
        !res.report.is_emergency_fund_completed && efId ? efId : firstSavId;

      const rawAllFunds =
        res.all_fund_subcategories && res.all_fund_subcategories.length > 0
          ? res.all_fund_subcategories
          : sav;
      const eligSweepFunds = res.report.is_emergency_fund_completed
        ? rawAllFunds
        : rawAllFunds.filter((f) => f.block !== "WANTS");
      const defaultSweepTarget =
        !res.report.is_emergency_fund_completed && efId && eligSweepFunds.some((f) => f.id === efId)
          ? efId
          : (eligSweepFunds[0]?.id ?? defaultSavTarget);

      setSweepTargetSubId((prev) =>
        eligSweepFunds.some((s) => s.id === prev) ? prev : defaultSweepTarget
      );
      setSweepSplitRows((prev) => {
        if (eligSweepFunds.length < 2) return [];
        if (prev.length >= 2 && prev.every((r) => eligSweepFunds.some((f) => f.id === r.subId))) {
          return prev;
        }
        const firstId = defaultSweepTarget || eligSweepFunds[0].id;
        const secondFund = eligSweepFunds.find((f) => f.id !== firstId) || eligSweepFunds[1];
        return [
          { subId: firstId, pct: 50 },
          { subId: secondFund.id, pct: 50 },
        ];
      });
      setFireTargetSubId((prev) =>
        sav.some((s) => s.id === prev) ? prev : defaultSavTarget
      );
      setSinkingMedSubId((prev) =>
        sav.some((s) => s.id === prev) ? prev : firstSavId
      );
      setSinkingLongSubId((prev) =>
        sav.some((s) => s.id === prev) ? prev : secondSavId
      );
      setHybridSavSubId((prev) =>
        sav.some((s) => s.id === prev) ? prev : defaultSavTarget
      );
      setBonusInvSubId((prev) =>
        sav.some((s) => s.id === prev) ? prev : firstSavId
      );
      setHybridSingleWantsId((prev) =>
        resWants.some((w) => w.id === prev) ? prev : (resWants[0]?.id ?? 0)
      );
      setBonusWantsSubId((prev) =>
        resWants.some((w) => w.id === prev) ? prev : (resWants[0]?.id ?? 0)
      );

      // Inicializar particiones multi-hucha si hay >= 2 huchas de Deseos
      if (resWants.length >= 2) {
        setHybridSplits((prev) => {
          if (prev.length >= 2 && prev.every((p) => resWants.some((w) => w.id === p.subId))) {
            return prev;
          }
          return [
            { subId: resWants[0].id, pct: 10 },
            { subId: resWants[1].id, pct: 10 },
          ];
        });
      } else {
        setHybridSplitEnabled(false);
        setHybridSplits([]);
      }

      // Modalidad por defecto de Excedente en Necesidades (100% en ventana de cierre, 50% fuera)
      // Opción 2A: Pautas 50/30/20 es la pestaña principal; solo abrir en Barrido si está en ventana Y no quedan pautas accionables.
      if (resetDefaultTab) {
        setSurplusIsPartial(!res.is_sweep_allowed);
        const hasSweepApplied = Boolean(res.report.applied_strategies?.MONTH_END_SWEEP);
        const actionableCount = res.badge.actionable_guidelines_count || 0;
        const shouldDefaultSweep =
          res.is_sweep_allowed && (res.is_sweep_ready || hasSweepApplied) && actionableCount === 0;
        setActiveTab(shouldDefaultSweep ? "sweep" : "guidelines");
        setMarginMode("FULL");
        setSweepSplitPreset("SINGLE");
        setConfirmDirectSweep(false);
        setCustomSweepInput(
          res.report.unassigned_amount > 0 ? res.report.unassigned_amount.toFixed(2) : ""
        );
      }

      // Inicializar selectores de compensación de déficit
      const wantsDef = res.report.guidelines.find((g) => g.scenario_type === "WANTS_DEFICIT");
      const eligWants = wantsDef?.eligible_compensation_subcategories || [];
      if (eligWants.length > 0) {
        setWantsCompTarget((prev) =>
          prev === "TARGET_30_PCT" || eligWants.some((e) => String(e.subcategory_id) === prev)
            ? prev
            : String(eligWants[0].subcategory_id)
        );
      } else {
        setWantsCompTarget("TARGET_30_PCT");
      }

      const needsDef = res.report.guidelines.find((g) => g.scenario_type === "NEEDS_DEFICIT");
      const eligNeeds = needsDef?.eligible_compensation_subcategories || [];
      setNeedsAbsorbSubId((prev) =>
        eligNeeds.some((e) => e.subcategory_id === prev)
          ? prev
          : (eligNeeds[0]?.subcategory_id ?? 0)
      );
    },
    []
  );

  const loadGuidelines = useCallback(
    async (resetDefaultTab = false) => {
      setErrorBanner(null);
      const cached = loadCachedMobileGuidelines(monthStr);
      if (cached) {
        setData(cached);
        hydrateSelectorsFromResponse(cached, resetDefaultTab);
      }
      if (!isServerOnline) {
        setLoading(false);
        return;
      }
      setLoading(true);
      try {
        if (pendingSyncCount > 0 && syncErrorCount === 0) {
          await onSyncPendingBeforeAction();
        }
        const remote = await fetchMobileGuidelines(monthStr);
        if (remote) {
          setData(remote);
          hydrateSelectorsFromResponse(remote, resetDefaultTab);
        } else if (!cached) {
          setErrorBanner("No se pudieron cargar las pautas desde el servidor.");
        }
      } catch {
        if (!cached) {
          setErrorBanner("Error de conexión al consultar las pautas del ciclo.");
        }
      } finally {
        setLoading(false);
      }
    },
    [
      monthStr,
      isServerOnline,
      pendingSyncCount,
      syncErrorCount,
      onSyncPendingBeforeAction,
      hydrateSelectorsFromResponse,
    ]
  );

  useEffect(() => {
    if (!isOpen) return;
    const isNewOpen = tabInitializedForMonth !== monthStr;
    setConfirmUndoSweep(false);
    setConfirmDirectSweep(false);
    setConfirmUndoScenario(null);
    setConfirmFreezeWants(false);
    loadGuidelines(isNewOpen);
    if (isNewOpen) {
      setTabInitializedForMonth(monthStr);
    }
  }, [isOpen, monthStr]);

  useEffect(() => {
    if (!isOpen) {
      setTabInitializedForMonth("");
    }
  }, [isOpen]);

  // Cálculo del importe efectivo a barrer según el margen elegido
  const sweepComputation = useMemo(() => {
    const avail = Math.round(Math.max(0, data?.report.unassigned_amount || 0) * 100) / 100;
    if (avail <= 0) return { avail: 0, effAmount: 0, leftMargin: 0 };
    if (marginMode === "LEAVE_20" && avail > 20) {
      const eff = Math.round((avail - 20) * 100) / 100;
      return { avail, effAmount: eff, leftMargin: 20 };
    }
    if (marginMode === "LEAVE_50" && avail > 50) {
      const eff = Math.round((avail - 50) * 100) / 100;
      return { avail, effAmount: eff, leftMargin: 50 };
    }
    if (marginMode === "CUSTOM") {
      const parsed = parseFloat(customSweepInput.replace(",", "."));
      const valid = Number.isFinite(parsed) && parsed > 0 ? Math.min(avail, parsed) : 0;
      const eff = Math.round(valid * 100) / 100;
      return { avail, effAmount: eff, leftMargin: Math.round(Math.max(0, avail - eff) * 100) / 100 };
    }
    return { avail, effAmount: avail, leftMargin: 0 };
  }, [data?.report.unassigned_amount, marginMode, customSweepInput]);

  // Validación del divisor multi-hucha del 20%
  const hybridSplitValidation = useMemo(() => {
    if (!hybridSplitEnabled) return { sumPct: 20, isValid: hybridSingleWantsId > 0 };
    const sumPct = hybridSplits.reduce((acc, item) => acc + (Number(item.pct) || 0), 0);
    const allSubsValid = hybridSplits.length >= 2 && hybridSplits.every((item) => item.subId > 0 && item.pct >= 5);
    return {
      sumPct: Math.round(sumPct * 10) / 10,
      isValid: allSubsValid && Math.abs(sumPct - 20) < 0.01,
    };
  }, [hybridSplitEnabled, hybridSingleWantsId, hybridSplits]);

  // Huchas elegibles para destino de barrido (3 bloques, respetando Principio 8 en Deseos)
  const eligibleSweepFunds = useMemo<MobileGuidelineSubcategoryOption[]>(() => {
    if (!data) return [];
    const base =
      data.all_fund_subcategories && data.all_fund_subcategories.length > 0
        ? data.all_fund_subcategories
        : data.savings_subcategories || [];
    return data.report.is_emergency_fund_completed
      ? base
      : base.filter((f) => f.block !== "WANTS");
  }, [data]);

  // Validación del reparto libre multi-hucha en Barrido
  const sweepSplitValidation = useMemo(() => {
    if (sweepSplitPreset === "SINGLE") {
      return {
        sumPct: 100,
        isUnique: true,
        isValid: sweepTargetSubId > 0 || eligibleSweepFunds.length > 0,
      };
    }
    const sumPct = sweepSplitRows.reduce((acc, r) => acc + (Number(r.pct) || 0), 0);
    const ids = sweepSplitRows.map((r) => r.subId);
    const isUnique = ids.length >= 2 && new Set(ids).size === ids.length;
    const allValid = sweepSplitRows.every((r) => r.subId > 0 && Number(r.pct) > 0);
    return {
      sumPct: Math.round(sumPct * 10) / 10,
      isUnique,
      isValid: isUnique && allValid && Math.abs(sumPct - 100) < 0.01,
    };
  }, [sweepSplitPreset, sweepSplitRows, sweepTargetSubId, eligibleSweepFunds.length]);

  const requiresSweepConfirmation = Boolean(
    data &&
      !data.has_any_applied_guideline &&
      ((data.unassigned_percentage || 0) >= 15 || (data.badge.actionable_guidelines_count || 0) > 0)
  );

  // Filtro de pautas visibles (misma regla que PC: oculta HIGH_UNASSIGNED/OPTIMAL solo cuando el barrido está listo)
  const visibleGuidelines = useMemo<MonthlyGuidelineItem[]>(() => {
    if (!data) return [];
    const list = data.report.guidelines || [];
    if (!data.is_sweep_ready) return list;
    return list.filter(
      (g) => g.scenario_type !== "HIGH_UNASSIGNED" && g.scenario_type !== "OPTIMAL"
    );
  }, [data]);

  const canMutate = isServerOnline && syncErrorCount === 0 && !submitting;

  if (!isOpen) return null;

  const ensureSyncedBeforeMutation = async (): Promise<boolean> => {
    if (!isServerOnline) {
      setErrorBanner("Modo Offline: conéctate al servidor para aplicar o deshacer pautas.");
      return false;
    }
    if (syncErrorCount > 0) {
      setErrorBanner(
        "Tienes movimientos con error de sincronización en Historial. Resuélvelos antes de ejecutar pautas o barridos."
      );
      return false;
    }
    if (pendingSyncCount > 0) {
      await onSyncPendingBeforeAction();
    }
    return true;
  };

  const handleSplitCountChange = (nextCount: number) => {
    const resWants = data?.reserve_wants_subcategories || [];
    const clamped = Math.max(2, Math.min(4, Math.min(nextCount, resWants.length)));
    setHybridSplitCount(clamped);
    const pcts = defaultPercentagesForSplits(clamped);
    setHybridSplits(
      Array.from({ length: clamped }, (_, i) => ({
        subId: resWants[Math.min(i, resWants.length - 1)]?.id ?? 0,
        pct: pcts[i] ?? 5,
      }))
    );
  };

  const handleSweepSplitPresetChange = (preset: SweepSplitPreset) => {
    setSweepSplitPreset(preset);
    if (preset === "SINGLE" || eligibleSweepFunds.length < 2) return;
    const firstId =
      sweepTargetSubId && eligibleSweepFunds.some((f) => f.id === sweepTargetSubId)
        ? sweepTargetSubId
        : eligibleSweepFunds[0].id;
    const secondFund = eligibleSweepFunds.find((f) => f.id !== firstId) || eligibleSweepFunds[1];
    if (preset === "SPLIT_50_50") {
      setSweepSplitRows([
        { subId: firstId, pct: 50 },
        { subId: secondFund.id, pct: 50 },
      ]);
    } else if (preset === "SPLIT_80_20") {
      setSweepSplitRows([
        { subId: firstId, pct: 80 },
        { subId: secondFund.id, pct: 20 },
      ]);
    } else if (sweepSplitRows.length < 2) {
      setSweepSplitRows([
        { subId: firstId, pct: 50 },
        { subId: secondFund.id, pct: 50 },
      ]);
    }
  };

  const handleAddSweepSplitRow = () => {
    if (sweepSplitRows.length >= Math.min(4, eligibleSweepFunds.length)) return;
    const usedIds = new Set(sweepSplitRows.map((r) => r.subId));
    const nextFund = eligibleSweepFunds.find((f) => !usedIds.has(f.id)) || eligibleSweepFunds[0];
    if (!nextFund) return;
    const nextCount = sweepSplitRows.length + 1;
    const even = Math.round((100 / nextCount) * 10) / 10;
    const rows = [
      ...sweepSplitRows.map((r) => ({ ...r, pct: even })),
      { subId: nextFund.id, pct: Math.round((100 - even * (nextCount - 1)) * 10) / 10 },
    ];
    setSweepSplitRows(rows);
  };

  const handleRemoveSweepSplitRow = (idx: number) => {
    if (sweepSplitRows.length <= 2) return;
    const next = sweepSplitRows.filter((_, i) => i !== idx);
    const even = Math.round((100 / next.length) * 10) / 10;
    setSweepSplitRows(
      next.map((r, i) => ({
        ...r,
        pct: i === next.length - 1 ? Math.round((100 - even * (next.length - 1)) * 10) / 10 : even,
      }))
    );
  };

  const handleExecuteSweep = async () => {
    if (!data || sweepComputation.effAmount <= 0) return;
    if (requiresSweepConfirmation && !confirmDirectSweep) {
      setErrorBanner(
        "Revisa primero las pautas 50/30/20 o marca la casilla de confirmación para ejecutar el barrido directo."
      );
      return;
    }
    if (!(await ensureSyncedBeforeMutation())) return;
    const applied = data.report.applied_strategy;
    const hasCushion = Boolean(applied?.is_partial && (applied?.cushion_amount || 0) > 0);
    const useInherit = hasCushion && sweepMode === "INHERIT_STRATEGY";

    if (!useInherit && sweepSplitPreset !== "SINGLE" && !sweepSplitValidation.isValid) {
      setErrorBanner(
        !sweepSplitValidation.isUnique
          ? "Elige una hucha distinta en cada fila del reparto."
          : `La suma de porcentajes debe ser 100% (actual: ${sweepSplitValidation.sumPct.toFixed(1)}%).`
      );
      return;
    }

    setSubmitting(true);
    setErrorBanner(null);
    try {
      let res: { ok: boolean; message?: string; errorMessage?: string };
      if (useInherit) {
        res = await executeMobileSweep({
          month_key: monthStr,
          amount: sweepComputation.effAmount,
          mode: "INHERIT_STRATEGY",
        });
      } else if (sweepSplitPreset === "SINGLE") {
        res = await executeMobileSweep({
          month_key: monthStr,
          amount: sweepComputation.effAmount,
          mode: "DEFAULT_SAVINGS",
          target_subcategory_id: sweepTargetSubId || eligibleSweepFunds[0]?.id || undefined,
        });
      } else {
        res = await executeMobileSweep({
          month_key: monthStr,
          amount: sweepComputation.effAmount,
          mode: "CUSTOM_SPLIT",
          allocations: buildSweepAllocations(sweepComputation.effAmount, sweepSplitRows),
        });
      }
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo ejecutar el barrido.");
        return;
      }
      setMarginMode("FULL");
      setSweepSplitPreset("SINGLE");
      setConfirmDirectSweep(false);
      await loadGuidelines(false);
      await onDataChanged(`Barrido ejecutado (${formatEuro(sweepComputation.effAmount)})`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevertStrategy = async (scenarioType: string, label: string) => {
    if (!(await ensureSyncedBeforeMutation())) return;
    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await revertMobileGuidelineStrategy(monthStr, scenarioType);
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo revertir la acción.");
        return;
      }
      setConfirmUndoSweep(false);
      setConfirmUndoScenario(null);
      await loadGuidelines(false);
      await onDataChanged(`${label} deshecho correctamente`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleApplyNeedsSurplus = async (item: MonthlyGuidelineItem) => {
    if (!data) return;
    if (!(await ensureSyncedBeforeMutation())) return;
    const baseSurplus =
      item.available_allocation_amount != null
        ? Math.min(item.delta_amount, item.available_allocation_amount)
        : item.delta_amount;
    const effAmount = Math.round(baseSurplus * (surplusIsPartial ? 0.5 : 1.0) * 100) / 100;
    if (effAmount <= 0) return;

    const efId = data.emergency_fund_subcategory_id || data.savings_subcategories[0]?.id || 1;
    let savingsAlloc: Array<{ subcategory_id: number; amount: number; percentage?: number | null }> = [];
    let wantsAlloc: Array<{ subcategory_id: number; amount: number; percentage?: number | null }> = [];

    if (surplusStrategyTab === "FIRE") {
      const targetId = !data.report.is_emergency_fund_completed ? efId : fireTargetSubId || efId;
      savingsAlloc = [{ subcategory_id: targetId, amount: effAmount }];
    } else if (surplusStrategyTab === "SINKING_FUND") {
      const half = Math.round(effAmount * 50) / 100;
      const otherHalf = Math.round((effAmount - half) * 100) / 100;
      savingsAlloc = [
        { subcategory_id: sinkingMedSubId || efId, amount: half },
        { subcategory_id: sinkingLongSubId || efId, amount: otherHalf },
      ];
    } else {
      const amt80 = Math.round(effAmount * 80) / 100;
      const amt20 = Math.round((effAmount - amt80) * 100) / 100;
      const targetSav = !data.report.is_emergency_fund_completed ? efId : hybridSavSubId || efId;
      savingsAlloc = [{ subcategory_id: targetSav, amount: amt80, percentage: 80 }];

      if (!hybridSplitEnabled) {
        wantsAlloc = [{ subcategory_id: hybridSingleWantsId, amount: amt20, percentage: 20 }];
      } else {
        if (!hybridSplitValidation.isValid) {
          setErrorBanner("La suma de particiones de Deseos debe ser exactamente 20,0 %.");
          return;
        }
        let distributed = 0;
        wantsAlloc = hybridSplits.map((sp, idx) => {
          const isLast = idx === hybridSplits.length - 1;
          const partAmt = isLast
            ? Math.round((amt20 - distributed) * 100) / 100
            : Math.round(effAmount * (sp.pct / 100) * 100) / 100;
          if (!isLast) distributed = Math.round((distributed + partAmt) * 100) / 100;
          return { subcategory_id: sp.subId, amount: partAmt, percentage: sp.pct };
        });
      }
    }

    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await applyMobileGuidelineStrategy({
        month_key: monthStr,
        strategy_type: surplusStrategyTab,
        is_partial: surplusIsPartial,
        savings_allocations: savingsAlloc,
        wants_allocations: wantsAlloc,
      });
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo aplicar la estrategia.");
        return;
      }
      await loadGuidelines(false);
      await onDataChanged(`Estrategia aplicada (${formatEuro(effAmount)})`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleApplyBonus = async (item: MonthlyGuidelineItem, mode: "EF" | "BONUS_80_20") => {
    if (!data) return;
    if (!(await ensureSyncedBeforeMutation())) return;
    const baseExtra =
      item.available_allocation_amount != null
        ? Math.min(item.delta_amount, item.available_allocation_amount)
        : item.delta_amount;
    const effAmount = Math.round(baseExtra * 100) / 100;
    if (effAmount <= 0) return;

    const efId = data.emergency_fund_subcategory_id || data.savings_subcategories[0]?.id || 1;
    const savingsAlloc =
      mode === "EF"
        ? [{ subcategory_id: efId, amount: effAmount }]
        : [{ subcategory_id: bonusInvSubId || efId, amount: Math.round(effAmount * 80) / 100, percentage: 80 }];
    const wantsAlloc =
      mode === "EF"
        ? []
        : [
            {
              subcategory_id: bonusWantsSubId,
              amount: Math.round((effAmount - Math.round(effAmount * 80) / 100) * 100) / 100,
              percentage: 20,
            },
          ];

    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await applyMobileGuidelineStrategy({
        month_key: monthStr,
        strategy_type: "EXTRAORDINARY_INCOME",
        is_partial: false,
        savings_allocations: savingsAlloc,
        wants_allocations: wantsAlloc,
      });
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo aplicar la distribución del ingreso extra.");
        return;
      }
      await loadGuidelines(false);
      await onDataChanged(`Ingreso extraordinario asignado (${formatEuro(effAmount)})`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCompensateWantsDeficit = async (excessAmount: number) => {
    if (!data) return;
    if (!(await ensureSyncedBeforeMutation())) return;
    setSubmitting(true);
    setErrorBanner(null);
    try {
      const isGlobalTarget = wantsCompTarget === "TARGET_30_PCT";
      const res = await compensateMobileDeficit({
        month_key: monthStr,
        action_type: isGlobalTarget
          ? "WANTS_TARGET_COMPENSATION_NEXT_MONTH"
          : "WANTS_COMPENSATION_NEXT_MONTH",
        amount: excessAmount,
        target_subcategory_id: isGlobalTarget ? null : Number(wantsCompTarget),
      });
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo programar el ajuste compensatorio.");
        return;
      }
      await loadGuidelines(false);
      await onDataChanged(`Compensación programada en ${formatMonthLabelEs(data.next_month_key)}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleAbsorbNeedsDeficit = async (excessAmount: number) => {
    if (!needsAbsorbSubId) return;
    if (!(await ensureSyncedBeforeMutation())) return;
    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await compensateMobileDeficit({
        month_key: monthStr,
        action_type: "NEEDS_ABSORPTION_CURRENT_WANTS",
        amount: excessAmount,
        target_subcategory_id: needsAbsorbSubId,
      });
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo aplicar la amortiguación.");
        return;
      }
      await loadGuidelines(false);
      await onDataChanged(`Déficit amortiguado (${formatEuro(excessAmount)})`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleFreezeWants = async () => {
    if (!data) return;
    if (!(await ensureSyncedBeforeMutation())) return;
    const ids = data.wants_subcategories.map((w) => w.id);
    if (ids.length === 0) return;
    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await compensateMobileDeficit({
        month_key: monthStr,
        action_type: "FREEZE_WANTS",
        target_subcategory_ids: ids,
      });
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudieron congelar los Deseos fijos.");
        return;
      }
      setConfirmFreezeWants(false);
      await loadGuidelines(false);
      await onDataChanged("Partidas fijas de Deseos congeladas a 0,00 €");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteTargetAdjustment = async (adjustmentId: number) => {
    if (!(await ensureSyncedBeforeMutation())) return;
    setSubmitting(true);
    setErrorBanner(null);
    try {
      const res = await deleteMobileTargetAdjustment(adjustmentId);
      if (!res.ok) {
        setErrorBanner(res.errorMessage || "No se pudo anular el recorte compensatorio.");
        return;
      }
      await loadGuidelines(false);
      await onDataChanged("Recorte compensatorio anulado");
    } finally {
      setSubmitting(false);
    }
  };

  const report = data?.report;
  const appliedSweep = report?.applied_strategies?.MONTH_END_SWEEP || null;
  const appliedPrimary = report?.applied_strategy || null;
  const hasActiveCushion = Boolean(
    appliedPrimary?.is_partial && (appliedPrimary?.cushion_amount || 0) > 0
  );
  const subNameLookup = new Map<number, string>([
    ...(data?.savings_subcategories || []).map((s) => [s.id, s.name] as const),
    ...(data?.wants_subcategories || []).map((w) => [w.id, w.name] as const),
    ...(data?.all_fund_subcategories || []).map((f) => [f.id, f.name] as const),
  ]);

  const severityPalette = (sev: string) => {
    if (sev === "alert") {
      return {
        border: "border-rose-500/40",
        bg: "bg-rose-500/10",
        text: "text-rose-300",
        badge: "bg-rose-500/20 text-rose-200 border-rose-500/40",
      };
    }
    if (sev === "warning") {
      return {
        border: "border-amber-500/40",
        bg: "bg-amber-500/10",
        text: "text-amber-300",
        badge: "bg-amber-500/20 text-amber-200 border-amber-500/40",
      };
    }
    return {
      border: "border-sky-500/35",
      bg: "bg-sky-500/10",
      text: "text-sky-300",
      badge: "bg-sky-500/20 text-sky-200 border-sky-500/40",
    };
  };

  return (
    <div className="fixed inset-0 z-40 bg-[#070B12] flex flex-col text-slate-100">
      {/* Cabecera superior */}
      <div className="flex items-center justify-between px-3.5 pt-[calc(12px+env(safe-area-inset-top,0px))] pb-3 border-b border-white/[0.08] bg-[#0B1120] shrink-0">
        <button
          type="button"
          onClick={onClose}
          className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-900 border border-white/[0.08] text-xs font-bold text-slate-200 active:scale-95"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Volver</span>
        </button>

        <div className="text-center min-w-0 px-2">
          <div className="flex items-center justify-center gap-1.5">
            <Compass className="w-4 h-4 text-emerald-400 shrink-0" />
            <span className="text-sm font-black text-slate-100 truncate">Pautas y Cierre</span>
          </div>
          <div className="text-[10.5px] font-semibold text-slate-400 truncate">
            {displayMonthLabel}
          </div>
        </div>

        <button
          type="button"
          disabled={loading || submitting}
          onClick={() => loadGuidelines(false)}
          className="p-2 rounded-xl bg-slate-900 border border-white/[0.08] text-slate-300 hover:text-emerald-400 active:scale-95 disabled:opacity-50"
          title="Recargar evaluación"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-emerald-400" : ""}`} />
        </button>
      </div>

      {/* Contenido con scroll */}
      <div className="flex-1 overflow-y-auto no-scrollbar px-3.5 py-3 pb-[calc(24px+env(safe-area-inset-bottom,0px))] max-w-sm mx-auto w-full flex flex-col gap-3">
        {/* Segmented control: Pautas 50/30/20 (1ª principal) | Cierre y Barrido (2ª escoba final) */}
        <div className="grid grid-cols-2 gap-1.5 p-1 rounded-2xl bg-[#0F172A] border border-white/[0.08]">
          <button
            type="button"
            onClick={() => setActiveTab("guidelines")}
            className={`py-2 px-2.5 rounded-xl text-xs font-extrabold transition-all flex items-center justify-center gap-1.5 ${
              activeTab === "guidelines"
                ? "bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 shadow-sm"
                : "text-slate-400 hover:text-slate-200 border border-transparent"
            }`}
          >
            <span>🧭</span>
            <span>Pautas 50/30/20</span>
            {(data?.badge.actionable_guidelines_count || 0) > 0 && (
              <span className="px-1.5 py-0.2 rounded-full text-[9.5px] font-black bg-indigo-500/30 text-indigo-200">
                {data?.badge.actionable_guidelines_count}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("sweep")}
            className={`py-2 px-2.5 rounded-xl text-xs font-extrabold transition-all flex items-center justify-center gap-1.5 ${
              activeTab === "sweep"
                ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm"
                : "text-slate-400 hover:text-slate-200 border border-transparent"
            }`}
          >
            <span>🧹</span>
            <span>Cierre y Barrido</span>
            {data?.is_sweep_ready && (
              <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_6px_#34d399]" />
            )}
          </button>
        </div>

        {/* Avisos de conectividad / cola offline / errores */}
        {!isServerOnline && (
          <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-300 text-[11px] flex items-center gap-2">
            <WifiOff className="w-4 h-4 shrink-0 text-amber-400" />
            <span>Modo Offline (Solo Lectura). Conéctate al servidor para ejecutar o deshacer pautas.</span>
          </div>
        )}

        {syncErrorCount > 0 && (
          <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/35 text-rose-300 text-[11px] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
            <span>
              Tienes {syncErrorCount} movimiento{syncErrorCount === 1 ? "" : "s"} con error de sincronización en Historial. Resuélvelos antes de ejecutar pautas o barrido.
            </span>
          </div>
        )}

        {errorBanner && (
          <div className="p-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400 mt-0.5" />
            <span className="leading-snug">{maskEurosInText(errorBanner, isPrivacyMode)}</span>
          </div>
        )}

        {loading && !data && (
          <div className="py-16 flex flex-col items-center justify-center gap-2 text-slate-400 text-xs">
            <RefreshCw className="w-6 h-6 animate-spin text-emerald-400" />
            <span>Evaluando pautas deterministas de {displayMonthLabel}...</span>
          </div>
        )}

        {data && report && report.is_empty_month && (
          <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-center flex flex-col items-center gap-2">
            <Compass className="w-7 h-7 text-slate-500" />
            <div className="text-sm font-black text-slate-200">Ciclo sin actividad financiera</div>
            <p className="text-xs text-slate-400 leading-relaxed">
              Aún no hay nómina, compromisos fijos ni gastos registrados en {displayMonthLabel}. Las pautas 50/30/20 y el barrido se activarán automáticamente al registrar movimientos.
            </p>
          </div>
        )}

        {/* ================================================================= */}
        {/* PESTAÑA 1: CIERRE Y BARRIDO                                       */}
        {/* ================================================================= */}
        {data && report && !report.is_empty_month && activeTab === "sweep" && (
          <div className="flex flex-col gap-3">
            {/* Tarjeta de Sin Asignar Disponible (limpia, sin recuadro técnico FONDO SEG.) */}
            <div className="p-3.5 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex flex-col gap-2">
              <div className="flex items-end justify-between gap-2">
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Saldo Sin Asignar ({displayMonthLabel})
                  </div>
                  <div className="text-2xl font-black font-mono text-emerald-400 tracking-tight mt-0.5">
                    {formatEuro(report.unassigned_amount)}
                  </div>
                </div>
                <div className="text-right text-[10.5px] text-slate-400">
                  <div>Tasa de ahorro</div>
                  <div className="text-xs font-black font-mono text-slate-200">
                    {report.savings_rate.toFixed(1)}%
                  </div>
                </div>
              </div>
              {!report.is_emergency_fund_completed && (
                <div className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-xl px-2.5 py-1.5 leading-snug">
                  🛡️ Fondo de Emergencia en construcción: las estrategias priorizan completarlo.
                </div>
              )}
            </div>

            {/* Opción 4A: Ventana estricta bloqueada si aún no faltan <= 5 días */}
            {!data.is_sweep_allowed && (
              <div className="p-4 rounded-2xl bg-[#0F172A] border border-sky-500/30 flex flex-col gap-3">
                <div className="flex items-start gap-2.5">
                  <div className="w-9 h-9 rounded-xl bg-sky-500/15 border border-sky-500/30 text-sky-300 flex items-center justify-center shrink-0">
                    <CalendarClock className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-black text-slate-100">
                      Ventana de Barrido todavía cerrada
                    </div>
                    <p className="text-[11.5px] text-slate-300 leading-relaxed mt-1">
                      El barrido de cierre se habilita automáticamente <strong>5 días antes</strong> de terminar el ciclo: a partir del{" "}
                      <strong className="text-sky-300">
                        {data.sweep_window_start_date
                          ? formatDateDisplay(data.sweep_window_start_date)
                          : "cierre del ciclo"}
                      </strong>{" "}
                      {data.days_until_sweep_window > 0 && (
                        <span>
                          ({data.days_until_sweep_window === 1
                            ? "mañana"
                            : `en ${data.days_until_sweep_window} días`}
                          ).
                        </span>
                      )}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab("guidelines")}
                  className="w-full py-2.5 px-3 rounded-xl bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/35 text-indigo-200 text-xs font-extrabold flex items-center justify-center gap-1.5 active:scale-[0.99]"
                >
                  <span>Ir a Pautas 50/30/20 de mitad de ciclo</span>
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            )}

            {/* Ventana abierta y saldo operable (> 5 €) */}
            {data.is_sweep_ready && (
              <div className="p-3.5 rounded-2xl bg-[#0F172A] border border-emerald-500/35 flex flex-col gap-3 shadow-sm">
                <div className="flex items-start gap-2.5">
                  <div className="w-9 h-9 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 flex items-center justify-center shrink-0">
                    <Sparkles className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-black text-emerald-300">
                      {hasActiveCushion
                        ? "Liquidación de Colchón y Remanente"
                        : "Barrido de Cierre Disponible"}
                    </div>
                    <p className="text-[11px] text-slate-300 leading-snug mt-0.5">
                      {hasActiveCushion
                        ? `Mantienes un colchón prudencial de ${formatEuro(appliedPrimary?.cushion_amount || 0)} sin consumir. Elige cuánto barrer y cómo distribuirlo.`
                        : "Reparte el sobrante no gastado entre tus huchas (Ahorro, Deseos o Necesidades) antes del próximo cobro."}
                    </p>
                  </div>
                </div>

                {/* Aviso preventivo cuando queda alto % sin asignar sin aplicar pautas */}
                {requiresSweepConfirmation && (
                  <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/40 flex flex-col gap-2">
                    <div className="flex items-start gap-2 text-[11px] text-amber-200 leading-snug">
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                      <span>
                        <strong>Antes de barrer:</strong> aún tienes un{" "}
                        <strong>{(data.unassigned_percentage || 0).toFixed(1)}%</strong> de tus
                        ingresos sin asignar (<strong>{formatEuro(report.unassigned_amount)}</strong>)
                        y no has aplicado ninguna pauta 50/30/20 en este ciclo.
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveTab("guidelines")}
                      className="w-full py-2 px-3 rounded-xl bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[11px] font-extrabold flex items-center justify-center gap-1.5 active:scale-[0.98]"
                    >
                      <span>🧭 Revisar Pautas 50/30/20 primero</span>
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                    <label className="flex items-center gap-2 text-[11px] text-amber-100 font-semibold cursor-pointer pt-0.5">
                      <input
                        type="checkbox"
                        checked={confirmDirectSweep}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          setConfirmDirectSweep(e.target.checked)
                        }
                        className="w-4 h-4 accent-amber-400 rounded shrink-0"
                      />
                      <span>Entiendo la recomendación y quiero ejecutar el barrido directamente</span>
                    </label>
                  </div>
                )}

                {/* Píldoras rápidas: Dejar Margen en Cuenta (Spec 024) */}
                <div className="flex flex-col gap-1.5">
                  <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-400">
                    Importe a barrer (Margen en cuenta)
                  </span>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      onClick={() => setMarginMode("FULL")}
                      className={`py-2 px-2.5 rounded-xl text-[11px] font-extrabold border transition-all active:scale-95 ${
                        marginMode === "FULL"
                          ? "bg-emerald-500/20 border-emerald-400/60 text-emerald-200"
                          : "bg-[#0B1120] border-white/[0.08] text-slate-300"
                      }`}
                    >
                      💯 Barrer 100%
                    </button>

                    {sweepComputation.avail > 20 && (
                      <button
                        type="button"
                        onClick={() => setMarginMode("LEAVE_20")}
                        className={`py-2 px-2.5 rounded-xl text-[11px] font-extrabold border transition-all active:scale-95 ${
                          marginMode === "LEAVE_20"
                            ? "bg-emerald-500/20 border-emerald-400/60 text-emerald-200"
                            : "bg-[#0B1120] border-white/[0.08] text-slate-300"
                        }`}
                      >
                        🛟 Dejar 20 €
                      </button>
                    )}

                    {sweepComputation.avail > 50 && (
                      <button
                        type="button"
                        onClick={() => setMarginMode("LEAVE_50")}
                        className={`py-2 px-2.5 rounded-xl text-[11px] font-extrabold border transition-all active:scale-95 ${
                          marginMode === "LEAVE_50"
                            ? "bg-emerald-500/20 border-emerald-400/60 text-emerald-200"
                            : "bg-[#0B1120] border-white/[0.08] text-slate-300"
                        }`}
                      >
                        🛟 Dejar 50 €
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => {
                        setMarginMode("CUSTOM");
                        if (!customSweepInput) {
                          setCustomSweepInput(sweepComputation.avail.toFixed(2));
                        }
                      }}
                      className={`py-2 px-2.5 rounded-xl text-[11px] font-extrabold border transition-all active:scale-95 ${
                        marginMode === "CUSTOM"
                          ? "bg-emerald-500/20 border-emerald-400/60 text-emerald-200"
                          : "bg-[#0B1120] border-white/[0.08] text-slate-300"
                      }`}
                    >
                      ✏️ Manual
                    </button>
                  </div>

                  {marginMode === "CUSTOM" && (
                    <div className="flex items-center gap-2 mt-1">
                      <input
                        type="number"
                        inputMode="decimal"
                        step="0.01"
                        min="0.01"
                        max={sweepComputation.avail}
                        value={customSweepInput}
                        onChange={(e: ChangeEvent<HTMLInputElement>) => setCustomSweepInput(e.target.value)}
                        placeholder={sweepComputation.avail.toFixed(2)}
                        className="flex-1 bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-sm font-mono font-bold text-slate-100 focus:outline-none focus:border-emerald-500/60"
                      />
                      <span className="text-xs font-bold text-slate-400">€</span>
                    </div>
                  )}

                  {sweepComputation.leftMargin > 0.005 && (
                    <div className="text-[11px] text-emerald-300/90 bg-emerald-500/10 border border-emerald-500/20 rounded-xl px-2.5 py-1.5">
                      🛟 Barrerás <strong>{formatEuro(sweepComputation.effAmount)}</strong> y dejarás{" "}
                      <strong>{formatEuro(sweepComputation.leftMargin)}</strong> de margen en cuenta.
                    </div>
                  )}
                </div>

                {/* Modalidad si hay colchón prudencial activo */}
                {hasActiveCushion && (
                  <div className="flex flex-col gap-1.5">
                    <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-400">
                      Modalidad de reparto
                    </span>
                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        onClick={() => setSweepMode("INHERIT_STRATEGY")}
                        className={`py-2 px-2 rounded-xl text-[11px] font-bold border transition-all ${
                          sweepMode === "INHERIT_STRATEGY"
                            ? "bg-sky-500/20 border-sky-400/50 text-sky-200"
                            : "bg-[#0B1120] border-white/[0.08] text-slate-400"
                        }`}
                      >
                        ✨ Completar estrategia
                      </button>
                      <button
                        type="button"
                        onClick={() => setSweepMode("DEFAULT_SAVINGS")}
                        className={`py-2 px-2 rounded-xl text-[11px] font-bold border transition-all ${
                          sweepMode === "DEFAULT_SAVINGS"
                            ? "bg-sky-500/20 border-sky-400/50 text-sky-200"
                            : "bg-[#0B1120] border-white/[0.08] text-slate-400"
                        }`}
                      >
                        🏦 Repartir en huchas
                      </button>
                    </div>

                    {sweepMode === "INHERIT_STRATEGY" && appliedPrimary?.split_config && (
                      <div className="p-2.5 rounded-xl bg-[#070B12] border border-white/[0.07] text-[11px] text-slate-300 flex flex-col gap-1">
                        <span className="text-[10px] font-bold uppercase text-sky-400">
                          Vista previa proporcional ({STRATEGY_LABEL_MAP[appliedPrimary.strategy_type] || appliedPrimary.strategy_type})
                        </span>
                        {(() => {
                          const sList = appliedPrimary.split_config?.savings || [];
                          const wList = appliedPrimary.split_config?.wants || [];
                          const nList = appliedPrimary.split_config?.needs || [];
                          const tot = [...sList, ...wList, ...nList].reduce((acc, x) => acc + (Number(x.amount) || 0), 0);
                          if (tot <= 0) return null;
                          return (
                            <>
                              {sList.map((x) => {
                                const sh = (Number(x.amount) || 0) / tot;
                                const nm = x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`;
                                return (
                                  <div key={`s-${x.subcategory_id}`} className="flex justify-between">
                                    <span className="truncate pr-2">🔒 {nm} ({Math.round(sh * 100)}%)</span>
                                    <span className="font-mono font-bold text-emerald-300 shrink-0">
                                      {formatEuro(sweepComputation.effAmount * sh)}
                                    </span>
                                  </div>
                                );
                              })}
                              {wList.map((x) => {
                                const sh = (Number(x.amount) || 0) / tot;
                                const nm = x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`;
                                return (
                                  <div key={`w-${x.subcategory_id}`} className="flex justify-between">
                                    <span className="truncate pr-2">🎯 {nm} ({Math.round(sh * 100)}%)</span>
                                    <span className="font-mono font-bold text-amber-300 shrink-0">
                                      {formatEuro(sweepComputation.effAmount * sh)}
                                    </span>
                                  </div>
                                );
                              })}
                              {nList.map((x) => {
                                const sh = (Number(x.amount) || 0) / tot;
                                const nm = x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`;
                                return (
                                  <div key={`n-${x.subcategory_id}`} className="flex justify-between">
                                    <span className="truncate pr-2">🛒 {nm} ({Math.round(sh * 100)}%)</span>
                                    <span className="font-mono font-bold text-emerald-300 shrink-0">
                                      {formatEuro(sweepComputation.effAmount * sh)}
                                    </span>
                                  </div>
                                );
                              })}
                            </>
                          );
                        })()}
                      </div>
                    )}
                  </div>
                )}

                {/* Reparto % libre y selector de Hucha(s) destino */}
                {(!hasActiveCushion || sweepMode === "DEFAULT_SAVINGS") && (
                  <div className="flex flex-col gap-2">
                    {eligibleSweepFunds.length >= 2 && (
                      <div className="flex flex-col gap-1.5">
                        <span className="text-[10.5px] font-bold uppercase tracking-wider text-slate-400">
                          Reparto entre tus huchas
                        </span>
                        <div className="grid grid-cols-4 gap-1">
                          {(
                            [
                              { id: "SINGLE", label: "💯 100%" },
                              { id: "SPLIT_50_50", label: "⚖️ 50/50" },
                              { id: "SPLIT_80_20", label: "✨ 80/20" },
                              { id: "CUSTOM", label: "✏️ Manual" },
                            ] as const
                          ).map((preset) => (
                            <button
                              key={preset.id}
                              type="button"
                              onClick={() => handleSweepSplitPresetChange(preset.id)}
                              className={`py-1.5 px-1 rounded-xl text-[10px] font-extrabold border transition-all active:scale-95 ${
                                sweepSplitPreset === preset.id
                                  ? "bg-indigo-500/20 border-indigo-400/60 text-indigo-200"
                                  : "bg-[#0B1120] border-white/[0.08] text-slate-400"
                              }`}
                            >
                              {preset.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {sweepSplitPreset === "SINGLE" ? (
                      <div className="flex flex-col gap-1">
                        <label className="text-[10.5px] font-bold uppercase tracking-wider text-slate-400">
                          Hucha Destino
                        </label>
                        <select
                          value={sweepTargetSubId}
                          onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                            setSweepTargetSubId(Number(e.target.value))
                          }
                          className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2.5 text-xs font-bold text-slate-100 focus:outline-none focus:border-emerald-500/60"
                        >
                          {eligibleSweepFunds.map((s) => (
                            <option key={s.id} value={s.id}>
                              {formatSweepFundLabel(s)}
                            </option>
                          ))}
                        </select>
                      </div>
                    ) : (
                      <div className="flex flex-col gap-2 p-2.5 rounded-xl bg-[#070B12] border border-white/[0.08]">
                        {sweepSplitRows.map((row, rIdx) => {
                          const allocPreview = buildSweepAllocations(
                            sweepComputation.effAmount,
                            sweepSplitRows
                          )[rIdx];
                          return (
                            <div key={`sw-row-${rIdx}`} className="flex flex-col gap-1">
                              <div className="flex items-center gap-1.5">
                                <select
                                  value={row.subId}
                                  onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                                    const val = Number(e.target.value);
                                    setSweepSplitRows((prev) =>
                                      prev.map((it, i) => (i === rIdx ? { ...it, subId: val } : it))
                                    );
                                  }}
                                  className="flex-1 min-w-0 bg-[#0B1120] border border-white/[0.12] rounded-lg px-2 py-2 text-[11px] font-bold text-slate-100 focus:outline-none focus:border-indigo-400/60"
                                >
                                  {eligibleSweepFunds.map((s) => (
                                    <option key={s.id} value={s.id}>
                                      {formatSweepFundLabel(s)}
                                    </option>
                                  ))}
                                </select>
                                {sweepSplitPreset === "CUSTOM" ? (
                                  <div className="flex items-center gap-1 shrink-0">
                                    <input
                                      type="number"
                                      inputMode="decimal"
                                      min="1"
                                      max="99"
                                      step="1"
                                      value={row.pct}
                                      onChange={(e: ChangeEvent<HTMLInputElement>) => {
                                        const val = parseFloat(e.target.value);
                                        setSweepSplitRows((prev) =>
                                          prev.map((it, i) =>
                                            i === rIdx
                                              ? { ...it, pct: Number.isFinite(val) ? val : 0 }
                                              : it
                                          )
                                        );
                                      }}
                                      className="w-14 bg-[#0B1120] border border-white/[0.12] rounded-lg px-1.5 py-2 text-[11px] font-mono font-bold text-slate-100 text-right focus:outline-none focus:border-indigo-400/60"
                                    />
                                    <span className="text-[11px] font-bold text-slate-400">%</span>
                                  </div>
                                ) : (
                                  <span className="px-2 py-1 rounded-lg bg-indigo-500/15 border border-indigo-500/30 text-[10.5px] font-mono font-black text-indigo-200 shrink-0">
                                    {row.pct}%
                                  </span>
                                )}
                                {sweepSplitPreset === "CUSTOM" && sweepSplitRows.length > 2 && (
                                  <button
                                    type="button"
                                    onClick={() => handleRemoveSweepSplitRow(rIdx)}
                                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 shrink-0"
                                    title="Quitar fila"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                )}
                              </div>
                              <div className="text-[10px] font-mono text-emerald-300 text-right pr-1">
                                {formatEuro(allocPreview?.amount || 0)}
                              </div>
                            </div>
                          );
                        })}

                        {sweepSplitPreset === "CUSTOM" &&
                          sweepSplitRows.length < Math.min(4, eligibleSweepFunds.length) && (
                            <button
                              type="button"
                              onClick={handleAddSweepSplitRow}
                              className="w-full py-1.5 rounded-lg bg-slate-900 border border-dashed border-white/[0.15] text-[10.5px] font-bold text-slate-300 flex items-center justify-center gap-1 active:scale-95"
                            >
                              <Plus className="w-3 h-3" />
                              <span>Añadir hucha (máx. 4)</span>
                            </button>
                          )}

                        <div
                          className={`text-[10.5px] font-bold px-2 py-1 rounded-lg text-center ${
                            sweepSplitValidation.isValid
                              ? "bg-emerald-500/10 text-emerald-300 border border-emerald-500/25"
                              : "bg-amber-500/10 text-amber-300 border border-amber-500/30"
                          }`}
                        >
                          {!sweepSplitValidation.isUnique
                            ? "⚠️ Elige una hucha distinta en cada fila"
                            : sweepSplitValidation.isValid
                            ? "✅ Suma completa: 100.0%"
                            : `⚠️ Suma actual: ${sweepSplitValidation.sumPct.toFixed(1)}% (debe ser 100%)`}
                        </div>
                      </div>
                    )}

                    {!report.is_emergency_fund_completed &&
                      (data.reserve_wants_subcategories || []).length > 0 && (
                        <span className="text-[10.5px] text-amber-300/90 leading-snug">
                          🛡️ Huchas de Deseos ocultas hasta completar tu Fondo de Emergencia (Principio 8).
                        </span>
                      )}
                  </div>
                )}

                <button
                  type="button"
                  disabled={
                    !canMutate ||
                    sweepComputation.effAmount <= 0 ||
                    (requiresSweepConfirmation && !confirmDirectSweep) ||
                    (!(hasActiveCushion && sweepMode === "INHERIT_STRATEGY") &&
                      sweepSplitPreset !== "SINGLE" &&
                      !sweepSplitValidation.isValid)
                  }
                  onClick={handleExecuteSweep}
                  className="w-full py-3 px-4 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black text-xs flex items-center justify-center gap-2 active:scale-[0.98] disabled:opacity-45 disabled:cursor-not-allowed shadow-[0_0_14px_rgba(16,185,129,0.28)]"
                >
                  <Zap className="w-4 h-4 fill-current" />
                  <span>
                    {submitting
                      ? "Ejecutando barrido..."
                      : !(hasActiveCushion && sweepMode === "INHERIT_STRATEGY") &&
                        sweepSplitPreset !== "SINGLE"
                      ? `Ejecutar Reparto (${formatEuro(sweepComputation.effAmount)})`
                      : `Ejecutar Barrido (${formatEuro(sweepComputation.effAmount)})`}
                  </span>
                </button>
              </div>
            )}

            {/* Ventana abierta pero saldo <= 5 € */}
            {data.is_sweep_allowed && !data.is_sweep_ready && !appliedSweep && (
              <div className="p-3.5 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-xs text-slate-300 flex items-center gap-2.5">
                <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
                <span>
                  No queda saldo suficiente (&gt; 5,00 €) pendiente de barrer en {displayMonthLabel}.
                </span>
              </div>
            )}

            {/* Estado de Barrido Ya Ejecutado + Deshacer */}
            {appliedSweep && (
              <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/35 flex flex-col gap-2.5">
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-black text-emerald-300">
                      Barrido Ejecutado ({formatEuro(appliedSweep.allocated_amount)})
                    </div>
                    <div className="text-[11px] text-slate-300 mt-0.5">
                      Modalidad:{" "}
                      <strong>
                        {appliedSweep.strategy_type === "INHERIT_STRATEGY"
                          ? "Continuidad de Estrategia"
                          : appliedSweep.strategy_type === "CUSTOM_SPLIT"
                          ? "Reparto % entre varias huchas"
                          : "100% a una Hucha"}
                      </strong>
                    </div>
                    {appliedSweep.split_config && (
                      <div className="mt-2 flex flex-col gap-1 text-[11px] text-slate-200 bg-[#070B12]/70 rounded-xl p-2 border border-white/[0.06]">
                        {(appliedSweep.split_config.savings || []).map((x) => (
                          <div key={`sw-s-${x.subcategory_id}`} className="flex justify-between">
                            <span className="truncate pr-2">
                              🔒 {x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`}
                            </span>
                            <span className="font-mono font-bold text-emerald-300 shrink-0">
                              {formatEuro(x.amount)}
                            </span>
                          </div>
                        ))}
                        {(appliedSweep.split_config.wants || []).map((x) => (
                          <div key={`sw-w-${x.subcategory_id}`} className="flex justify-between">
                            <span className="truncate pr-2">
                              🎯 {x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`}
                            </span>
                            <span className="font-mono font-bold text-amber-300 shrink-0">
                              {formatEuro(x.amount)}
                            </span>
                          </div>
                        ))}
                        {(appliedSweep.split_config.needs || []).map((x) => (
                          <div key={`sw-n-${x.subcategory_id}`} className="flex justify-between">
                            <span className="truncate pr-2">
                              🛒 {x.name || subNameLookup.get(x.subcategory_id) || `Subcat ${x.subcategory_id}`}
                            </span>
                            <span className="font-mono font-bold text-emerald-300 shrink-0">
                              {formatEuro(x.amount)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {!confirmUndoSweep ? (
                  <button
                    type="button"
                    disabled={!canMutate}
                    onClick={() => setConfirmUndoSweep(true)}
                    className="w-full py-2 px-3 rounded-xl bg-slate-900/90 hover:bg-slate-800 border border-white/[0.12] text-slate-200 text-xs font-bold flex items-center justify-center gap-1.5 active:scale-[0.98] disabled:opacity-45"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    <span>Deshacer Barrido</span>
                  </button>
                ) : (
                  <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 flex flex-col gap-2">
                    <span className="text-[11px] text-rose-200 leading-snug">
                      ¿Revertir el barrido? El dinero volverá a Sin Asignar y se restaurará el Fondo de Emergencia y el colchón previo si existía.
                    </span>
                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        onClick={() => setConfirmUndoSweep(false)}
                        className="py-1.5 rounded-lg bg-slate-900 border border-white/[0.1] text-slate-300 text-[11px] font-bold"
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        disabled={!canMutate}
                        onClick={() => handleRevertStrategy("MONTH_END_SWEEP", "Barrido")}
                        className="py-1.5 rounded-lg bg-rose-500 text-white text-[11px] font-black"
                      >
                        Sí, deshacer
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* ================================================================= */}
        {/* PESTAÑA 2: PAUTAS 50/30/20 (PARIDAD COMPLETA SPEC 008 — OPCIÓN 2A) */}
        {/* ================================================================= */}
        {data && report && !report.is_empty_month && activeTab === "guidelines" && (
          <div className="flex flex-col gap-3">
            {/* Cabecera semáforo del ciclo (limpia, sin chip técnico 🛡️ X.X/Ym) */}
            {(() => {
              const pal = severityPalette(report.status_severity);
              return (
                <div className={`p-3.5 rounded-2xl border ${pal.border} ${pal.bg} flex flex-col gap-2`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className={`text-xs font-black uppercase tracking-wide ${pal.text}`}>
                      {report.overall_status}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 text-[11px] text-slate-200 font-mono">
                    <div className="bg-[#070B12]/60 rounded-lg px-2 py-1 flex justify-between">
                      <span className="text-slate-400 font-sans">Ingresos</span>
                      <span className="font-bold">{formatEuro(report.real_income)}</span>
                    </div>
                    <div className="bg-[#070B12]/60 rounded-lg px-2 py-1 flex justify-between">
                      <span className="text-slate-400 font-sans">Ahorro</span>
                      <span className="font-bold text-indigo-300">{report.savings_rate.toFixed(1)}%</span>
                    </div>
                    <div className="bg-[#070B12]/60 rounded-lg px-2 py-1 flex justify-between">
                      <span className="text-slate-400 font-sans">Neces.</span>
                      <span className="font-bold text-emerald-300">{formatEuro(report.real_needs)}</span>
                    </div>
                    <div className="bg-[#070B12]/60 rounded-lg px-2 py-1 flex justify-between">
                      <span className="text-slate-400 font-sans">Deseos</span>
                      <span className="font-bold text-amber-300">{formatEuro(report.real_wants)}</span>
                    </div>
                  </div>
                  {!report.is_emergency_fund_completed && (
                    <div className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-xl px-2.5 py-1.5 leading-snug">
                      🛡️ Fondo de Emergencia en construcción: las estrategias priorizan completarlo.
                    </div>
                  )}
                </div>
              );
            })()}

            {/* Recortes compensatorios activos sobre el tope del 30% en ESTE ciclo */}
            {(data.current_month_target_adjustments?.items || []).length > 0 && (
              <div className="p-3 rounded-2xl bg-amber-500/10 border border-amber-500/35 flex flex-col gap-2">
                <div className="text-[11px] font-black text-amber-300">
                  🎯 Tope 30% ajustado en {displayMonthLabel} (-{formatEuro(data.current_month_target_adjustments.wants_adjustment)})
                </div>
                {data.current_month_target_adjustments.items.map((adj) => (
                  <div
                    key={adj.id}
                    className="flex items-center justify-between gap-2 text-[11px] bg-[#070B12]/70 rounded-xl px-2.5 py-1.5"
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-slate-200 truncate">
                        -{formatEuro(adj.amount)} {adj.source_month ? `(desde ${formatMonthLabelEs(adj.source_month)})` : ""}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={!canMutate}
                      onClick={() => handleDeleteTargetAdjustment(adj.id)}
                      className="px-2 py-1 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 text-[10px] font-bold flex items-center gap-1 shrink-0 disabled:opacity-45"
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>Anular</span>
                    </button>
                  </div>
                ))}
              </div>
            )}

            {/* Tarjetas por cada pauta activa */}
            {visibleGuidelines.map((g, gIdx) => {
              const pal = severityPalette(g.severity);
              const isAppliedCard =
                (g.title.includes("Optimizado") ||
                  g.title.includes("Colchón Prudencial") ||
                  g.title.includes("Asignado")) &&
                g.strategies.length === 0;
              const availAlloc = g.available_allocation_amount;
              const isLiquidityBlocked = availAlloc != null && availAlloc <= 5.0;
              const baseOperable =
                availAlloc != null ? Math.min(g.delta_amount, availAlloc) : g.delta_amount;
              const effSurplusAmt =
                Math.round(baseOperable * (surplusIsPartial ? 0.5 : 1.0) * 100) / 100;

              return (
                <div
                  key={`${g.scenario_type}-${gIdx}`}
                  className={`p-3.5 rounded-2xl bg-[#0F172A] border ${pal.border} flex flex-col gap-2.5 shadow-sm`}
                >
                  <div>
                    <div className={`text-xs font-black leading-snug ${isAppliedCard ? "text-emerald-300" : pal.text}`}>
                      {isAppliedCard ? "✅ " : ""}
                      {maskEurosInText(g.title, isPrivacyMode)}
                    </div>
                    <p className="text-[11.5px] text-slate-300 leading-relaxed mt-1">
                      {maskEurosInText(g.summary_headline, isPrivacyMode)}
                    </p>
                    <div className="mt-2 p-2 rounded-xl bg-[#070B12]/70 border border-white/[0.06] text-[10.5px] text-slate-300 flex items-start gap-1.5">
                      <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{maskEurosInText(g.emergency_fund_rule, isPrivacyMode)}</span>
                    </div>
                  </div>

                  {/* Botón Deshacer Estrategia cuando ya está aplicada */}
                  {isAppliedCard && (
                    confirmUndoScenario === g.scenario_type ? (
                      <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 flex flex-col gap-2">
                        <span className="text-[11px] text-rose-200">
                          ¿Deshacer esta estrategia? Se eliminarán las transacciones creadas y se restaurará el Fondo de Emergencia.
                        </span>
                        <div className="grid grid-cols-2 gap-1.5">
                          <button
                            type="button"
                            onClick={() => setConfirmUndoScenario(null)}
                            className="py-1.5 rounded-lg bg-slate-900 border border-white/[0.1] text-slate-300 text-[11px] font-bold"
                          >
                            Cancelar
                          </button>
                          <button
                            type="button"
                            disabled={!canMutate}
                            onClick={() => handleRevertStrategy(g.scenario_type, "Estrategia")}
                            className="py-1.5 rounded-lg bg-rose-500 text-white text-[11px] font-black"
                          >
                            Sí, deshacer
                          </button>
                        </div>
                      </div>
                    ) : (
                      <button
                        type="button"
                        disabled={!canMutate}
                        onClick={() => setConfirmUndoScenario(g.scenario_type)}
                        className="w-full py-2 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 border border-white/[0.12] text-slate-200 text-xs font-bold flex items-center justify-center gap-1.5 disabled:opacity-45"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                        <span>Deshacer Estrategia</span>
                      </button>
                    )
                  )}

                  {/* Jerarquía de compensación (Déficits) */}
                  {g.compensation_hierarchy && g.compensation_hierarchy.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Jerarquía de Compensación
                      </span>
                      {g.compensation_hierarchy.map((step) => (
                        <div
                          key={step.priority}
                          className={`p-2 rounded-xl border text-[11px] ${
                            step.can_touch_emergency_fund
                              ? "bg-rose-500/10 border-rose-500/30 text-rose-200"
                              : "bg-[#070B12]/70 border-white/[0.07] text-slate-300"
                          }`}
                        >
                          <div className="flex justify-between font-bold">
                            <span>
                              {step.priority}º {step.source_block}
                            </span>
                            <span className="font-mono">{formatEuro(step.amount)}</span>
                          </div>
                          <div className="text-[10.5px] opacity-90 mt-0.5">
                            {maskEurosInText(step.action_text, isPrivacyMode)}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Acciones Interactivas: NEEDS_SURPLUS */}
                  {g.scenario_type === "NEEDS_SURPLUS" && g.strategies.length > 0 && (
                    <div className="flex flex-col gap-2.5 pt-1 border-t border-white/[0.06]">
                      {availAlloc != null && isLiquidityBlocked && (
                        <div className="p-2.5 rounded-xl bg-slate-900 border border-white/[0.1] text-[11px] text-slate-300 flex items-start gap-2">
                          <Lock className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                          <span>
                            {appliedSweep
                              ? `Liquidez ya liquidada por el Barrido (${formatEuro(availAlloc)} libre). Deshaz el barrido primero para aplicar otra estrategia.`
                              : `Sin liquidez libre suficiente (${formatEuro(availAlloc)} sin asignar).`}
                          </span>
                        </div>
                      )}

                      {availAlloc != null && !isLiquidityBlocked && g.absorbed_amount > 0.01 && (
                        <div className="p-2 rounded-xl bg-sky-500/10 border border-sky-500/25 text-[10.5px] text-sky-200">
                          Disponible operable tras otros gastos: <strong>{formatEuro(availAlloc)}</strong>
                        </div>
                      )}

                      {g.wants_excess_amount > 0.01 && (
                        <div className="p-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[10.5px] text-amber-200">
                          ⚠️ Deseos ya excedidos (+{formatEuro(g.wants_excess_amount)}): prioriza FIRE o Sinking Fund.
                        </div>
                      )}

                      {/* Modalidad 100% vs 50% Colchón */}
                      <div className="grid grid-cols-2 gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSurplusIsPartial(false)}
                          className={`py-1.5 px-2 rounded-xl text-[11px] font-bold border ${
                            !surplusIsPartial
                              ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-200"
                              : "bg-[#070B12] border-white/[0.08] text-slate-400"
                          }`}
                        >
                          100% Total ({formatEuro(baseOperable)})
                        </button>
                        <button
                          type="button"
                          onClick={() => setSurplusIsPartial(true)}
                          className={`py-1.5 px-2 rounded-xl text-[11px] font-bold border ${
                            surplusIsPartial
                              ? "bg-sky-500/20 border-sky-400/50 text-sky-200"
                              : "bg-[#070B12] border-white/[0.08] text-slate-400"
                          }`}
                        >
                          50% Colchón ({formatEuro(baseOperable * 0.5)})
                        </button>
                      </div>

                      {/* Pestañas de Estrategia: FIRE | Sinking | 80/20 */}
                      <div className="grid grid-cols-3 gap-1 p-1 rounded-xl bg-[#070B12] border border-white/[0.07]">
                        {(
                          [
                            { id: "FIRE", label: "🚀 FIRE" },
                            { id: "SINKING_FUND", label: "🎯 Sinking" },
                            { id: "HYBRID_80_20", label: "✨ 80/20" },
                          ] as const
                        ).map((tab) => (
                          <button
                            key={tab.id}
                            type="button"
                            onClick={() => setSurplusStrategyTab(tab.id)}
                            className={`py-1.5 rounded-lg text-[11px] font-extrabold transition-all ${
                              surplusStrategyTab === tab.id
                                ? "bg-indigo-500/25 text-indigo-200 border border-indigo-400/40"
                                : "text-slate-400 border border-transparent"
                            }`}
                          >
                            {tab.label}
                          </button>
                        ))}
                      </div>

                      {/* Contenido de Estrategia elegida */}
                      {surplusStrategyTab === "FIRE" && (
                        <div className="flex flex-col gap-2">
                          <div className="text-[11px] text-slate-300">
                            100% ({formatEuro(effSurplusAmt)}) directo a Ahorro/Inversión.
                          </div>
                          {!report.is_emergency_fund_completed ? (
                            <div className="text-[10.5px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-xl p-2">
                              🔒 Fondo de Emergencia incompleto: destino fijado al Fondo de Emergencia por salvaguarda.
                            </div>
                          ) : (
                            <select
                              value={fireTargetSubId}
                              onChange={(e: ChangeEvent<HTMLSelectElement>) => setFireTargetSubId(Number(e.target.value))}
                              className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                            >
                              {data.savings_subcategories.map((s) => (
                                <option key={s.id} value={s.id}>
                                  {s.name}
                                </option>
                              ))}
                            </select>
                          )}
                          <button
                            type="button"
                            disabled={!canMutate || isLiquidityBlocked || effSurplusAmt <= 0}
                            onClick={() => handleApplyNeedsSurplus(g)}
                            className="w-full py-2.5 rounded-xl bg-emerald-500 text-slate-950 font-black text-xs disabled:opacity-40"
                          >
                            ⚡ Aplicar FIRE ({formatEuro(effSurplusAmt)})
                          </button>
                        </div>
                      )}

                      {surplusStrategyTab === "SINKING_FUND" && (
                        <div className="flex flex-col gap-2">
                          <div className="text-[11px] text-slate-300">
                            50% Medio Plazo ({formatEuro(effSurplusAmt * 0.5)}) + 50% Largo Plazo ({formatEuro(effSurplusAmt * 0.5)}).
                          </div>
                          <div className="flex flex-col gap-1.5">
                            <label className="text-[10px] font-bold text-slate-400">Medio Plazo (50%)</label>
                            <select
                              value={sinkingMedSubId}
                              onChange={(e: ChangeEvent<HTMLSelectElement>) => setSinkingMedSubId(Number(e.target.value))}
                              className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                            >
                              {data.savings_subcategories.map((s) => (
                                <option key={s.id} value={s.id}>
                                  {s.name}
                                </option>
                              ))}
                            </select>
                            <label className="text-[10px] font-bold text-slate-400">Largo Plazo (50%)</label>
                            <select
                              value={sinkingLongSubId}
                              onChange={(e: ChangeEvent<HTMLSelectElement>) => setSinkingLongSubId(Number(e.target.value))}
                              className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                            >
                              {data.savings_subcategories.map((s) => (
                                <option key={s.id} value={s.id}>
                                  {s.name}
                                </option>
                              ))}
                            </select>
                          </div>
                          <button
                            type="button"
                            disabled={!canMutate || isLiquidityBlocked || effSurplusAmt <= 0}
                            onClick={() => handleApplyNeedsSurplus(g)}
                            className="w-full py-2.5 rounded-xl bg-indigo-500 text-white font-black text-xs disabled:opacity-40"
                          >
                            ⚡ Aplicar Sinking Fund ({formatEuro(effSurplusAmt)})
                          </button>
                        </div>
                      )}

                      {surplusStrategyTab === "HYBRID_80_20" && (
                        <div className="flex flex-col gap-2">
                          <div className="text-[11px] text-slate-300">
                            80% Ahorro ({formatEuro(effSurplusAmt * 0.8)}) + 20% Huchas de Deseos ({formatEuro(effSurplusAmt * 0.2)}).
                          </div>

                          {/* Destino 80% Ahorro */}
                          {!report.is_emergency_fund_completed ? (
                            <div className="text-[10.5px] text-amber-300 bg-amber-500/10 border border-amber-500/25 rounded-xl p-2">
                              🔒 El 80% ({formatEuro(effSurplusAmt * 0.8)}) va al Fondo de Emergencia (en construcción).
                            </div>
                          ) : (
                            <div className="flex flex-col gap-1">
                              <label className="text-[10px] font-bold text-slate-400">
                                Destino Ahorro (80%)
                              </label>
                              <select
                                value={hybridSavSubId}
                                onChange={(e: ChangeEvent<HTMLSelectElement>) => setHybridSavSubId(Number(e.target.value))}
                                className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                              >
                                {data.savings_subcategories.map((s) => (
                                  <option key={s.id} value={s.id}>
                                    {s.name}
                                  </option>
                                ))}
                              </select>
                            </div>
                          )}

                          {/* Destino 20% Huchas de Deseos + Divisor Multi-Hucha */}
                          {data.reserve_wants_subcategories.length === 0 ? (
                            <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-200">
                              🔒 No tienes Huchas/Fondos de Deseos (ej. Hucha de Ocio o Fondo Viajes). Usa FIRE o Sinking Fund.
                            </div>
                          ) : (
                            <div className="flex flex-col gap-2">
                              {data.reserve_wants_subcategories.length >= 2 && (
                                <label className="flex items-center gap-2 text-[11px] font-bold text-slate-200 cursor-pointer select-none">
                                  <input
                                    type="checkbox"
                                    checked={hybridSplitEnabled}
                                    onChange={(e: ChangeEvent<HTMLInputElement>) => {
                                      const next = Boolean(e.target.checked);
                                      setHybridSplitEnabled(next);
                                      if (next && hybridSplits.length < 2) {
                                        handleSplitCountChange(2);
                                      }
                                    }}
                                    className="rounded border-slate-600 bg-slate-900 text-emerald-500 focus:ring-0"
                                  />
                                  <span>Dividir el 20% entre varias huchas de deseos</span>
                                </label>
                              )}

                              {!hybridSplitEnabled ? (
                                <div className="flex flex-col gap-1">
                                  <label className="text-[10px] font-bold text-slate-400">
                                    Hucha / Fondo de Deseos (20%)
                                  </label>
                                  <select
                                    value={hybridSingleWantsId}
                                    onChange={(e: ChangeEvent<HTMLSelectElement>) => setHybridSingleWantsId(Number(e.target.value))}
                                    className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                                  >
                                    {data.reserve_wants_subcategories.map((w) => (
                                      <option key={w.id} value={w.id}>
                                        {w.name}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              ) : (
                                <div className="p-2.5 rounded-xl bg-[#070B12] border border-white/[0.08] flex flex-col gap-2">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="text-[10.5px] font-bold text-slate-300">
                                      Divisiones (máx. {Math.min(4, data.reserve_wants_subcategories.length)})
                                    </span>
                                    <div className="flex items-center gap-1">
                                      {Array.from(
                                        { length: Math.min(4, data.reserve_wants_subcategories.length) - 1 },
                                        (_, i) => i + 2
                                      ).map((n) => (
                                        <button
                                          key={n}
                                          type="button"
                                          onClick={() => handleSplitCountChange(n)}
                                          className={`px-2 py-0.5 rounded-lg text-[11px] font-extrabold border ${
                                            hybridSplitCount === n
                                              ? "bg-amber-500/20 border-amber-400/50 text-amber-200"
                                              : "bg-slate-900 border-white/[0.08] text-slate-400"
                                          }`}
                                        >
                                          {n}
                                        </button>
                                      ))}
                                    </div>
                                  </div>

                                  {hybridSplits.map((sp, spIdx) => (
                                    <div key={spIdx} className="flex items-center gap-1.5">
                                      <select
                                        value={sp.subId}
                                        onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                                          const val = Number(e.target.value);
                                          setHybridSplits((prev) =>
                                            prev.map((row, idx) => (idx === spIdx ? { ...row, subId: val } : row))
                                          );
                                        }}
                                        className="flex-1 min-w-0 bg-slate-900 border border-white/[0.1] rounded-lg px-2 py-1.5 text-[11px] font-bold text-slate-100"
                                      >
                                        {data.reserve_wants_subcategories.map((w) => (
                                          <option key={w.id} value={w.id}>
                                            {w.name}
                                          </option>
                                        ))}
                                      </select>
                                      <select
                                        value={sp.pct}
                                        onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                                          const pctVal = Number(e.target.value);
                                          setHybridSplits((prev) =>
                                            prev.map((row, idx) => (idx === spIdx ? { ...row, pct: pctVal } : row))
                                          );
                                        }}
                                        className="w-16 bg-slate-900 border border-white/[0.1] rounded-lg px-1.5 py-1.5 text-[11px] font-mono font-bold text-amber-300 text-center shrink-0"
                                      >
                                        {[5, 10, 15, 20].map((p) => (
                                          <option key={p} value={p}>
                                            {p}%
                                          </option>
                                        ))}
                                      </select>
                                    </div>
                                  ))}

                                  <div
                                    className={`text-[10.5px] font-bold px-2 py-1 rounded-lg ${
                                      hybridSplitValidation.isValid
                                        ? "bg-emerald-500/15 text-emerald-300"
                                        : "bg-amber-500/15 text-amber-300"
                                    }`}
                                  >
                                    {hybridSplitValidation.isValid
                                      ? `✅ Reparto completado: ${hybridSplitValidation.sumPct.toFixed(1)}% (${formatEuro(effSurplusAmt * 0.2)})`
                                      : `⚠️ La suma debe ser 20.0% (actual: ${hybridSplitValidation.sumPct.toFixed(1)}%)`}
                                  </div>
                                </div>
                              )}
                            </div>
                          )}

                          <button
                            type="button"
                            disabled={
                              !canMutate ||
                              isLiquidityBlocked ||
                              effSurplusAmt <= 0 ||
                              data.reserve_wants_subcategories.length === 0 ||
                              !hybridSplitValidation.isValid
                            }
                            onClick={() => handleApplyNeedsSurplus(g)}
                            className="w-full py-2.5 rounded-xl bg-amber-400 text-slate-950 font-black text-xs disabled:opacity-40"
                          >
                            ⚡ Aplicar 80/20 ({formatEuro(effSurplusAmt)})
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Acciones Interactivas: EXTRAORDINARY_INCOME (Bonus / Paga Extra) */}
                  {g.scenario_type === "EXTRAORDINARY_INCOME" && g.strategies.length > 0 && (
                    <div className="flex flex-col gap-2.5 pt-1 border-t border-white/[0.06]">
                      {availAlloc != null && isLiquidityBlocked && (
                        <div className="p-2 rounded-xl bg-slate-900 border border-white/[0.1] text-[11px] text-slate-300">
                          🔒 Sin liquidez libre suficiente ({formatEuro(availAlloc)}).
                        </div>
                      )}
                      <button
                        type="button"
                        disabled={!canMutate || isLiquidityBlocked || baseOperable <= 0}
                        onClick={() => handleApplyBonus(g, "EF")}
                        className="w-full py-2.5 px-3 rounded-xl bg-emerald-500 text-slate-950 font-black text-xs disabled:opacity-40"
                      >
                        🛡️ {report.is_emergency_fund_completed ? "Reforzar" : "Inyectar al"} Fondo de Emergencia ({formatEuro(baseOperable)})
                      </button>

                      {!report.is_emergency_fund_completed ? (
                        <div className="p-2 rounded-xl bg-amber-500/10 border border-amber-500/25 text-[10.5px] text-amber-200">
                          🔒 Regla Bonus 80/20 bloqueada hasta cubrir los {report.emergency_fund_target_months.toFixed(0)} meses del Fondo de Emergencia.
                        </div>
                      ) : data.reserve_wants_subcategories.length > 0 ? (
                        <div className="p-2.5 rounded-xl bg-[#070B12] border border-white/[0.08] flex flex-col gap-2">
                          <span className="text-[11px] font-bold text-slate-200">
                            🎉 Regla Bonus 80/20 ({formatEuro(baseOperable * 0.8)} Inv. / {formatEuro(baseOperable * 0.2)} Hucha)
                          </span>
                          <select
                            value={bonusInvSubId}
                            onChange={(e: ChangeEvent<HTMLSelectElement>) => setBonusInvSubId(Number(e.target.value))}
                            className="w-full bg-slate-900 border border-white/[0.1] rounded-lg px-2.5 py-1.5 text-xs font-bold text-slate-100"
                          >
                            {data.savings_subcategories.map((s) => (
                              <option key={s.id} value={s.id}>
                                80% · {s.name}
                              </option>
                            ))}
                          </select>
                          <select
                            value={bonusWantsSubId}
                            onChange={(e: ChangeEvent<HTMLSelectElement>) => setBonusWantsSubId(Number(e.target.value))}
                            className="w-full bg-slate-900 border border-white/[0.1] rounded-lg px-2.5 py-1.5 text-xs font-bold text-slate-100"
                          >
                            {data.reserve_wants_subcategories.map((w) => (
                              <option key={w.id} value={w.id}>
                                20% · {w.name}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={!canMutate || isLiquidityBlocked || baseOperable <= 0}
                            onClick={() => handleApplyBonus(g, "BONUS_80_20")}
                            className="w-full py-2 rounded-xl bg-indigo-500 text-white font-black text-xs disabled:opacity-40"
                          >
                            ⚡ Aplicar Bonus 80/20 ({formatEuro(baseOperable)})
                          </button>
                        </div>
                      ) : null}
                    </div>
                  )}

                  {/* Compensación Interactiva: WANTS_DEFICIT (Recorte M+1 o Tope 30%) */}
                  {g.scenario_type === "WANTS_DEFICIT" && (
                    <div className="flex flex-col gap-2 pt-1 border-t border-white/[0.06]">
                      <span className="text-[10.5px] font-extrabold text-amber-300">
                        ⚡ Programar recorte compensatorio en {formatMonthLabelEs(data.next_month_key)}
                      </span>
                      {(g.eligible_compensation_subcategories || []).length > 0 ? (
                        <select
                          value={wantsCompTarget}
                          onChange={(e: ChangeEvent<HTMLSelectElement>) => setWantsCompTarget(e.target.value)}
                          className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                        >
                          {(g.eligible_compensation_subcategories || []).map((e) => (
                            <option key={e.subcategory_id} value={String(e.subcategory_id)}>
                              {e.name} (Fijo: {formatEuro(e.available_budget)})
                            </option>
                          ))}
                          <option value="TARGET_30_PCT">
                            🎯 Tope Global del 30% en {formatMonthLabelEs(data.next_month_key)}
                          </option>
                        </select>
                      ) : (
                        <div className="text-[10.5px] text-slate-300 bg-[#070B12]/70 rounded-xl p-2 border border-white/[0.06]">
                          Ninguna partida fija de Deseos en {formatMonthLabelEs(data.next_month_key)} alcanza{" "}
                          <strong>{formatEuro(g.delta_amount)}</strong>. El recorte se aplicará al{" "}
                          <strong>Tope Global del 30%</strong>.
                        </div>
                      )}
                      <button
                        type="button"
                        disabled={!canMutate || g.delta_amount <= 0}
                        onClick={() => handleCompensateWantsDeficit(g.delta_amount)}
                        className="w-full py-2.5 rounded-xl bg-amber-400 text-slate-950 font-black text-xs disabled:opacity-40"
                      >
                        ⚡ Programar Recorte (-{formatEuro(g.delta_amount)})
                      </button>

                      {/* Ajustes ya programados para M+1 con opción de anular */}
                      {(data.next_month_target_adjustments?.items || []).length > 0 && (
                        <div className="flex flex-col gap-1.5 mt-1">
                          <span className="text-[10px] font-bold uppercase text-slate-400">
                            Recortes programados en {formatMonthLabelEs(data.next_month_key)}
                          </span>
                          {data.next_month_target_adjustments.items.map((adj) => (
                            <div
                              key={adj.id}
                              className="flex items-center justify-between gap-2 text-[11px] bg-[#070B12] rounded-xl px-2.5 py-1.5 border border-white/[0.07]"
                            >
                              <span className="font-mono font-bold text-amber-300">
                                -{formatEuro(adj.amount)} Tope 30%
                              </span>
                              <button
                                type="button"
                                disabled={!canMutate}
                                onClick={() => handleDeleteTargetAdjustment(adj.id)}
                                className="px-2 py-0.5 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 text-[10px] font-bold disabled:opacity-45"
                              >
                                Anular
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Compensación Interactiva: NEEDS_DEFICIT */}
                  {g.scenario_type === "NEEDS_DEFICIT" && (
                    <div className="flex flex-col gap-2 pt-1 border-t border-white/[0.06]">
                      {(g.eligible_compensation_subcategories || []).length > 0 ? (
                        <>
                          <span className="text-[10.5px] font-extrabold text-amber-300">
                            ⚡ Amortiguar con partida fija de Deseos de este ciclo
                          </span>
                          <select
                            value={needsAbsorbSubId}
                            onChange={(e: ChangeEvent<HTMLSelectElement>) => setNeedsAbsorbSubId(Number(e.target.value))}
                            className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2 text-xs font-bold text-slate-100"
                          >
                            {(g.eligible_compensation_subcategories || []).map((e) => (
                              <option key={e.subcategory_id} value={e.subcategory_id}>
                                {e.name} ({formatEuro(e.available_budget)})
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={!canMutate || !needsAbsorbSubId}
                            onClick={() => handleAbsorbNeedsDeficit(g.delta_amount)}
                            className="w-full py-2.5 rounded-xl bg-amber-400 text-slate-950 font-black text-xs disabled:opacity-40"
                          >
                            ⚡ Amortiguar ({formatEuro(g.delta_amount)})
                          </button>
                        </>
                      ) : (
                        <div className="text-[10.5px] text-slate-400">
                          Ninguna partida fija de Deseos en {displayMonthLabel} alcanza {formatEuro(g.delta_amount)}. El desvío se absorbe del ahorro mensual (Línea 2).
                        </div>
                      )}
                    </div>
                  )}

                  {/* Protocolo de Contingencia: INCOME_SHORTFALL */}
                  {g.scenario_type === "INCOME_SHORTFALL" && data.wants_subcategories.length > 0 && (
                    <div className="pt-1 border-t border-white/[0.06]">
                      {!confirmFreezeWants ? (
                        <button
                          type="button"
                          disabled={!canMutate}
                          onClick={() => setConfirmFreezeWants(true)}
                          className="w-full py-2.5 rounded-xl bg-sky-500/20 border border-sky-400/40 text-sky-200 font-black text-xs flex items-center justify-center gap-1.5 disabled:opacity-40"
                        >
                          <Snowflake className="w-4 h-4" />
                          <span>Congelar Deseos Fijos de {displayMonthLabel}</span>
                        </button>
                      ) : (
                        <div className="p-2.5 rounded-xl bg-sky-500/15 border border-sky-400/40 flex flex-col gap-2">
                          <span className="text-[11px] text-sky-100">
                            ¿Fijar a 0,00 € todas las partidas fijas de Deseos en {displayMonthLabel}?
                          </span>
                          <div className="grid grid-cols-2 gap-1.5">
                            <button
                              type="button"
                              onClick={() => setConfirmFreezeWants(false)}
                              className="py-1.5 rounded-lg bg-slate-900 border border-white/[0.1] text-slate-300 text-[11px] font-bold"
                            >
                              Cancelar
                            </button>
                            <button
                              type="button"
                              disabled={!canMutate}
                              onClick={handleFreezeWants}
                              className="py-1.5 rounded-lg bg-sky-500 text-slate-950 text-[11px] font-black"
                            >
                              Sí, congelar
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Recomendación operativa (HIGH_UNASSIGNED / OPTIMAL) */}
                  {(g.scenario_type === "HIGH_UNASSIGNED" || g.scenario_type === "OPTIMAL") &&
                    g.key_recommendation && (
                      <div className="text-[11px] text-slate-300 bg-[#070B12]/60 rounded-xl p-2 border border-white/[0.06]">
                        💡 {maskEurosInText(g.key_recommendation, isPrivacyMode)}
                      </div>
                    )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
