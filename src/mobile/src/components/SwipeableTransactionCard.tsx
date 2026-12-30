import { useRef, useState, TouchEvent } from "react";
import { Camera, MoreVertical, Pencil, Trash2, Users, Zap, Clock, AlertTriangle } from "lucide-react";
import { UnifiedTransactionItem } from "../types";
import { getSubcategoryEmoji } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { getReceiptImageUrl } from "../services/api";

interface SwipeableTransactionCardProps {
  item: UnifiedTransactionItem;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  showDate?: boolean;
  isLatestBadge?: boolean;
  onEdit: (item: UnifiedTransactionItem) => void;
  onDelete: (item: UnifiedTransactionItem) => void;
  onCreatePreset?: (item: UnifiedTransactionItem) => void;
  onToggleReimbursable?: (item: UnifiedTransactionItem, nextValue: boolean) => void;
  onViewReceipt?: (imageUrl: string) => void;
}

export const SwipeableTransactionCard = ({
  item,
  isOpen,
  onOpenChange,
  showDate = true,
  isLatestBadge = false,
  onEdit,
  onDelete,
  onCreatePreset,
  onToggleReimbursable,
  onViewReceipt,
}: SwipeableTransactionCardProps) => {
  const [dragOffset, setDragOffset] = useState<number | null>(null);
  const touchStartRef = useRef<{ x: number; y: number; locked: "horizontal" | "vertical" | null; startOpen: boolean } | null>(null);

  const isReimbursement = Boolean(
    item.reimburses_transaction_id != null ||
      (item.reimburses_mobile_event_id && item.reimburses_mobile_event_id.trim())
  );
  const isGuidelineTx = Boolean(
    item.applied_strategy_id != null || (item.description || "").trim().startsWith("[Pauta")
  );
  const reimbursedAmt = Number(item.reimbursed_amount || 0);
  const netAmt =
    typeof item.net_amount === "number"
      ? item.net_amount
      : Math.max(0, (Number(item.amount) || 0) - reimbursedAmt);
  const canCreatePreset = Boolean(
    onCreatePreset && !isReimbursement && !isGuidelineTx && item.type === "EXPENSE" && item.status !== "SYNC_ERROR"
  );
  const canToggleShared = Boolean(
    onToggleReimbursable &&
      !isReimbursement &&
      !isGuidelineTx &&
      item.type === "EXPENSE" &&
      reimbursedAmt <= 0 &&
      item.status !== "SYNC_ERROR"
  );
  const canEdit = item.status !== "SYNC_ERROR" && !isGuidelineTx;

  const actionCount = (canEdit ? 1 : 0) + (canCreatePreset ? 1 : 0) + 1; // +1 delete
  const trayWidth = actionCount * 54;

  const currentTranslate = dragOffset !== null ? dragOffset : isOpen ? -trayWidth : 0;

  const handleTouchStart = (e: TouchEvent<HTMLDivElement>) => {
    const touch = e.touches[0];
    if (!touch) return;
    // Guarda de 20 px desde los bordes laterales para no interferir con el gesto "Atrás" de Android/iOS
    if (typeof window !== "undefined" && (touch.clientX < 20 || touch.clientX > window.innerWidth - 20)) {
      touchStartRef.current = null;
      return;
    }
    touchStartRef.current = {
      x: touch.clientX,
      y: touch.clientY,
      locked: null,
      startOpen: isOpen,
    };
  };

  const handleTouchMove = (e: TouchEvent<HTMLDivElement>) => {
    const start = touchStartRef.current;
    const touch = e.touches[0];
    if (!start || !touch) return;

    const dx = touch.clientX - start.x;
    const dy = touch.clientY - start.y;

    if (start.locked === null) {
      if (Math.abs(dy) > 8 && Math.abs(dy) > Math.abs(dx) * 1.1) {
        start.locked = "vertical";
        return;
      }
      if (Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy) * 1.1) {
        start.locked = "horizontal";
      } else {
        return;
      }
    }

    if (start.locked !== "horizontal") return;

    const base = start.startOpen ? -trayWidth : 0;
    const next = Math.max(-trayWidth - 12, Math.min(0, base + dx));
    setDragOffset(next);
  };

  const handleTouchEnd = () => {
    const start = touchStartRef.current;
    touchStartRef.current = null;
    if (!start || start.locked !== "horizontal" || dragOffset === null) {
      setDragOffset(null);
      return;
    }
    const shouldOpen = dragOffset < -trayWidth * 0.35;
    setDragOffset(null);
    onOpenChange(shouldOpen);
  };

  const emoji = getSubcategoryEmoji(item.subcategory_name);
  const receiptSrc = item.receipt_base64 || getReceiptImageUrl(item.receipt_filename || item.receipt_url);
  const borderClass =
    item.status === "SYNC_ERROR"
      ? "border-rose-500/40"
      : item.status === "PENDING_SYNC"
      ? "border-amber-500/30"
      : item.hasPendingEdit
      ? "border-sky-500/35"
      : isLatestBadge
      ? "border-emerald-500/30 shadow-[0_0_12px_rgba(16,185,129,0.08)]"
      : "border-white/[0.08]";

  const tags = item.tags || [];

  return (
    <div className="relative overflow-hidden rounded-2xl select-none">
      {/* Bandeja de Acciones revelada a la derecha */}
      <div
        className="absolute inset-y-0 right-0 flex items-stretch overflow-hidden rounded-r-2xl"
        style={{ width: `${trayWidth}px` }}
      >
        {canEdit && (
          <button
            type="button"
            onClick={() => {
              onOpenChange(false);
              onEdit(item);
            }}
            className="flex-1 bg-sky-500/90 hover:bg-sky-500 active:bg-sky-600 text-slate-950 flex flex-col items-center justify-center gap-0.5 text-[9.5px] font-black transition-colors"
            title="Editar movimiento"
          >
            <Pencil className="w-4 h-4" />
            <span>Editar</span>
          </button>
        )}
        {canCreatePreset && (
          <button
            type="button"
            onClick={() => {
              onOpenChange(false);
              onCreatePreset?.(item);
            }}
            className="flex-1 bg-amber-400/90 hover:bg-amber-400 active:bg-amber-500 text-slate-950 flex flex-col items-center justify-center gap-0.5 text-[9.5px] font-black transition-colors"
            title="Crear botón de Atajo Rápido 1-Tap"
          >
            <Zap className="w-4 h-4 fill-current" />
            <span>Atajo</span>
          </button>
        )}
        <button
          type="button"
          onClick={() => {
            onOpenChange(false);
            onDelete(item);
          }}
          className="flex-1 bg-rose-500/90 hover:bg-rose-500 active:bg-rose-600 text-white flex flex-col items-center justify-center gap-0.5 text-[9.5px] font-black transition-colors"
          title="Eliminar movimiento"
        >
          <Trash2 className="w-4 h-4" />
          <span>Borrar</span>
        </button>
      </div>

      {/* Tarjeta principal deslizable */}
      <div
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
        style={{
          transform: `translateX(${currentTranslate}px)`,
          transition: dragOffset !== null ? "none" : "transform 200ms cubic-bezier(0.22, 1, 0.36, 1)",
        }}
        className={`relative z-10 p-3 rounded-2xl bg-[#0F172A] border ${borderClass} flex items-center justify-between gap-2 shadow-sm`}
      >
        <div className="flex items-center gap-2.5 min-w-0 flex-1">
          <div
            className={`w-9 h-9 rounded-xl border flex items-center justify-center text-base shrink-0 ${
              item.status === "SYNC_ERROR"
                ? "bg-rose-500/10 border-rose-500/25"
                : item.status === "PENDING_SYNC"
                ? "bg-amber-500/10 border-amber-500/25"
                : "bg-[#172033] border-white/[0.06]"
            }`}
          >
            {emoji}
          </div>

          <div className="min-w-0 flex-1">
            <div className="text-xs font-bold text-slate-100 flex items-center gap-1 min-w-0">
              <span className="truncate">{item.description}</span>
              {item.status === "PENDING_SYNC" && (
                <Clock className="w-3 h-3 text-amber-400 shrink-0" />
              )}
              {item.status === "SYNC_ERROR" && (
                <AlertTriangle className="w-3 h-3 text-rose-400 shrink-0" />
              )}
              {item.hasPendingEdit && (
                <span className="px-1 py-0.5 rounded bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[8.5px] font-extrabold shrink-0">
                  Edit. offline
                </span>
              )}
              {isGuidelineTx && (
                <span className="px-1.5 py-0.5 rounded-md bg-indigo-500/15 border border-indigo-500/35 text-indigo-300 text-[8.5px] font-extrabold shrink-0">
                  🧭 Pauta
                </span>
              )}
              {isReimbursement ? (
                <span className="px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[8.5px] font-extrabold shrink-0">
                  💸 Reemb.
                </span>
              ) : item.is_reimbursable ? (
                <span className="px-1 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/25 text-sky-300 text-[8.5px] font-bold shrink-0">
                  🤝
                </span>
              ) : null}
              {isLatestBadge && (
                <span className="px-1.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 text-[8.5px] font-extrabold uppercase shrink-0 border border-emerald-500/25">
                  Último
                </span>
              )}
            </div>

            <div className="text-[10.5px] text-slate-400 flex items-center gap-1 mt-0.5">
              <span className="truncate">{item.subcategory_name}</span>
              {showDate && (
                <>
                  <span className="text-slate-600">•</span>
                  <span className="shrink-0">{formatDateDisplay(item.date)}</span>
                </>
              )}
            </div>

            {tags.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1">
                {tags.slice(0, 4).map((t) => (
                  <span
                    key={t}
                    className="px-1.5 py-0.5 rounded-md bg-indigo-500/15 border border-indigo-500/30 text-indigo-300 text-[9px] font-bold leading-none"
                  >
                    {t}
                  </span>
                ))}
                {tags.length > 4 && (
                  <span className="text-[9px] text-slate-500 font-semibold">+{tags.length - 4}</span>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Zona derecha: Ticket + Compartido + Importe + Menú Acciones (⋯) */}
        <div className="flex items-center gap-1 shrink-0">
          {receiptSrc && onViewReceipt && (
            <button
              type="button"
              onClick={() => onViewReceipt(receiptSrc)}
              className="p-1.5 rounded-xl text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 hover:bg-emerald-500/20 active:scale-95 transition-all"
              title="Ver foto del ticket"
            >
              <Camera className="w-3.5 h-3.5" />
            </button>
          )}
          {canToggleShared && (
            <button
              type="button"
              onClick={() => onToggleReimbursable?.(item, !item.is_reimbursable)}
              className={`p-1.5 rounded-xl border active:scale-95 transition-all ${
                item.is_reimbursable
                  ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                  : "bg-[#172033] border-white/[0.07] text-slate-500 hover:text-sky-300"
              }`}
              title={
                item.is_reimbursable
                  ? "Quitar marca de gasto compartido"
                  : "Marcar como gasto compartido"
              }
            >
              <Users className="w-3.5 h-3.5" />
            </button>
          )}

          <div className="text-right pl-0.5">
            <div
              className={`font-mono font-black text-sm tracking-tight ${
                item.status === "SYNC_ERROR"
                  ? "text-rose-400"
                  : isReimbursement
                  ? "text-sky-400"
                  : item.type === "INCOME"
                  ? "text-emerald-400"
                  : item.status === "PENDING_SYNC"
                  ? "text-amber-300"
                  : "text-slate-100"
              }`}
            >
              {item.type === "INCOME" || isReimbursement ? "+" : "-"}
              {formatEuro(!isReimbursement && reimbursedAmt > 0 ? netAmt : item.amount)}
            </div>
            {!isReimbursement && reimbursedAmt > 0 && (
              <div className="text-[9px] text-slate-400 font-mono">
                Bruto: {formatEuro(item.amount)}
              </div>
            )}
          </div>

          <button
            type="button"
            aria-label="Abrir acciones de movimiento"
            title="Acciones (Editar, Atajo 1-Tap, Borrar)"
            onClick={() => onOpenChange(!isOpen)}
            className={`p-1.5 rounded-xl transition-colors active:scale-95 ${
              isOpen
                ? "bg-white/[0.10] text-slate-100"
                : "text-slate-500 hover:text-slate-200 hover:bg-white/[0.06]"
            }`}
          >
            <MoreVertical className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
