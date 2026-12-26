import { useState, ChangeEvent } from "react";
import {
  PiggyBank,
  RefreshCw,
  ArrowRightLeft,
  ArrowUpRight,
  Target,
  ShieldAlert,
  Trash2,
  X,
  AlertCircle,
  Clock,
  CheckCircle2,
} from "lucide-react";
import {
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

interface PersonalFundsViewProps {
  overview: PersonalFundsOverviewData;
  queuedMovements: QueuedFundMovement[];
  isServerOnline: boolean;
  isSyncing: boolean;
  onRefresh: () => Promise<void> | void;
  onTriggerSync: () => Promise<void> | void;
  onQueueMovement: (
    payload: Omit<QueuedFundMovement, "event_id" | "created_at_utc" | "status">
  ) => void;
  onDismissQueueItem: (eventId: string) => void;
  onDeleteServerMovement: (mov: PersonalFundMovementItem) => Promise<void> | void;
}

type ModalMode =
  | { kind: "withdraw"; fund: PersonalFundItem }
  | { kind: "transfer"; initialFromId?: number }
  | { kind: "goal"; fund: PersonalFundItem }
  | null;

const MOVEMENT_BADGE_LABELS: Record<string, string> = {
  WITHDRAWAL: "💸 Retirada",
  RESET: "🧹 Puesta a 0 €",
  TRANSFER_OUT: "📤 Traspaso Out",
  TRANSFER_IN: "📥 Traspaso In",
};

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
  isServerOnline,
  isSyncing,
  onRefresh,
  onTriggerSync,
  onQueueMovement,
  onDismissQueueItem,
  onDeleteServerMovement,
}: PersonalFundsViewProps) => {
  usePrivacyMode();
  const [modal, setModal] = useState<ModalMode>(null);
  const [amountInput, setAmountInput] = useState("");
  const [dateInput, setDateInput] = useState(() => getLocalDateString());
  const [descInput, setDescInput] = useState("");
  const [fromId, setFromId] = useState<number>(0);
  const [toId, setToId] = useState<number>(0);
  const [goalInput, setGoalInput] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const funds = overview.funds || [];
  const savingsFunds = funds.filter((f) => f.category_block === "SAVINGS");
  const wantsFunds = funds.filter((f) => f.category_block !== "SAVINGS");
  const positiveFunds = funds.filter((f) => f.available_balance > 0);

  const pendingQueue = queuedMovements.filter((m) => m.status === "PENDING_SYNC");
  const errorQueue = queuedMovements.filter((m) => m.status === "SYNC_ERROR");

  const openWithdrawModal = (fund: PersonalFundItem) => {
    setFormError(null);
    setAmountInput(fund.available_balance > 0 ? String(Math.min(50, fund.available_balance)) : "");
    setDateInput(getLocalDateString());
    setDescInput("");
    setModal({ kind: "withdraw", fund });
  };

  const openTransferModal = (initialFromId?: number) => {
    setFormError(null);
    const defaultFrom =
      initialFromId || positiveFunds[0]?.subcategory_id || funds[0]?.subcategory_id || 0;
    const defaultTo =
      funds.find((f) => f.subcategory_id !== defaultFrom)?.subcategory_id || defaultFrom;
    setFromId(defaultFrom);
    setToId(defaultTo);
    const src = funds.find((f) => f.subcategory_id === defaultFrom);
    setAmountInput(src && src.available_balance > 0 ? String(Math.min(50, src.available_balance)) : "");
    setDateInput(getLocalDateString());
    setDescInput("");
    setModal({ kind: "transfer", initialFromId });
  };

  const openGoalModal = (fund: PersonalFundItem) => {
    setFormError(null);
    setGoalInput(fund.target_amount && fund.target_amount > 0 ? String(fund.target_amount) : "0");
    setModal({ kind: "goal", fund });
  };

  const handleSubmitModal = () => {
    if (!modal) return;
    setFormError(null);

    if (modal.kind === "withdraw") {
      const amt = parseDecimalInput(amountInput);
      if (amt <= 0) {
        setFormError("Introduce un importe mayor que 0,00 €.");
        return;
      }
      if (amt > modal.fund.available_balance) {
        setFormError(
          `Saldo insuficiente (disponible: ${formatEuro(modal.fund.available_balance)}).`
        );
        return;
      }
      triggerHaptic(20);
      onQueueMovement({
        action_type: "WITHDRAWAL",
        subcategory_id: modal.fund.subcategory_id,
        subcategory_name: modal.fund.subcategory_name,
        amount: Math.round(amt * 100) / 100,
        movement_date: dateInput || getLocalDateString(),
        description: descInput.trim(),
      });
      setModal(null);
      return;
    }

    if (modal.kind === "transfer") {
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
      setModal(null);
      return;
    }

    if (modal.kind === "goal") {
      const targetVal = parseDecimalInput(goalInput);
      if (targetVal < 0) {
        setFormError("La meta no puede ser negativa.");
        return;
      }
      triggerHaptic(15);
      onQueueMovement({
        action_type: "CONFIG",
        subcategory_id: modal.fund.subcategory_id,
        subcategory_name: modal.fund.subcategory_name,
        movement_date: getLocalDateString(),
        description:
          targetVal > 0
            ? `Meta fijada en ${formatEuro(targetVal)}`
            : `Meta desactivada en ${modal.fund.subcategory_name}`,
        target_amount: targetVal > 0 ? Math.round(targetVal * 100) / 100 : null,
      });
      setModal(null);
    }
  };

  const handleManualRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const renderFundCard = (fund: PersonalFundItem) => {
    const target = fund.target_amount && fund.target_amount > 0 ? fund.target_amount : 0;
    const isCompleted = target > 0 && fund.available_balance >= target;
    const progressPct = Math.min(100, Math.max(0, Number(fund.progress_percentage || 0)));

    return (
      <div
        key={fund.subcategory_id}
        className={`rounded-2xl bg-[#1e293b]/90 border p-3.5 flex flex-col gap-2.5 shadow-sm ${
          isCompleted ? "border-emerald-500/60" : "border-slate-700/70"
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <h4 className="text-[13.5px] font-extrabold text-sky-400 leading-snug">
                🎯 {fund.subcategory_name}
              </h4>
              {fund.is_emergency_fund && (
                <span className="text-[9.5px] font-bold px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/30">
                  🛡️ Seguridad
                </span>
              )}
              {isCompleted && (
                <span className="text-[9.5px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                  ✅ Completada
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
              {buildFundBreakdown(fund)}
            </p>
          </div>
        </div>

        <div className="flex items-end justify-between gap-2">
          <div>
            <span className="text-lg font-black text-slate-50 tracking-tight">
              {formatEuro(fund.available_balance)}
            </span>
            {target > 0 && (
              <span className="text-xs text-slate-400 ml-1">/ {formatEuro(target)}</span>
            )}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => openGoalModal(fund)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-800/90 border border-white/[0.08] text-slate-300 text-[11px] font-bold active:scale-95 flex items-center gap-1"
              title="Configurar meta"
            >
              <Target className="w-3.5 h-3.5 text-sky-400" />
              Meta
            </button>
            <button
              type="button"
              onClick={() => openWithdrawModal(fund)}
              disabled={fund.available_balance <= 0}
              className={`px-2.5 py-1.5 rounded-xl text-[11px] font-extrabold active:scale-95 flex items-center gap-1 ${
                fund.available_balance > 0
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "bg-slate-800/50 text-slate-500 border border-white/[0.04] cursor-not-allowed"
              }`}
            >
              <ArrowUpRight className="w-3.5 h-3.5" />
              Retirar
            </button>
          </div>
        </div>

        {target > 0 && (
          <div className="space-y-1">
            <div className="w-full h-1.5 rounded-full bg-slate-900 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  isCompleted ? "bg-emerald-400" : "bg-sky-400"
                }`}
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
      </div>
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
              {isServerOnline ? "Saldos sincronizados" : "Modo offline (caché + cola FIFO)"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => openTransferModal()}
            disabled={funds.length < 2 || positiveFunds.length === 0}
            className={`px-2.5 py-1.5 rounded-xl text-[11px] font-bold active:scale-95 flex items-center gap-1 border ${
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
      <div className="grid grid-cols-3 gap-1.5">
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Total Huchas</div>
          <div className="text-[13px] font-black text-emerald-400 mt-0.5">
            {formatEuro(overview.total_available)}
          </div>
        </div>
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Ahorro</div>
          <div className="text-[13px] font-black text-sky-400 mt-0.5">
            {formatEuro(overview.total_savings_funds)}
          </div>
        </div>
        <div className="rounded-xl bg-[#0F172A] border border-white/[0.07] p-2">
          <div className="text-[9.5px] text-slate-400 font-semibold">Deseos</div>
          <div className="text-[13px] font-black text-amber-400 mt-0.5">
            {formatEuro(overview.total_wants_reserves)}
          </div>
        </div>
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

      {/* Listado de Tarjetas */}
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

      {/* Modal Táctil (Retirar / Traspasar / Editar Meta) */}
      {modal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-3">
          <div className="w-full max-w-sm rounded-2xl bg-[#0F172A] border border-slate-700 p-4 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-black text-slate-100">
                {modal.kind === "withdraw"
                  ? `💸 Retirar de ${modal.fund.subcategory_name}`
                  : modal.kind === "transfer"
                  ? "🔁 Traspasar entre Huchas"
                  : `🎯 Meta · ${modal.fund.subcategory_name}`}
              </h3>
              <button
                type="button"
                onClick={() => setModal(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-200"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {((modal.kind === "withdraw" && modal.fund.is_emergency_fund) ||
              (modal.kind === "transfer" &&
                funds.find((f) => f.subcategory_id === fromId)?.is_emergency_fund)) && (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-2.5 flex items-start gap-2 text-[11px] text-amber-200">
                <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                <span>
                  <strong>Principio 8:</strong> Estás reduciendo tu Fondo de Emergencia (reserva
                  mínima de 3 meses). Úsalo solo ante imprevistos reales.
                </span>
              </div>
            )}

            {modal.kind === "transfer" && (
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
                      if (nextFrom === toId) {
                        const alt = funds.find((f) => f.subcategory_id !== nextFrom);
                        if (alt) setToId(alt.subcategory_id);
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
                <div>
                  <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                    Hucha destino
                  </label>
                  <select
                    value={toId}
                    onChange={(e: ChangeEvent<HTMLSelectElement>) => setToId(Number(e.target.value))}
                    className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                  >
                    {funds
                      .filter((f) => f.subcategory_id !== fromId)
                      .map((f) => (
                        <option key={f.subcategory_id} value={f.subcategory_id}>
                          {f.subcategory_name} ({formatEuro(f.available_balance)})
                        </option>
                      ))}
                  </select>
                </div>
              </div>
            )}

            {modal.kind !== "goal" ? (
              <>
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
                    <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                      Fecha
                    </label>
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
              </>
            ) : (
              <div>
                <label className="block text-[11px] text-slate-400 font-semibold mb-1">
                  Meta objetivo (€, usa 0 para desactivar)
                </label>
                <input
                  type="text"
                  inputMode="decimal"
                  value={goalInput}
                  onChange={(e: ChangeEvent<HTMLInputElement>) => setGoalInput(e.target.value)}
                  placeholder="0,00"
                  className="w-full rounded-xl bg-slate-900 border border-slate-700 px-3 py-2 text-base font-bold text-slate-100"
                />
              </div>
            )}

            {formError && (
              <div className="rounded-xl bg-rose-500/15 border border-rose-500/30 px-3 py-2 text-[11px] text-rose-200 font-medium">
                {formError}
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                onClick={() => setModal(null)}
                className="flex-1 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-xs font-bold active:scale-95"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={handleSubmitModal}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95"
              >
                {modal.kind === "goal" ? "Guardar Meta" : "Confirmar"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
