import { ChangeEvent, TouchEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRightLeft,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Clock,
  Plus,
  Settings,
  ShieldAlert,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
  X,
  Zap,
} from "lucide-react";
import {
  MobileMonthlySummary,
  MobileTransaction,
  PersonalFundItem,
  PersonalFundLedgerEvent,
  PersonalFundMovementItem,
  QueuedFundMovement,
} from "../types";
import {
  formatDateDisplay,
  formatEuro,
  getLocalDateString,
  parseDecimalInput,
  triggerHaptic,
} from "../utils/formatters";
import { extractHashtagsFromDescription } from "../utils/tags";
import { computeFundPaceMetrics } from "../utils/fundAnalytics";
import { usePrivacyMode } from "../context/PrivacyContext";
import { FundEvolutionChart } from "./FundEvolutionChart";

interface FundDetailModalProps {
  fund: PersonalFundItem;
  allFunds: PersonalFundItem[];
  ledgerEvents: PersonalFundLedgerEvent[];
  appStartDate?: string | null;
  serverMovements: PersonalFundMovementItem[];
  queuedMovements: QueuedFundMovement[];
  monthlySummary?: MobileMonthlySummary | null;
  monthlySummariesMap?: Record<string, MobileMonthlySummary>;
  isServerOnline: boolean;
  onClose: () => void;
  onContributeFund: (tx: MobileTransaction) => void;
  onDeleteFund: (
    subcategoryId: number
  ) => Promise<{ ok: boolean; message?: string; errorMessage?: string }>;
  onQueueMovement: (
    payload: Omit<QueuedFundMovement, "event_id" | "created_at_utc" | "status">
  ) => void;
  onDismissQueueItem: (eventId: string) => void;
  onDeleteServerMovement: (mov: PersonalFundMovementItem) => Promise<void> | void;
}

const PANES = [
  { key: "actions", label: "Acciones", icon: Zap },
  { key: "evolution", label: "Evolución", icon: TrendingUp },
  { key: "breakdown", label: "Desglose", icon: BarChart3 },
] as const;

type ActionKind = "contribute" | "withdraw" | "transfer" | "goal";
type FundBlockKey = "NEEDS" | "WANTS" | "SAVINGS";

const FUND_BLOCK_OPTIONS: ReadonlyArray<{ key: FundBlockKey; label: string }> = [
  { key: "NEEDS", label: "🛒 Necesidades" },
  { key: "WANTS", label: "🏖️ Deseos" },
  { key: "SAVINGS", label: "💎 Ahorro" },
];

const LEDGER_LABELS: Record<string, { badge: string; tone: string }> = {
  ADJUSTMENT: { badge: "🔧 Saldo inicial / ajuste", tone: "text-slate-300" },
  BUDGET: { badge: "📅 Presupuesto ciclo", tone: "text-sky-300" },
  CONTRIBUTION: { badge: "➕ Aportación", tone: "text-emerald-300" },
  TRANSFER_IN: { badge: "📥 Traspaso recibido", tone: "text-sky-300" },
  TRANSFER_OUT: { badge: "📤 Traspaso enviado", tone: "text-amber-300" },
  WITHDRAWAL: { badge: "💸 Retirada", tone: "text-rose-300" },
  RESET: { badge: "🧹 Puesta a 0 €", tone: "text-rose-300" },
};

export const FundDetailModal = ({
  fund,
  allFunds,
  ledgerEvents,
  appStartDate,
  serverMovements,
  queuedMovements,
  monthlySummary,
  monthlySummariesMap,
  isServerOnline,
  onClose,
  onContributeFund,
  onDeleteFund,
  onQueueMovement,
  onDismissQueueItem,
  onDeleteServerMovement,
}: FundDetailModalProps) => {
  usePrivacyMode();
  const [paneIndex, setPaneIndex] = useState(0);
  const [activeAction, setActiveAction] = useState<ActionKind>("contribute");
  const [amountInput, setAmountInput] = useState("");
  const [dateInput, setDateInput] = useState(() => getLocalDateString());
  const [descInput, setDescInput] = useState("");
  const [toBlock, setToBlock] = useState<FundBlockKey>(() => {
    const others = allFunds.filter((f) => f.subcategory_id !== fund.subcategory_id);
    const sameBlock = others.find((f) => f.category_block === fund.category_block);
    const first = sameBlock || others[0];
    if (first?.category_block === "NEEDS" || first?.category_block === "WANTS" || first?.category_block === "SAVINGS") {
      return first.category_block;
    }
    return "SAVINGS";
  });
  const [toFundId, setToFundId] = useState<number>(() => {
    const others = allFunds.filter((f) => f.subcategory_id !== fund.subcategory_id);
    const sameBlock = others.find((f) => f.category_block === fund.category_block);
    const first = sameBlock || others[0];
    return first ? first.subcategory_id : 0;
  });
  const [goalInput, setGoalInput] = useState(() =>
    fund.target_amount && fund.target_amount > 0 ? String(fund.target_amount) : ""
  );
  const [formError, setFormError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [justCelebrated, setJustCelebrated] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [confirmDeleteStep, setConfirmDeleteStep] = useState(false);
  const [deletingFund, setDeletingFund] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const touchStartXRef = useRef<number | null>(null);

  const canManageDelete = !fund.is_default_fund && !fund.is_emergency_fund;
  const hasPendingQueueForFund = useMemo(
    () =>
      queuedMovements.some(
        (m) =>
          m.status === "PENDING_SYNC" &&
          (m.subcategory_id === fund.subcategory_id || m.to_subcategory_id === fund.subcategory_id)
      ),
    [queuedMovements, fund.subcategory_id]
  );

  const isSavings = fund.category_block === "SAVINGS";
  const isWants = fund.category_block === "WANTS";
  const target = fund.target_amount && fund.target_amount > 0 ? fund.target_amount : 0;
  const isCompleted = target > 0 && fund.available_balance >= target;
  const progressPct = Math.min(100, Math.max(0, Number(fund.progress_percentage || 0)));
  const remainingToGoal = target > 0 ? Math.max(0, Math.round((target - fund.available_balance) * 100) / 100) : 0;

  const accentText = isSavings
    ? "text-sky-400"
    : isWants
    ? "text-amber-400"
    : "text-emerald-400";
  const accentBgSoft = isSavings
    ? "bg-sky-500/15"
    : isWants
    ? "bg-amber-500/15"
    : "bg-emerald-500/15";
  const accentBorder = isSavings
    ? "border-sky-500/40"
    : isWants
    ? "border-amber-500/40"
    : "border-emerald-500/40";
  const accentDot = isSavings
    ? "bg-sky-400"
    : isWants
    ? "bg-amber-400"
    : "bg-emerald-400";
  const accentBar = isCompleted
    ? "bg-gradient-to-r from-emerald-400 to-teal-300"
    : isSavings
    ? "bg-sky-400"
    : isWants
    ? "bg-amber-400"
    : "bg-emerald-400";
  const blockLabel = isSavings
    ? "Ahorro (20%)"
    : isWants
    ? "Deseos (30%)"
    : "Necesidades (50%)";

  // Mantener meta sincronizada si cambia externamente
  useEffect(() => {
    if (activeAction === "goal") {
      setGoalInput(fund.target_amount && fund.target_amount > 0 ? String(fund.target_amount) : "");
    }
  }, [fund.target_amount, activeAction]);

  // Otros fondos disponibles para Traspasar agrupados por categoría (Necesidades / Deseos / Ahorro)
  const otherFunds = useMemo(
    () => allFunds.filter((f) => f.subcategory_id !== fund.subcategory_id),
    [allFunds, fund.subcategory_id]
  );

  const availableTargetBlocks = useMemo(
    () =>
      FUND_BLOCK_OPTIONS.filter((opt) =>
        otherFunds.some((f) => f.category_block === opt.key)
      ),
    [otherFunds]
  );

  const filteredTargetFunds = useMemo(
    () => otherFunds.filter((f) => f.category_block === toBlock),
    [otherFunds, toBlock]
  );

  useEffect(() => {
    if (availableTargetBlocks.length === 0) return;
    if (!availableTargetBlocks.some((b) => b.key === toBlock)) {
      const nextBlock = availableTargetBlocks[0].key;
      setToBlock(nextBlock);
      const nextFirst = otherFunds.find((f) => f.category_block === nextBlock);
      setToFundId(nextFirst ? nextFirst.subcategory_id : 0);
      return;
    }
    if (!filteredTargetFunds.some((f) => f.subcategory_id === toFundId)) {
      setToFundId(filteredTargetFunds[0]?.subcategory_id ?? 0);
    }
  }, [availableTargetBlocks, filteredTargetFunds, otherFunds, toBlock, toFundId]);

  // Aviso preventivo del techo del 30% de Deseos al usar + Aportar en una hucha de Deseos
  const parsedContributeAmt = activeAction === "contribute" ? parseDecimalInput(amountInput) : 0;
  const txMonth = (dateInput || getLocalDateString()).slice(0, 7);
  const activeCycleSummary =
    monthlySummariesMap?.[txMonth] || (monthlySummary?.month === txMonth ? monthlySummary : null);
  const wantsBudget = activeCycleSummary?.wants?.budget || 0;
  const currentWantsSpent = activeCycleSummary?.wants?.spent || 0;
  const wantsOverLimitWarning =
    isWants &&
    activeAction === "contribute" &&
    parsedContributeAmt > 0 &&
    wantsBudget > 0 &&
    currentWantsSpent + parsedContributeAmt > wantsBudget;

  // Historial exclusivo de esta hucha (orden descendente para lectura en Desglose)
  const fundLedgerDesc = useMemo(() => {
    return [...(ledgerEvents || [])]
      .filter((ev) => ev.subcategory_id === fund.subcategory_id)
      .reverse();
  }, [ledgerEvents, fund.subcategory_id]);

  const serverMovementById = useMemo(() => {
    const map = new Map<number, PersonalFundMovementItem>();
    serverMovements.forEach((m) => map.set(m.id, m));
    return map;
  }, [serverMovements]);

  const pendingFundEventsByKey = useMemo(() => {
    const map = new Map<string, QueuedFundMovement>();
    queuedMovements.forEach((m) => {
      if (m.status === "PENDING_SYNC") {
        map.set(m.event_id, m);
      }
    });
    return map;
  }, [queuedMovements]);

  const paceMetrics = useMemo(
    () => computeFundPaceMetrics(fund, ledgerEvents),
    [fund, ledgerEvents]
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

  const switchAction = (next: ActionKind) => {
    setActiveAction(next);
    setFormError(null);
    setActionSuccess(null);
    if (next === "goal") {
      setGoalInput(fund.target_amount && fund.target_amount > 0 ? String(fund.target_amount) : "");
    } else {
      setAmountInput("");
      setDescInput("");
      setDateInput(getLocalDateString());
    }
  };

  const triggerGoalCelebrationIfCrossed = (prevBalance: number, nextBalance: number, effTarget: number) => {
    if (effTarget > 0 && prevBalance < effTarget && nextBalance >= effTarget) {
      triggerHaptic(35);
      setJustCelebrated(true);
      setTimeout(() => setJustCelebrated(false), 4500);
    }
  };

  const handleSubmitAction = () => {
    setFormError(null);
    setActionSuccess(null);

    if (activeAction === "contribute") {
      const amt = parseDecimalInput(amountInput);
      if (amt <= 0) {
        setFormError("Introduce un importe mayor que 0,00 €.");
        return;
      }
      const roundedAmt = Math.round(amt * 100) / 100;
      const rawDesc = descInput.trim() || `Aportación a ${fund.subcategory_name}`;
      const { cleanDescription, tags } = extractHashtagsFromDescription(rawDesc, []);

      triggerHaptic(20);
      const newTx: MobileTransaction = {
        event_id: `mob-${Date.now()}-${Math.random().toString(36).substring(2, 9)}`,
        scope: "PERSONAL",
        type: "EXPENSE",
        amount: roundedAmt,
        description: cleanDescription || fund.subcategory_name,
        date: dateInput || getLocalDateString(),
        subcategory_id: fund.subcategory_id,
        subcategory_name: fund.subcategory_name,
        created_at_utc: new Date().toISOString(),
        status: "PENDING_SYNC",
        is_reimbursable: false,
        tags,
      };
      onContributeFund(newTx);
      triggerGoalCelebrationIfCrossed(
        fund.available_balance,
        fund.available_balance + roundedAmt,
        target
      );
      setAmountInput("");
      setDescInput("");
      setActionSuccess(`¡Aportación de ${formatEuro(roundedAmt)} registrada en ${fund.subcategory_name}!`);
      return;
    }

    if (activeAction === "withdraw") {
      const amt = parseDecimalInput(amountInput);
      if (amt <= 0) {
        setFormError("Introduce un importe mayor que 0,00 €.");
        return;
      }
      if (amt > fund.available_balance) {
        setFormError(`Saldo insuficiente (disponible: ${formatEuro(fund.available_balance)}).`);
        return;
      }
      const roundedAmt = Math.round(amt * 100) / 100;
      triggerHaptic(20);
      onQueueMovement({
        action_type: "WITHDRAWAL",
        subcategory_id: fund.subcategory_id,
        subcategory_name: fund.subcategory_name,
        amount: roundedAmt,
        movement_date: dateInput || getLocalDateString(),
        description: descInput.trim(),
      });
      setAmountInput("");
      setDescInput("");
      setActionSuccess(`Retirada de ${formatEuro(roundedAmt)} encolada correctamente.`);
      return;
    }

    if (activeAction === "transfer") {
      const dst = otherFunds.find((f) => f.subcategory_id === toFundId);
      if (!dst) {
        setFormError("Selecciona una hucha destino válida.");
        return;
      }
      const amt = parseDecimalInput(amountInput);
      if (amt <= 0) {
        setFormError("Introduce un importe mayor que 0,00 €.");
        return;
      }
      if (amt > fund.available_balance) {
        setFormError(`Saldo insuficiente (disponible: ${formatEuro(fund.available_balance)}).`);
        return;
      }
      const roundedAmt = Math.round(amt * 100) / 100;
      triggerHaptic(20);
      onQueueMovement({
        action_type: "TRANSFER",
        subcategory_id: fund.subcategory_id,
        subcategory_name: fund.subcategory_name,
        to_subcategory_id: dst.subcategory_id,
        to_subcategory_name: dst.subcategory_name,
        amount: roundedAmt,
        movement_date: dateInput || getLocalDateString(),
        description: descInput.trim(),
      });
      setAmountInput("");
      setDescInput("");
      setActionSuccess(`Traspaso de ${formatEuro(roundedAmt)} hacia ${dst.subcategory_name} registrado.`);
      return;
    }

    if (activeAction === "goal") {
      const targetVal = parseDecimalInput(goalInput);
      if (targetVal < 0) {
        setFormError("La meta no puede ser negativa.");
        return;
      }
      const cleanTarget = targetVal > 0 ? Math.round(targetVal * 100) / 100 : null;
      triggerHaptic(15);
      onQueueMovement({
        action_type: "CONFIG",
        subcategory_id: fund.subcategory_id,
        subcategory_name: fund.subcategory_name,
        movement_date: getLocalDateString(),
        description:
          cleanTarget !== null
            ? `Meta fijada en ${formatEuro(cleanTarget)}`
            : `Meta desactivada en ${fund.subcategory_name}`,
        target_amount: cleanTarget,
      });
      if (cleanTarget !== null && fund.available_balance >= cleanTarget && target === 0) {
        setJustCelebrated(true);
        setTimeout(() => setJustCelebrated(false), 4500);
      }
      setActionSuccess(
        cleanTarget !== null
          ? `Meta actualizada a ${formatEuro(cleanTarget)}.`
          : "Meta desactivada correctamente."
      );
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-[#070B12] flex flex-col text-slate-100">
      {/* Cabecera (gemela a CategoryDetailModal, sin botón 👁️ duplicado) */}
      <header className="pt-[max(env(safe-area-inset-top,0px),12px)] pb-2.5 px-3 border-b border-white/[0.08] bg-[#0F172A]/95 backdrop-blur-md flex items-center justify-between gap-2 max-w-sm mx-auto w-full shrink-0">
        <button
          type="button"
          onClick={onClose}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800/80 border border-white/[0.08] text-xs font-bold text-slate-200 active:scale-95 shrink-0"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Volver</span>
        </button>

        <div className="flex items-center gap-2 min-w-0">
          <div className="text-right min-w-0">
            <div className={`text-xs font-black truncate ${accentText}`}>
              🎯 {fund.subcategory_name}
            </div>
            <div className="text-[10.5px] text-slate-400 font-semibold font-mono">
              {formatEuro(fund.available_balance)}
              {target > 0 ? ` / ${formatEuro(target)}` : ""}
            </div>
          </div>
          {canManageDelete && (
            <button
              type="button"
              onClick={() => {
                setDeleteError(null);
                setConfirmDeleteStep(false);
                setIsSettingsOpen(true);
              }}
              className="p-2 rounded-xl bg-slate-800/80 border border-white/[0.08] text-slate-300 hover:text-slate-100 active:scale-95 shrink-0"
              title="Ajustes de la hucha"
              aria-label="Ajustes de la hucha"
            >
              <Settings className="w-3.5 h-3.5" />
            </button>
          )}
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
                    ? `${accentBgSoft} ${accentText} border ${accentBorder}`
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
                paneIndex === idx ? `w-5 ${accentDot}` : "w-1.5 bg-slate-700"
              }`}
            />
          ))}
        </div>
      </div>

      {/* Área deslizable */}
      <div
        className="flex-1 overflow-y-auto px-3 py-2 max-w-sm mx-auto w-full pb-6"
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
      >
        {/* PANTALLA 1: ACCIONES + MICRO-CELEBRACIÓN 100 % */}
        {paneIndex === 0 && (
          <div className="flex flex-col gap-3">
            {/* Tarjeta Hero de Estado */}
            <div
              className={`rounded-2xl p-4 border shadow-sm transition-all ${
                isCompleted
                  ? "bg-gradient-to-br from-emerald-950/60 via-[#0F172A] to-[#0F172A] border-emerald-500/50 shadow-[0_0_20px_rgba(16,185,129,0.12)]"
                  : "bg-[#0F172A] border-white/[0.08]"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Saldo Disponible
                  </span>
                  <div className="text-2xl font-black font-mono text-slate-50 tracking-tight mt-0.5">
                    {formatEuro(fund.available_balance)}
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1">
                  {fund.is_emergency_fund && (
                    <span className="text-[9.5px] font-bold px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30">
                      🛡️ Seguridad
                    </span>
                  )}
                  {isCompleted && (
                    <span className="inline-flex items-center gap-1 text-[10px] font-extrabold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-400/40">
                      <Sparkles className="w-3 h-3 animate-pulse" />
                      <span>100% Lograda</span>
                    </span>
                  )}
                </div>
              </div>

              {target > 0 && (
                <div className="mt-3 space-y-1.5">
                  <div className="w-full h-2 rounded-full bg-[#070B12] overflow-hidden border border-white/[0.06]">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${accentBar}`}
                      style={{ width: `${progressPct}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[10.5px] font-semibold">
                    <span className={isCompleted ? "text-emerald-300" : "text-slate-400"}>
                      Progreso: {progressPct.toFixed(1)}%
                    </span>
                    <span className="text-slate-400 font-mono">
                      {isCompleted
                        ? `Meta: ${formatEuro(target)}`
                        : `Faltan ${formatEuro(remainingToGoal)}`}
                    </span>
                  </div>
                </div>
              )}

              {justCelebrated && (
                <div className="mt-3 rounded-xl bg-emerald-500/20 border border-emerald-400/50 px-3 py-2 flex items-center gap-2 text-xs text-emerald-200 font-extrabold animate-fade-in">
                  <Sparkles className="w-4 h-4 text-emerald-300 shrink-0 animate-bounce" />
                  <span>🎉 ¡Enhorabuena! Has alcanzado el 100% de tu meta en {fund.subcategory_name}.</span>
                </div>
              )}
            </div>

            {/* Selector Táctil en Línea de las 4 Acciones */}
            <div className="grid grid-cols-4 gap-1.5">
              {(
                [
                  { id: "contribute", label: "Aportar", icon: Plus, color: "text-emerald-300 bg-emerald-500/15 border-emerald-500/40" },
                  { id: "withdraw", label: "Retirar", icon: ArrowUpRight, color: "text-rose-300 bg-rose-500/15 border-rose-500/40" },
                  { id: "transfer", label: "Traspasar", icon: ArrowRightLeft, color: "text-sky-300 bg-sky-500/15 border-sky-500/40" },
                  { id: "goal", label: "Meta", icon: Target, color: "text-amber-300 bg-amber-500/15 border-amber-500/40" },
                ] as const
              ).map((act) => {
                const Icon = act.icon;
                const selected = activeAction === act.id;
                const disabled =
                  (act.id === "withdraw" && fund.available_balance <= 0) ||
                  (act.id === "transfer" && (fund.available_balance <= 0 || otherFunds.length === 0));
                return (
                  <button
                    key={act.id}
                    type="button"
                    disabled={disabled}
                    onClick={() => switchAction(act.id)}
                    className={`py-2.5 px-1 rounded-2xl border flex flex-col items-center justify-center gap-1 text-[10.5px] font-extrabold transition-all active:scale-95 ${
                      disabled
                        ? "bg-[#0F172A]/40 border-white/[0.04] text-slate-600 cursor-not-allowed"
                        : selected
                        ? act.color
                        : "bg-[#0F172A] border-white/[0.08] text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{act.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Formulario en línea de la acción seleccionada */}
            <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3.5 flex flex-col gap-3 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs font-black text-slate-100">
                  {activeAction === "contribute"
                    ? "➕ Aportar a esta Hucha (50/30/20)"
                    : activeAction === "withdraw"
                    ? "💸 Retirar saldo disponible"
                    : activeAction === "transfer"
                    ? "🔁 Traspasar a otra Hucha"
                    : "🎯 Configurar Meta Objetivo"}
                </span>
              </div>

              {/* Aviso Constitucional Principio 8 al retirar/traspasar Fondo de Emergencia */}
              {(activeAction === "withdraw" || activeAction === "transfer") && fund.is_emergency_fund && (
                <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-2.5 flex items-start gap-2 text-[10.5px] text-amber-200">
                  <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  <span>
                    <strong>Principio 8:</strong> Estás reduciendo tu Fondo de Emergencia (reserva
                    mínima de 3 meses). Úsalo solo ante imprevistos reales.
                  </span>
                </div>
              )}

              {/* Selector jerárquico Categoría -> Hucha destino para Traspasar */}
              {activeAction === "transfer" && (
                <div className="space-y-2">
                  <div>
                    <label className="block text-[10.5px] text-slate-400 font-semibold mb-1">
                      Categoría de la hucha
                    </label>
                    <select
                      value={toBlock}
                      onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                        const nextBlock = e.target.value as FundBlockKey;
                        setToBlock(nextBlock);
                        const firstInBlock = otherFunds.find((f) => f.category_block === nextBlock);
                        setToFundId(firstInBlock ? firstInBlock.subcategory_id : 0);
                      }}
                      className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2 text-xs text-slate-100"
                    >
                      {availableTargetBlocks.map((opt) => (
                        <option key={opt.key} value={opt.key}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10.5px] text-slate-400 font-semibold mb-1">
                      Hucha destino
                    </label>
                    <select
                      value={toFundId}
                      onChange={(e: ChangeEvent<HTMLSelectElement>) => setToFundId(Number(e.target.value))}
                      className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2 text-xs text-slate-100"
                    >
                      {filteredTargetFunds.map((f) => (
                        <option key={f.subcategory_id} value={f.subcategory_id}>
                          {f.subcategory_name} ({formatEuro(f.available_balance)})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {/* Inputs según acción */}
              {activeAction !== "goal" ? (
                <>
                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="text-[10.5px] text-slate-400 font-semibold">Importe (€)</label>
                      {activeAction === "contribute" ? (
                        <div className="flex items-center gap-1">
                          {[20, 50, 100].map((v) => (
                            <button
                              key={v}
                              type="button"
                              onClick={() => setAmountInput(String(v))}
                              className="px-1.5 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-[10px] font-bold active:scale-95"
                            >
                              +{v}€
                            </button>
                          ))}
                          {remainingToGoal > 0 && (
                            <button
                              type="button"
                              onClick={() => setAmountInput(String(remainingToGoal).replace(".", ","))}
                              className="px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/35 text-sky-300 text-[10px] font-bold active:scale-95"
                            >
                              Meta
                            </button>
                          )}
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            setAmountInput(String(fund.available_balance).replace(".", ","))
                          }
                          className="px-2 py-0.5 rounded-md bg-slate-800 border border-white/[0.10] text-slate-300 text-[10px] font-bold active:scale-95"
                        >
                          Máx ({formatEuro(fund.available_balance)})
                        </button>
                      )}
                    </div>
                    <input
                      type="text"
                      inputMode="decimal"
                      value={amountInput}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => setAmountInput(e.target.value)}
                      placeholder="0,00"
                      className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2.5 text-base font-mono font-black text-slate-100 focus:outline-none focus:border-emerald-500/60"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[10.5px] text-slate-400 font-semibold mb-1">
                        Fecha
                      </label>
                      <input
                        type="date"
                        value={dateInput}
                        onChange={(e: ChangeEvent<HTMLInputElement>) => setDateInput(e.target.value)}
                        className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-2.5 py-2 text-xs text-slate-100"
                      />
                    </div>
                    <div>
                      <label className="block text-[10.5px] text-slate-400 font-semibold mb-1">
                        Concepto {activeAction === "contribute" ? "(#tag)" : "(opc.)"}
                      </label>
                      <input
                        type="text"
                        value={descInput}
                        onChange={(e: ChangeEvent<HTMLInputElement>) => setDescInput(e.target.value)}
                        placeholder={
                          activeAction === "contribute" ? "Ej. Extra #viaje" : "Motivo..."
                        }
                        maxLength={100}
                        className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-2.5 py-2 text-xs text-slate-100"
                      />
                    </div>
                  </div>

                  {activeAction === "contribute" && (
                    <p className="text-[10px] text-slate-400 leading-snug">
                      Se registra como aportación real del ciclo en{" "}
                      <strong>{blockLabel}</strong>, actualizando
                      esta hucha y tu resumen de Mi Mes.
                    </p>
                  )}

                  {wantsOverLimitWarning && (
                    <div className="rounded-xl bg-amber-500/15 border border-amber-500/40 p-2.5 flex items-start gap-2 text-[10.5px] text-amber-200">
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                      <span>
                        Aviso: esta aportación superará tu techo del 30% de Deseos en este ciclo (
                        {formatEuro(currentWantsSpent + parsedContributeAmt)} /{" "}
                        {formatEuro(wantsBudget)}).
                      </span>
                    </div>
                  )}
                </>
              ) : (
                <div>
                  <label className="block text-[10.5px] text-slate-400 font-semibold mb-1">
                    Meta objetivo (€, pon 0 para desactivar)
                  </label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={goalInput}
                    onChange={(e: ChangeEvent<HTMLInputElement>) => setGoalInput(e.target.value)}
                    placeholder="Ej. 1500"
                    className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2.5 text-base font-mono font-black text-slate-100 focus:outline-none focus:border-amber-400/60"
                  />
                </div>
              )}

              {formError && (
                <div className="rounded-xl bg-rose-500/15 border border-rose-500/35 px-3 py-2 text-[11px] text-rose-200 font-semibold">
                  {formError}
                </div>
              )}
              {actionSuccess && (
                <div className="rounded-xl bg-emerald-500/15 border border-emerald-500/35 px-3 py-2 text-[11px] text-emerald-200 font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  <span>{actionSuccess}</span>
                </div>
              )}

              <button
                type="button"
                onClick={handleSubmitAction}
                className={`w-full py-2.5 rounded-xl font-black text-xs active:scale-95 transition-all shadow-md ${
                  activeAction === "contribute"
                    ? "bg-emerald-500 hover:bg-emerald-400 text-slate-950 shadow-emerald-500/20"
                    : activeAction === "withdraw"
                    ? "bg-rose-500 hover:bg-rose-400 text-white shadow-rose-500/20"
                    : activeAction === "transfer"
                    ? "bg-sky-500 hover:bg-sky-400 text-slate-950 shadow-sky-500/20"
                    : "bg-amber-400 hover:bg-amber-300 text-slate-950 shadow-amber-400/20"
                }`}
              >
                {activeAction === "contribute"
                  ? "Confirmar Aportación"
                  : activeAction === "withdraw"
                  ? "Confirmar Retirada"
                  : activeAction === "transfer"
                  ? "Confirmar Traspaso"
                  : "Guardar Meta"}
              </button>
            </div>
          </div>
        )}

        {/* PANTALLA 2: EVOLUCIÓN SVG (1A por defecto) */}
        {paneIndex === 1 && (
          <FundEvolutionChart
            fund={fund}
            ledgerEvents={ledgerEvents}
            appStartDate={appStartDate}
          />
        )}

        {/* PANTALLA 3: DESGLOSE + RITMO + HISTORIAL EXCLUSIVO */}
        {paneIndex === 2 && (
          <div className="flex flex-col gap-3">
            {/* KPIs de Ritmo */}
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Ritmo Medio / Mes
                </span>
                <div
                  className={`text-base font-black font-mono mt-0.5 ${
                    paceMetrics.avgMonthlyNet >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {paceMetrics.avgMonthlyNet > 0 ? "+" : paceMetrics.avgMonthlyNet < 0 ? "-" : ""}
                  {formatEuro(Math.abs(paceMetrics.avgMonthlyNet))}
                </div>
                <span className="text-[9.5px] text-slate-500">
                  {paceMetrics.activeMonthsCount > 0
                    ? `en ${paceMetrics.activeMonthsCount} mes${paceMetrics.activeMonthsCount === 1 ? "" : "es"} activo${paceMetrics.activeMonthsCount === 1 ? "" : "s"}`
                    : "sin historial reciente"}
                </span>
              </div>

              <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3">
                <span className="text-[9.5px] font-bold uppercase tracking-wider text-slate-400">
                  Estimación a Meta
                </span>
                <div className="text-base font-black font-mono text-slate-100 mt-0.5">
                  {isCompleted
                    ? "✅ Lograda"
                    : paceMetrics.estimatedMonthsToGoal !== null
                    ? `~${paceMetrics.estimatedMonthsToGoal} mes${paceMetrics.estimatedMonthsToGoal === 1 ? "" : "es"}`
                    : target > 0
                    ? "—"
                    : "Sin meta"}
                </div>
                <span className="text-[9.5px] text-slate-500">
                  {isCompleted
                    ? "100% completada"
                    : target > 0
                    ? `faltan ${formatEuro(remainingToGoal)}`
                    : "configúrala en Acciones"}
                </span>
              </div>
            </div>

            {/* Composición Transparente del Saldo */}
            <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3.5 flex flex-col gap-2">
              <div className="text-xs font-black text-slate-200 border-b border-white/[0.06] pb-2">
                Composición del Saldo
              </div>
              {[
                { label: "Presupuestado (≤ hoy)", value: fund.budget_contributed, sign: "+" },
                { label: "Aportaciones (Transacciones)", value: fund.tx_contributed, sign: "+" },
                { label: "Ajustes / Saldo inicial", value: fund.manual_adjustment, sign: fund.manual_adjustment >= 0 ? "+" : "-" },
                { label: "Traspasos recibidos", value: fund.transfers_in, sign: "+" },
                { label: "Retirado / Puesta a 0 €", value: -fund.withdrawn_total, sign: "-" },
                { label: "Traspasos enviados", value: -fund.transfers_out, sign: "-" },
              ]
                .filter((row) => Math.abs(row.value) > 0.001)
                .map((row) => (
                  <div
                    key={row.label}
                    className="flex items-center justify-between text-[11.5px] py-0.5"
                  >
                    <span className="text-slate-400">{row.label}</span>
                    <span
                      className={`font-mono font-bold ${
                        row.value >= 0 ? "text-emerald-300" : "text-rose-300"
                      }`}
                    >
                      {row.value >= 0 ? "+" : "-"}
                      {formatEuro(Math.abs(row.value))}
                    </span>
                  </div>
                ))}
              <div className="pt-2 mt-1 border-t border-white/[0.08] flex items-center justify-between text-xs font-black">
                <span className="text-slate-100">Saldo Disponible</span>
                <span className={`font-mono ${accentText}`}>
                  {formatEuro(fund.available_balance)}
                </span>
              </div>
            </div>

            {/* Historial Exclusivo de esta Hucha */}
            <div className="rounded-2xl bg-[#0F172A] border border-white/[0.08] p-3.5 flex flex-col gap-2">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <span className="text-xs font-black text-slate-200">
                  Historial de esta Hucha ({fundLedgerDesc.length})
                </span>
              </div>

              {fundLedgerDesc.length === 0 ? (
                <div className="text-[11px] text-slate-500 text-center py-4">
                  Todavía no hay movimientos registrados en esta hucha.
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  {fundLedgerDesc.slice(0, 40).map((ev) => {
                    const meta = LEDGER_LABELS[ev.event_type] || {
                      badge: ev.event_type,
                      tone: "text-slate-300",
                    };
                    const isPositive = ev.signed_amount >= 0;
                    const serverMov =
                      ev.source_id != null &&
                      ["WITHDRAWAL", "RESET", "TRANSFER_IN", "TRANSFER_OUT"].includes(ev.event_type)
                        ? serverMovementById.get(ev.source_id)
                        : undefined;
                    const pendingQueuedMov =
                      ev.is_pending && ev.mobile_event_id
                        ? pendingFundEventsByKey.get(ev.mobile_event_id)
                        : undefined;

                    return (
                      <div
                        key={ev.event_key}
                        className={`rounded-xl px-3 py-2 border flex items-center justify-between gap-2 ${
                          ev.is_pending
                            ? "bg-amber-500/5 border-amber-500/25"
                            : "bg-[#070B12]/70 border-white/[0.06]"
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-[11.5px] font-bold text-slate-100 truncate">
                              {ev.description}
                            </span>
                            {ev.is_pending && (
                              <Clock className="w-3 h-3 text-amber-400 shrink-0" />
                            )}
                            {ev.is_strategy_managed && (
                              <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 border border-indigo-500/30 text-indigo-300 text-[8.5px] font-extrabold">
                                ⚙️ Pauta
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-400 flex items-center gap-1.5 mt-0.5">
                            <span>{formatDateDisplay(ev.event_date)}</span>
                            <span className="text-slate-600">•</span>
                            <span className={meta.tone}>{meta.badge}</span>
                          </div>
                          {ev.tags && ev.tags.length > 0 && (
                            <div className="flex flex-wrap gap-1 mt-1">
                              {ev.tags.slice(0, 4).map((t) => (
                                <span
                                  key={t}
                                  className="px-1.5 py-0.5 rounded bg-indigo-500/15 border border-indigo-500/30 text-indigo-300 text-[9px] font-bold leading-none"
                                >
                                  {t}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          <span
                            className={`font-mono font-black text-xs ${
                              isPositive ? "text-emerald-400" : "text-rose-400"
                            }`}
                          >
                            {isPositive ? "+" : "-"}
                            {formatEuro(Math.abs(ev.signed_amount))}
                          </span>

                          {pendingQueuedMov && (
                            <button
                              type="button"
                              onClick={() => onDismissQueueItem(pendingQueuedMov.event_id)}
                              className="p-1 rounded-lg text-slate-400 hover:text-rose-400 active:scale-95"
                              title="Cancelar operación pendiente"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}

                          {!ev.is_pending && serverMov && (
                            <button
                              type="button"
                              onClick={() => onDeleteServerMovement(serverMov)}
                              className="p-1 rounded-lg text-slate-400 hover:text-rose-400 active:scale-95"
                              title="Deshacer movimiento"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Panel de Ajustes de Hucha (solo huchas creadas por el usuario) */}
      {isSettingsOpen && canManageDelete && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-3">
          <div className="w-full max-w-sm rounded-2xl bg-[#0F172A] border border-slate-700 p-4 space-y-3 shadow-2xl">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h3 className="text-sm font-black text-slate-100 truncate">
                  ⚙️ Ajustes de la Hucha
                </h3>
                <p className="text-[11px] text-slate-400 truncate mt-0.5">
                  {fund.subcategory_name} ·{" "}
                  <span className="font-mono font-bold text-slate-200">
                    {formatEuro(fund.available_balance)}
                  </span>
                </p>
              </div>
              <button
                type="button"
                disabled={deletingFund}
                onClick={() => setIsSettingsOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-200 disabled:opacity-40"
                aria-label="Cerrar ajustes"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {fund.available_balance > 0 ? (
              <div className="space-y-2.5">
                <div className="rounded-xl bg-amber-500/10 border border-amber-500/35 p-3 flex items-start gap-2 text-[11px] text-amber-200 leading-snug">
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  <span>
                    Para eliminar esta hucha primero debe quedar a{" "}
                    <strong>{formatEuro(0)}</strong>. Actualmente contiene{" "}
                    <strong className="font-mono">{formatEuro(fund.available_balance)}</strong>.
                  </span>
                </div>

                <div className="flex flex-col gap-1.5">
                  {otherFunds.length > 0 && (
                    <button
                      type="button"
                      onClick={() => {
                        setIsSettingsOpen(false);
                        setPaneIndex(0);
                        switchAction("transfer");
                        setAmountInput(String(fund.available_balance));
                      }}
                      className="w-full py-2.5 px-3 rounded-xl bg-sky-500/15 border border-sky-500/40 text-sky-200 text-xs font-extrabold flex items-center justify-center gap-1.5 active:scale-[0.98]"
                    >
                      <ArrowRightLeft className="w-3.5 h-3.5" />
                      <span>Traspasar saldo a otra hucha</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      setIsSettingsOpen(false);
                      setPaneIndex(0);
                      switchAction("withdraw");
                      setAmountInput(String(fund.available_balance));
                    }}
                    className="w-full py-2.5 px-3 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-xs font-extrabold flex items-center justify-center gap-1.5 active:scale-[0.98]"
                  >
                    <ArrowUpRight className="w-3.5 h-3.5" />
                    <span>Retirar saldo</span>
                  </button>
                </div>

                <button
                  type="button"
                  disabled
                  className="w-full py-2.5 rounded-xl bg-slate-800/70 border border-white/[0.06] text-slate-500 text-xs font-bold flex items-center justify-center gap-1.5 cursor-not-allowed"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Eliminar Hucha</span>
                </button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {!isServerOnline && (
                  <div className="rounded-xl bg-amber-500/10 border border-amber-500/35 p-2.5 text-[11px] text-amber-200">
                    Necesitas conexión con el servidor para eliminar esta hucha.
                  </div>
                )}
                {hasPendingQueueForFund && (
                  <div className="rounded-xl bg-amber-500/10 border border-amber-500/35 p-2.5 text-[11px] text-amber-200">
                    Hay movimientos pendientes de sincronizar en esta hucha. Sincroniza antes de eliminarla.
                  </div>
                )}
                <div className="rounded-xl bg-slate-900/90 border border-white/[0.08] p-3 text-[11px] text-slate-300 leading-snug">
                  Si esta hucha nunca tuvo movimientos se eliminará definitivamente. Si tuvo
                  historial pasado, desaparecerá de tus huchas activas y de Captura conservando
                  intactos tus meses anteriores.
                </div>

                {deleteError && (
                  <div className="rounded-xl bg-rose-500/15 border border-rose-500/40 px-3 py-2 text-[11px] text-rose-200 font-medium">
                    {deleteError}
                  </div>
                )}

                {!confirmDeleteStep ? (
                  <button
                    type="button"
                    disabled={!isServerOnline || hasPendingQueueForFund || deletingFund}
                    onClick={() => setConfirmDeleteStep(true)}
                    className="w-full py-2.5 rounded-xl bg-rose-500/20 border border-rose-500/50 text-rose-200 text-xs font-extrabold flex items-center justify-center gap-1.5 active:scale-[0.98] disabled:opacity-45 disabled:cursor-not-allowed"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Eliminar Hucha</span>
                  </button>
                ) : (
                  <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/45 space-y-2">
                    <div className="text-[11px] text-rose-100 font-semibold leading-snug">
                      ¿Confirmas eliminar <strong>{fund.subcategory_name}</strong>?
                    </div>
                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        disabled={deletingFund}
                        onClick={() => setConfirmDeleteStep(false)}
                        className="py-2 rounded-lg bg-slate-900 border border-white/[0.1] text-slate-300 text-[11px] font-bold"
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        disabled={deletingFund}
                        onClick={async () => {
                          setDeleteError(null);
                          setDeletingFund(true);
                          try {
                            const res = await onDeleteFund(fund.subcategory_id);
                            if (!res.ok) {
                              setDeleteError(res.errorMessage || "No se pudo eliminar la hucha.");
                              return;
                            }
                            triggerHaptic(20);
                            setIsSettingsOpen(false);
                            onClose();
                          } finally {
                            setDeletingFund(false);
                          }
                        }}
                        className="py-2 rounded-lg bg-rose-500 text-white text-[11px] font-black disabled:opacity-50"
                      >
                        {deletingFund ? "Eliminando..." : "Sí, eliminar"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
