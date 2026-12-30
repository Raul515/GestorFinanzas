import { useState, ChangeEvent } from "react";
import {
  PiggyBank,
  Plus,
  RefreshCw,
  ArrowRightLeft,
  ShieldAlert,
  Trash2,
  X,
  AlertCircle,
  Clock,
  CheckCircle2,
  ChevronRight,
  Sparkles,
} from "lucide-react";
import {
  MobileMonthlySummary,
  MobileTransaction,
  PersonalFundItem,
  PersonalFundMovementItem,
  PersonalFundsOverviewData,
  QueuedFundMovement,
} from "../types";
import {
  formatDateDisplay,
  formatEuro,
  getLocalDateString,
  parseDecimalInput,
  triggerHaptic,
} from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";
import { FundDetailModal } from "./FundDetailModal";

interface PersonalFundsViewProps {
  overview: PersonalFundsOverviewData;
  queuedMovements: QueuedFundMovement[];
  monthlySummary?: MobileMonthlySummary | null;
  monthlySummariesMap?: Record<string, MobileMonthlySummary>;
  isServerOnline: boolean;
  isSyncing: boolean;
  onRefresh: () => Promise<void> | void;
  onTriggerSync: () => Promise<void> | void;
  onContributeFund: (tx: MobileTransaction) => void;
  onCreateFund: (payload: {
    name: string;
    block: "SAVINGS" | "WANTS" | "NEEDS";
    target_amount?: number | null;
  }) => Promise<{ ok: boolean; errorMessage?: string }>;
  onDeleteFund: (
    subcategoryId: number
  ) => Promise<{ ok: boolean; message?: string; errorMessage?: string }>;
  onQueueMovement: (
    payload: Omit<QueuedFundMovement, "event_id" | "created_at_utc" | "status">
  ) => void;
  onDismissQueueItem: (eventId: string) => void;
  onDeleteServerMovement: (mov: PersonalFundMovementItem) => Promise<void> | void;
}

const MOVEMENT_BADGE_LABELS: Record<string, string> = {
  WITHDRAWAL: "💸 Retirada",
  RESET: "🧹 Puesta a 0 €",
  TRANSFER_OUT: "📤 Traspaso Out",
  TRANSFER_IN: "📥 Traspaso In",
};

type TransferBlockKey = "NEEDS" | "WANTS" | "SAVINGS";
const TRANSFER_BLOCK_OPTIONS: ReadonlyArray<{ key: TransferBlockKey; label: string }> = [
  { key: "NEEDS", label: "🛒 Necesidades" },
  { key: "WANTS", label: "🏖️ Deseos" },
  { key: "SAVINGS", label: "💎 Ahorro" },
];

function buildFundBreakdown(fund: PersonalFundItem): string {
  const parts: string[] = [];
  if (Math.abs(fund.budget_contributed) > 0) {
    parts.push(`Presupuestado: ${formatEuro(fund.budget_contributed)}`);
  }
  if (Math.abs(fund.tx_contributed) > 0) {
    parts.push(`Transacciones: ${formatEuro(fund.tx_contributed)}`);
  }
  if (Math.abs(fund.manual_adjustment) > 0) {
    parts.push(`Ajustes/Inicial: ${formatEuro(fund.manual_adjustment)}`);
  }
  if (fund.transfers_in > 0) {
    parts.push(`Traspasos In: +${formatEuro(fund.transfers_in)}`);
  }
  if (fund.withdrawn_total > 0) {
    parts.push(`Retirado: -${formatEuro(fund.withdrawn_total)}`);
  }
  if (fund.transfers_out > 0) {
    parts.push(`Traspasos Out: -${formatEuro(fund.transfers_out)}`);
  }
  return parts.length > 0 ? parts.join(" · ") : "Sin aportaciones todavía";
}

export const PersonalFundsView = ({
  overview,
  queuedMovements,
  monthlySummary,
  monthlySummariesMap,
  isServerOnline,
  isSyncing,
  onRefresh,
  onTriggerSync,
  onContributeFund,
  onCreateFund,
  onDeleteFund,
  onQueueMovement,
  onDismissQueueItem,
  onDeleteServerMovement,
}: PersonalFundsViewProps) => {
  usePrivacyMode();
  const [selectedFundId, setSelectedFundId] = useState<number | null>(null);
  const [isTransferModalOpen, setIsTransferModalOpen] = useState(false);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [newFundName, setNewFundName] = useState("");
  const [newFundBlock, setNewFundBlock] = useState<"SAVINGS" | "WANTS" | "NEEDS">("SAVINGS");
  const [newFundGoal, setNewFundGoal] = useState("");
  const [createFundError, setCreateFundError] = useState<string | null>(null);
  const [creatingFund, setCreatingFund] = useState(false);
  const [amountInput, setAmountInput] = useState("");
  const [dateInput, setDateInput] = useState(() => getLocalDateString());
  const [descInput, setDescInput] = useState("");
  const [fromId, setFromId] = useState<number>(0);
  const [toBlock, setToBlock] = useState<TransferBlockKey>("SAVINGS");
  const [toId, setToId] = useState<number>(0);
  const [formError, setFormError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const funds = overview.funds || [];
  const savingsFunds = funds.filter((f) => f.category_block === "SAVINGS");
  const wantsFunds = funds.filter((f) => f.category_block === "WANTS");
  const needsFunds = funds.filter((f) => f.category_block === "NEEDS");
  const positiveFunds = funds.filter((f) => f.available_balance > 0);
  const hasNeedsFunds = needsFunds.length > 0 || (overview.total_needs_reserves || 0) > 0;
  const selectedFund =
    selectedFundId !== null
      ? funds.find((f) => f.subcategory_id === selectedFundId) || null
      : null;

  const pendingQueue = queuedMovements.filter((m) => m.status === "PENDING_SYNC");
  const errorQueue = queuedMovements.filter((m) => m.status === "SYNC_ERROR");

  const openTransferModal = (initialFromId?: number) => {
    setFormError(null);
    const defaultFrom =
      initialFromId || positiveFunds[0]?.subcategory_id || funds[0]?.subcategory_id || 0;
    const dstCandidates = funds.filter((f) => f.subcategory_id !== defaultFrom);
    const defaultTarget = dstCandidates[0];
    const defaultBlock: TransferBlockKey =
      defaultTarget?.category_block === "NEEDS" ||
      defaultTarget?.category_block === "WANTS" ||
      defaultTarget?.category_block === "SAVINGS"
        ? defaultTarget.category_block
        : "SAVINGS";
    setFromId(defaultFrom);
    setToBlock(defaultBlock);
    setToId(defaultTarget?.subcategory_id || defaultFrom);
    const src = funds.find((f) => f.subcategory_id === defaultFrom);
    setAmountInput(
      src && src.available_balance > 0 ? String(Math.min(50, src.available_balance)) : ""
    );
    setDateInput(getLocalDateString());
    setDescInput("");
    setIsTransferModalOpen(true);
  };

  const handleSubmitTransfer = () => {
    setFormError(null);
    if (!fromId || !toId || fromId === toId) {
      setFormError("Selecciona una hucha origen y una destino distintas.");
      return;
    }
    const src = funds.find((f) => f.subcategory_id === fromId);
    const dst = funds.find((f) => f.subcategory_id === toId);
    if (!src || !dst) {
      setFormError("Hucha origen o destino no válida.");
      return;
    }
    const amt = parseDecimalInput(amountInput);
    if (amt <= 0) {
      setFormError("Introduce un importe mayor que 0,00 €.");
      return;
    }
    if (amt > src.available_balance) {
      setFormError(
        `Saldo insuficiente en '${src.subcategory_name}' (${formatEuro(src.available_balance)}).`
      );
      return;
    }
    triggerHaptic(20);
    onQueueMovement({
      action_type: "TRANSFER",
      subcategory_id: src.subcategory_id,
      subcategory_name: src.subcategory_name,
      to_subcategory_id: dst.subcategory_id,
      to_subcategory_name: dst.subcategory_name,
      amount: Math.round(amt * 100) / 100,
      movement_date: dateInput || getLocalDateString(),
      description: descInput.trim(),
    });
    setIsTransferModalOpen(false);
  };

  const handleManualRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const openCreateModal = () => {
    setCreateFundError(null);
    setNewFundName("");
    setNewFundBlock("SAVINGS");
    setNewFundGoal("");
    setIsCreateModalOpen(true);
  };

  const handleSubmitCreateFund = async () => {
    setCreateFundError(null);
    if (!isServerOnline) {
      setCreateFundError("Necesitas conexión con el servidor para crear una hucha nueva.");
      return;
    }
    const cleanName = newFundName.trim();
    if (!cleanName) {
      setCreateFundError("Introduce un nombre para la hucha.");
      return;
    }
    let targetAmount: number | null = null;
    if (newFundGoal.trim()) {
      const parsed = parseDecimalInput(newFundGoal);
      if (parsed < 0) {
        setCreateFundError("La meta objetivo no puede ser negativa.");
        return;
      }
      targetAmount = parsed > 0 ? Math.round(parsed * 100) / 100 : null;
    }
    setCreatingFund(true);
    try {
      const res = await onCreateFund({
        name: cleanName,
        block: newFundBlock,
        target_amount: targetAmount,
      });
      if (!res.ok) {
        setCreateFundError(res.errorMessage || "No se pudo crear la hucha.");
        return;
      }
      triggerHaptic(20);
      setIsCreateModalOpen(false);
    } finally {
      setCreatingFund(false);
    }
  };

  const renderFundCard = (fund: PersonalFundItem) => {
    const target = fund.target_amount && fund.target_amount > 0 ? fund.target_amount : 0;
    const isCompleted = target > 0 && fund.available_balance >= target;
    const progressPct = Math.min(100, Math.max(0, Number(fund.progress_percentage || 0)));
    const titleColor =
      fund.category_block === "SAVINGS"
        ? "text-sky-400"
        : fund.category_block === "WANTS"
        ? "text-amber-400"
        : "text-emerald-400";
    const barColor = isCompleted
      ? "bg-emerald-400"
      : fund.category_block === "SAVINGS"
      ? "bg-sky-400"
      : fund.category_block === "WANTS"
      ? "bg-amber-400"
      : "bg-emerald-400";

    return (
      <button
        key={fund.subcategory_id}
        type="button"
        onClick={() => {
          triggerHaptic(10);
          setSelectedFundId(fund.subcategory_id);
        }}
        className={`w-full text-left rounded-2xl bg-[#1e293b]/90 hover:bg-[#1e293b] active:scale-[0.99] transition-all border p-3.5 flex flex-col gap-2 shadow-sm ${
          isCompleted ? "border-emerald-500/60" : "border-slate-700/70"
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              <h4 className={`text-[13.5px] font-extrabold leading-snug ${titleColor}`}>
                🎯 {fund.subcategory_name}
              </h4>
              {fund.is_emergency_fund && (
                <span className="text-[9.5px] font-bold px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/30">
                  🛡️ Seguridad
                </span>
              )}
              {isCompleted && (
                <span className="inline-flex items-center gap-0.5 text-[9.5px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  <Sparkles className="w-2.5 h-2.5" />
                  <span>Completada</span>
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-400 mt-1 leading-relaxed line-clamp-2">
              {buildFundBreakdown(fund)}
            </p>
          </div>
          <ChevronRight className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
        </div>

        <div className="flex items-baseline justify-between gap-2">
          <div>
            <span className="text-lg font-black text-slate-50 font-mono tracking-tight">
              {formatEuro(fund.available_balance)}
            </span>
            {target > 0 && (
              <span className="text-xs text-slate-400 font-mono ml-1">/ {formatEuro(target)}</span>
            )}
          </div>
          <span className="text-[10px] font-bold text-slate-400">Ver detalle</span>
        </div>

        {target > 0 && (
          <div className="space-y-1">
            <div className="w-full h-1.5 rounded-full bg-slate-900 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-300 ${barColor}`}
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <div className="flex justify-between text-[10px] text-slate-400 font-medium">
              <span>Progreso: {progressPct.toFixed(1)}%</span>
              {!isCompleted && (
                <span>Faltan {formatEuro(Math.max(0, target - fund.available_balance))}</span>
              )}
            </div>
          </div>
        )}
      </button>
    );
  };

  return (
    <div className="flex-1 flex flex-col max-w-sm mx-auto w-full px-3 py-2 overflow-y-auto overflow-x-hidden no-scrollbar gap-2.5 text-slate-100">
      {/* Cabecera */}
      <div className="flex items-center justify-between pt-0.5 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="p-1.5 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 shrink-0">
            <PiggyBank className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h2 className="font-black text-sm tracking-tight text-slate-100">Huchas Personales</h2>
            <p className="text-[10px] text-slate-400 font-medium">
              {isServerOnline ? "Pulsa una hucha para gestionar y ver evolución" : "Modo offline (caché + cola FIFO)"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={openCreateModal}
            disabled={!isServerOnline}
            title={isServerOnline ? "Crear nueva hucha" : "Requiere conexión al servidor"}
            className={`px-2 py-1.5 rounded-xl text-[11px] font-bold active:scale-95 flex items-center gap-1 border ${
              isServerOnline
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/35"
                : "bg-slate-900 text-slate-500 border-white/[0.06] cursor-not-allowed"
            }`}
          >
            <Plus className="w-3.5 h-3.5" />
            Nueva
          </button>
          <button
            type="button"
            onClick={() => openTransferModal()}
            disabled={funds.length < 2 || positiveFunds.length === 0}
            className={`px-2 py-1.5 rounded-xl text-[11px] font-bold active:scale-95 flex items-center gap-1 border ${
              funds.length >= 2 && positiveFunds.length > 0
                ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                : "bg-slate-900 text-slate-500 border-white/[0.06] cursor-not-allowed"
            }`}
          >
            <ArrowRightLeft className="w-3.5 h-3.5" />
            Traspasar
          </button>
          <button
            type="button"
            onClick={handleManualRefresh}
            className="p-1.5 rounded-xl bg-[#0F172A] border border-white/[0.08] text-slate-300 active:scale-95"
            title="Refrescar saldos"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-emerald-400" : ""}`} />
          </button>
        </div>
      </div>

      {/* KPIs Compactos */}
      <div className={`grid gap-1.5 ${hasNeedsFunds ? "grid-cols-2" : "grid-cols-3"}`}>
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Total Huchas</div>
          <div className="text-[13px] font-black font-mono text-emerald-400 mt-0.5">
            {formatEuro(overview.total_available)}
          </div>
        </div>
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Ahorro</div>
          <div className="text-[13px] font-black font-mono text-sky-400 mt-0.5">
            {formatEuro(overview.total_savings_funds)}
          </div>
        </div>
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Deseos</div>
          <div className="text-[13px] font-black font-mono text-amber-400 mt-0.5">
            {formatEuro(overview.total_wants_reserves)}
          </div>
        </div>
        {hasNeedsFunds && (
          <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
            <div className="text-[9.5px] text-slate-400 font-semibold">Necesidades</div>
            <div className="text-[13px] font-black font-mono text-emerald-300 mt-0.5">
              {formatEuro(overview.total_needs_reserves || 0)}
            </div>
          </div>
        )}
      </div>

      {/* Avisos de Cola FIFO / Errores de Sincronización */}
      {pendingQueue.length > 0 && (
        <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 px-3 py-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[11px] text-amber-200 font-medium">
            <Clock className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            <span>
              {pendingQueue.length}{" "}
              {pendingQueue.length === 1 ? "operación pendiente" : "operaciones pendientes"} en cola FIFO
            </span>
          </div>
          {isServerOnline && (
            <button
              type="button"
              onClick={() => onTriggerSync()}
              disabled={isSyncing}
              className="px-2.5 py-1 rounded-lg bg-amber-400 text-slate-950 text-[10.5px] font-black active:scale-95 shrink-0"
            >
              {isSyncing ? "Sincronizando..." : "Sincronizar"}
            </button>
          )}
        </div>
      )}

      {errorQueue.map((errItem) => (
        <div
          key={errItem.event_id}
          className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3 py-2 flex items-start justify-between gap-2"
        >
          <div className="flex items-start gap-2 text-[11px] text-rose-200">
            <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">
                Conflicto en {errItem.subcategory_name}
                {errItem.amount ? ` (${formatEuro(errItem.amount)})` : ""}
              </div>
              <div className="text-[10.5px] text-rose-300/90 mt-0.5">
                {errItem.error_message || "No se pudo aplicar al sincronizar."}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onDismissQueueItem(errItem.event_id)}
            className="px-2 py-1 rounded-lg bg-rose-500/20 text-rose-200 text-[10px] font-bold shrink-0"
          >
            Descartar
          </button>
        </div>
      ))}

      {/* Listado de Tarjetas Limpias (Opción 2A) */}
      {funds.length === 0 ? (
        <div className="rounded-2xl bg-[#0F172A] border border-white/[0.06] p-4 text-center text-xs text-slate-400">
          {isServerOnline
            ? "No hay fondos ni huchas elegibles configurados todavía."
            : "Conéctate al servidor al menos una vez para descargar la caché de tus huchas."}
        </div>
      ) : (
        <>
          {savingsFunds.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 px-1">
                💎 Fondos de Ahorro e Inversión
              </h3>
              {savingsFunds.map(renderFundCard)}
            </div>
          )}

          {wantsFunds.length > 0 && (
            <div className="space-y-2 mt-1">
              <h3 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 px-1">
                🏖️ Huchas y Provisiones de Deseos
              </h3>
              {wantsFunds.map(renderFundCard)}
            </div>
          )}

          {needsFunds.length > 0 && (
            <div className="space-y-2 mt-1">
              <h3 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 px-1">
                🛒 Huchas y Provisiones de Necesidades
              </h3>
              {needsFunds.map(renderFundCard)}
            </div>
          )}
        </>
      )}

      {/* Historial de Movimientos Recientes (Cola Local + Servidor) */}
      {(pendingQueue.length > 0 || (overview.movements && overview.movements.length > 0)) && (
        <div className="space-y-2 mt-1 pb-2">
          <h3 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 px-1">
            📋 Movimientos Recientes
          </h3>

          {pendingQueue.map((item) => (
            <div
              key={item.event_id}
              className="rounded-xl bg-amber-500/5 border border-amber-500/20 px-3 py-2 flex items-center justify-between gap-2"
            >
              <div className="min-w-0">
                <div className="text-[11.5px] font-bold text-slate-100 truncate">
                  {item.action_type === "TRANSFER"
                    ? `🔁 ${item.subcategory_name} → ${item.to_subcategory_name}`
                    : item.action_type === "CONFIG"
                    ? `🎯 Meta · ${item.subcategory_name}`
                    : `💸 ${item.subcategory_name}`}
                </div>
                <div className="text-[10px] text-amber-300">
                  {formatDateDisplay(item.movement_date)} · Pendiente de sincronizar
                  {item.amount ? ` · ${formatEuro(item.amount)}` : ""}
                </div>
              </div>
              <button
                type="button"
                onClick={() => onDismissQueueItem(item.event_id)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 active:scale-95"
                title="Cancelar operación pendiente"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}

          {(overview.movements || []).slice(0, 12).map((mov) => (
            <div
              key={mov.id}
              className="rounded-xl bg-[#0F172A] border border-white/[0.06] px-3 py-2 flex items-center justify-between gap-2"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <CheckCircle2 className="w-3 h-3 text-emerald-400 shrink-0" />
                  <span className="text-[11.5px] font-bold text-slate-100 truncate">
                    {mov.subcategory_name}
                  </span>
                </div>
                <div className="text-[10px] text-slate-400 truncate mt-0.5">
                  {formatDateDisplay(mov.movement_date)} ·{" "}
                  {MOVEMENT_BADGE_LABELS[mov.movement_type] || mov.movement_type} ·{" "}
                  <strong className="text-slate-200">{formatEuro(mov.amount)}</strong>
                  {mov.description ? ` · ${mov.description}` : ""}
                </div>
              </div>
              <button
                type="button"
                onClick={() => onDeleteServerMovement(mov)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 active:scale-95 shrink-0"
                title="Deshacer movimiento"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Vista Multi-Pantalla de Detalle de la Hucha Seleccionada */}
      {selectedFund && (
        <FundDetailModal
          fund={selectedFund}
          allFunds={funds}
          ledgerEvents={overview.ledger_events || []}
          appStartDate={overview.app_start_date}
          serverMovements={overview.movements || []}
          queuedMovements={queuedMovements}
          monthlySummary={monthlySummary}
          monthlySummariesMap={monthlySummariesMap}
          isServerOnline={isServerOnline}
          onClose={() => setSelectedFundId(null)}
          onContributeFund={onContributeFund}
          onDeleteFund={onDeleteFund}
          onQueueMovement={onQueueMovement}
          onDismissQueueItem={onDismissQueueItem}
          onDeleteServerMovement={onDeleteServerMovement}
        />
      )}

      {/* Modal de Creación de Nueva Hucha Personal (Spec 024) */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-3">
          <div className="w-full max-w-sm rounded-2xl bg-[#0F172A] border border-slate-700 p-4 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-black text-slate-100">➕ Nueva Hucha Personal</h3>
              <button
                type="button"
                onClick={() => setIsCreateModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-[11px] text-slate-400 leading-snug">
              Aparecerá al instante en Huchas (con gráfico de evolución), Captura, Pautas y como destino del Barrido.
            </p>

            <div>
              <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                Nombre de la hucha
              </label>
              <input
                type="text"
                maxLength={80}
                value={newFundName}
                onChange={(e: ChangeEvent<HTMLInputElement>) => setNewFundName(e.target.value)}
                placeholder="Ej. Viaje a Japón 2027"
                className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-emerald-500/60"
              />
            </div>

            <div>
              <label className="block text-[11px] text-slate-400 font-semibold mb-1.5">
                Bloque 50/30/20
              </label>
              <div className="grid grid-cols-3 gap-1.5">
                {(
                  [
                    {
                      id: "SAVINGS",
                      icon: "💎",
                      label: "Ahorro",
                      pct: "20%",
                      activeClass: "bg-sky-500/20 border-sky-400/60 text-sky-200",
                    },
                    {
                      id: "WANTS",
                      icon: "🏖️",
                      label: "Deseos",
                      pct: "30%",
                      activeClass: "bg-amber-500/20 border-amber-400/60 text-amber-200",
                    },
                    {
                      id: "NEEDS",
                      icon: "🛒",
                      label: "Necesidades",
                      pct: "50%",
                      activeClass: "bg-emerald-500/20 border-emerald-400/60 text-emerald-200",
                    },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setNewFundBlock(opt.id)}
                    className={`py-2 px-1 rounded-xl border text-center transition-all active:scale-95 ${
                      newFundBlock === opt.id
                        ? opt.activeClass
                        : "bg-slate-900 border-white/[0.08] text-slate-400"
                    }`}
                  >
                    <div className="text-xs leading-none">{opt.icon}</div>
                    <div className="text-[10px] font-extrabold mt-1">{opt.label}</div>
                    <div className="text-[9px] opacity-75">{opt.pct}</div>
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                Meta objetivo (€, opcional)
              </label>
              <input
                type="text"
                inputMode="decimal"
                value={newFundGoal}
                onChange={(e: ChangeEvent<HTMLInputElement>) => setNewFundGoal(e.target.value)}
                placeholder="Ej. 1500"
                className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-sm font-mono font-bold text-slate-100 focus:outline-none focus:border-emerald-500/60"
              />
            </div>

            {createFundError && (
              <div className="rounded-xl bg-rose-500/15 border border-rose-500/30 px-3 py-2 text-[11px] text-rose-200 font-medium">
                {createFundError}
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                disabled={creatingFund}
                onClick={() => setIsCreateModalOpen(false)}
                className="flex-1 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-xs font-bold active:scale-95 disabled:opacity-45"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={creatingFund}
                onClick={handleSubmitCreateFund}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95 disabled:opacity-45"
              >
                {creatingFund ? "Creando..." : "Crear Hucha"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Rápido de Traspaso Global desde Cabecera */}
      {isTransferModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-3">
          <div className="w-full max-w-sm rounded-2xl bg-[#0F172A] border border-slate-700 p-4 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-black text-slate-100">🔁 Traspasar entre Huchas</h3>
              <button
                type="button"
                onClick={() => setIsTransferModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {funds.find((f) => f.subcategory_id === fromId)?.is_emergency_fund && (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-2.5 flex items-start gap-2 text-[11px] text-amber-200">
                <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                <span>
                  <strong>Principio 8:</strong> Estás reduciendo tu Fondo de Emergencia (reserva
                  mínima de 3 meses). Úsalo solo ante imprevistos reales.
                </span>
              </div>
            )}

            <div className="space-y-2">
              <div>
                <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                  Hucha origen
                </label>
                <select
                  value={fromId}
                  onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                    const nextFrom = Number(e.target.value);
                    setFromId(nextFrom);
                    const nextCandidates = funds.filter((f) => f.subcategory_id !== nextFrom);
                    const inSameBlock = nextCandidates.filter((f) => f.category_block === toBlock);
                    if (inSameBlock.length > 0) {
                      if (!inSameBlock.some((f) => f.subcategory_id === toId)) {
                        setToId(inSameBlock[0].subcategory_id);
                      }
                    } else if (nextCandidates.length > 0) {
                      const fallback = nextCandidates[0];
                      const nextBlk: TransferBlockKey =
                        fallback.category_block === "NEEDS" ||
                        fallback.category_block === "WANTS" ||
                        fallback.category_block === "SAVINGS"
                          ? fallback.category_block
                          : "SAVINGS";
                      setToBlock(nextBlk);
                      setToId(fallback.subcategory_id);
                    }
                  }}
                  className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                >
                  {positiveFunds.map((f) => (
                    <option key={f.subcategory_id} value={f.subcategory_id}>
                      {f.subcategory_name} ({formatEuro(f.available_balance)})
                    </option>
                  ))}
                </select>
              </div>
              {(() => {
                const dstCandidates = funds.filter((f) => f.subcategory_id !== fromId);
                const availBlocks = TRANSFER_BLOCK_OPTIONS.filter((opt) =>
                  dstCandidates.some((f) => f.category_block === opt.key)
                );
                const effBlock = availBlocks.some((b) => b.key === toBlock)
                  ? toBlock
                  : availBlocks[0]?.key || "SAVINGS";
                const filteredDst = dstCandidates.filter((f) => f.category_block === effBlock);
                return (
                  <>
                    <div>
                      <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                        Categoría de la hucha
                      </label>
                      <select
                        value={effBlock}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) => {
                          const nextBlk = e.target.value as TransferBlockKey;
                          setToBlock(nextBlk);
                          const firstDst = dstCandidates.find((f) => f.category_block === nextBlk);
                          setToId(firstDst ? firstDst.subcategory_id : 0);
                        }}
                        className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                      >
                        {availBlocks.map((opt) => (
                          <option key={opt.key} value={opt.key}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                        Hucha destino
                      </label>
                      <select
                        value={toId}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                          setToId(Number(e.target.value))
                        }
                        className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                      >
                        {filteredDst.map((f) => (
                          <option key={f.subcategory_id} value={f.subcategory_id}>
                            {f.subcategory_name} ({formatEuro(f.available_balance)})
                          </option>
                        ))}
                      </select>
                    </div>
                  </>
                );
              })()}
            </div>

            <div>
              <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                Importe (€)
              </label>
              <input
                type="text"
                inputMode="decimal"
                value={amountInput}
                onChange={(e: ChangeEvent<HTMLInputElement>) => setAmountInput(e.target.value)}
                placeholder="0,00"
                className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-base font-bold text-slate-100"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] text-slate-400 font-semibold mb-1">Fecha</label>
                <input
                  type="date"
                  value={dateInput}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setDateInput(e.target.value)}
                  className="w-full rounded-xl bg-slate-900 border border-slate-700 px-2.5 py-2 text-xs text-slate-100"
                />
              </div>
              <div>
                <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                  Concepto (opcional)
                </label>
                <input
                  type="text"
                  value={descInput}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setDescInput(e.target.value)}
                  placeholder="Motivo..."
                  className="w-full rounded-xl bg-slate-900 border border-slate-700 px-2.5 py-2 text-xs text-slate-100"
                />
              </div>
            </div>

            {formError && (
              <div className="rounded-xl bg-rose-500/15 border border-rose-500/30 px-3 py-2 text-[11px] text-rose-200 font-medium">
                {formError}
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                onClick={() => setIsTransferModalOpen(false)}
                className="flex-1 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-xs font-bold active:scale-95"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={handleSubmitTransfer}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95"
              >
                Confirmar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
