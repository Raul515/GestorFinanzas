import { ChangeEvent, KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Calendar, Camera, Hash, Plus, Save, Users, X } from "lucide-react";
import { SubcategoryItem, UnifiedTransactionItem } from "../types";
import { classifyBudgetBlock, isIncomeSubcategory } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { extractHashtagsFromDescription, normalizeSingleTag, normalizeTags } from "../utils/tags";
import { getReceiptImageUrl } from "../services/api";

export interface EditTransactionFormValues {
  date: string;
  amount: number;
  description: string;
  subcategory_id: number;
  subcategory_name: string;
  type: "EXPENSE" | "INCOME";
  is_reimbursable: boolean;
  tags: string[];
  receipt_base64?: string | null;
  remove_receipt?: boolean;
}

interface EditTransactionSheetProps {
  item: UnifiedTransactionItem | null;
  subcategories: SubcategoryItem[];
  frequentTags?: string[];
  onClose: () => void;
  onSave: (
    item: UnifiedTransactionItem,
    values: EditTransactionFormValues
  ) => Promise<{ ok: boolean; errorMessage?: string }>;
}

export const EditTransactionSheet = ({
  item,
  subcategories,
  frequentTags = [],
  onClose,
  onSave,
}: EditTransactionSheetProps) => {
  const [date, setDate] = useState("");
  const [amountStr, setAmountStr] = useState("");
  const [description, setDescription] = useState("");
  const [subcategoryId, setSubcategoryId] = useState<number>(0);
  const [isReimbursable, setIsReimbursable] = useState(false);
  const [tags, setTags] = useState<string[]>([]);
  const [tagDraft, setTagDraft] = useState("");
  const [receiptBase64, setReceiptBase64] = useState<string | null>(null);
  const [removeReceipt, setRemoveReceipt] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!item) return;
    setDate(item.date);
    setAmountStr(String(item.amount).replace(".", ","));
    setDescription(item.description || "");
    setSubcategoryId(item.subcategory_id);
    setIsReimbursable(Boolean(item.is_reimbursable));
    setTags(normalizeTags(item.tags));
    setTagDraft("");
    setReceiptBase64(null);
    setRemoveReceipt(false);
    setErrorMessage(null);
    setIsSaving(false);
  }, [item]);

  const isReimbursement = Boolean(
    item &&
      (item.reimburses_transaction_id != null ||
        (item.reimburses_mobile_event_id && item.reimburses_mobile_event_id.trim()))
  );
  const reimbursedAmt = Number(item?.reimbursed_amount || 0);

  const groupedSubcategories = useMemo(() => {
    const allowed = subcategories.filter((s) => {
      if (isReimbursement) return isIncomeSubcategory(s);
      if (reimbursedAmt > 0) return !isIncomeSubcategory(s);
      return true;
    });
    const groups: Record<string, SubcategoryItem[]> = {
      "Hucha / Subcategoría eliminada": [],
      "Necesidades (50%)": [],
      "Deseos (30%)": [],
      "Ahorro e Inversión (20%)": [],
      "Ingresos Netos": [],
    };
    if (item && item.subcategory_id && !allowed.some((s) => s.id === item.subcategory_id)) {
      groups["Hucha / Subcategoría eliminada"].push({
        id: item.subcategory_id,
        name: `${item.subcategory_name || `Subcategoría #${item.subcategory_id}`} (eliminada)`,
        category_id: 0,
        category_name: item.category_name || "Eliminada",
        category_type: item.type === "INCOME" ? "income" : "expense",
        is_frequent: false,
      });
    }
    allowed.forEach((s) => {
      const blk = classifyBudgetBlock(s);
      if (blk === "INCOME") groups["Ingresos Netos"].push(s);
      else if (blk === "NEEDS") groups["Necesidades (50%)"].push(s);
      else if (blk === "SAVINGS") groups["Ahorro e Inversión (20%)"].push(s);
      else groups["Deseos (30%)"].push(s);
    });
    return Object.entries(groups).filter(([, list]) => list.length > 0);
  }, [item, subcategories, isReimbursement, reimbursedAmt]);

  if (!item) return null;

  const parsedAmount = Number(amountStr.replace(",", "."));
  const selectedSubcat = subcategories.find((s) => s.id === subcategoryId) || null;
  const isSelectedIncome = selectedSubcat ? isIncomeSubcategory(selectedSubcat) : item.type === "INCOME";
  const currentReceiptPreview = removeReceipt
    ? null
    : receiptBase64 || item.receipt_base64 || getReceiptImageUrl(item.receipt_filename || item.receipt_url) || null;

  const handleAddTag = (raw?: string) => {
    const norm = normalizeSingleTag(raw !== undefined ? raw : tagDraft);
    if (!norm) {
      setTagDraft("");
      return;
    }
    setTags((prev) => normalizeTags([...prev, norm]));
    if (raw === undefined) setTagDraft("");
  };

  const handleToggleTag = (tag: string) => {
    setTags((prev) => (prev.includes(tag) ? prev.filter((t) => t !== tag) : normalizeTags([...prev, tag])));
  };

  const handlePhotoChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const img = new Image();
      img.onload = () => {
        const maxDim = 1280;
        let width = img.width;
        let height = img.height;
        if (width > height && width > maxDim) {
          height = Math.round((height * maxDim) / width);
          width = maxDim;
        } else if (height > maxDim) {
          width = Math.round((width * maxDim) / height);
          height = maxDim;
        }
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        if (ctx) {
          ctx.drawImage(img, 0, 0, width, height);
          setReceiptBase64(canvas.toDataURL("image/jpeg", 0.7));
          setRemoveReceipt(false);
        }
      };
      if (typeof ev.target?.result === "string") {
        img.src = ev.target.result;
      }
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  };

  const handleSubmit = async () => {
    setErrorMessage(null);
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setErrorMessage("Introduce un importe válido mayor que 0,00 €.");
      return;
    }
    if (reimbursedAmt > 0 && parsedAmount + 0.001 < reimbursedAmt) {
      setErrorMessage(
        `El importe no puede ser inferior a los reembolsos ya vinculados (${formatEuro(reimbursedAmt)}).`
      );
      return;
    }
    const pendingDraftTag = normalizeSingleTag(tagDraft);
    const explicitMerged = pendingDraftTag ? normalizeTags([...tags, pendingDraftTag]) : tags;
    const { cleanDescription, tags: finalTags } = extractHashtagsFromDescription(
      description.trim() || selectedSubcat?.name || item.subcategory_name,
      explicitMerged
    );

    const effSubcatId = selectedSubcat?.id ?? item.subcategory_id;
    const effSubcatName = selectedSubcat?.name ?? item.subcategory_name;
    const effType: "EXPENSE" | "INCOME" = isSelectedIncome ? "INCOME" : "EXPENSE";

    setIsSaving(true);
    try {
      const res = await onSave(item, {
        date: date || item.date,
        amount: Math.round(parsedAmount * 100) / 100,
        description: cleanDescription || effSubcatName,
        subcategory_id: effSubcatId,
        subcategory_name: effSubcatName,
        type: effType,
        is_reimbursable: effType === "EXPENSE" && !isReimbursement ? isReimbursable : false,
        tags: finalTags,
        receipt_base64: receiptBase64 || undefined,
        remove_receipt: removeReceipt,
      });
      if (res.ok) {
        onClose();
      } else {
        setErrorMessage(res.errorMessage || "No se pudo guardar la edición.");
      }
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/80 backdrop-blur-md animate-fade-in"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm max-h-[calc(var(--vvh,100vh)-24px)] overflow-y-auto no-scrollbar rounded-t-3xl sm:rounded-3xl bg-[#0F172A] border border-white/[0.10] p-4 pb-[max(env(safe-area-inset-bottom,12px),16px)] shadow-2xl flex flex-col gap-3"
        onClick={(e: { stopPropagation: () => void }) => e.stopPropagation()}
      >
        {/* Cabecera */}
        <div className="flex items-center justify-between pb-1 border-b border-white/[0.06]">
          <div>
            <h3 className="text-sm font-black text-slate-100 flex items-center gap-1.5">
              <span>✏️</span>
              <span>Editar Movimiento</span>
            </h3>
            <p className="text-[10.5px] text-slate-400 mt-0.5">
              {item.origin === "PC" ? "Registrado en PC" : "Registrado en Móvil"} · {formatDateDisplay(item.date)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl bg-slate-800/80 text-slate-400 hover:text-slate-100 active:scale-95"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Avisos de integridad Bizum */}
        {isReimbursement && (
          <div className="p-2.5 rounded-xl bg-sky-500/10 border border-sky-500/30 text-[10.5px] text-sky-200 flex items-start gap-2">
            <AlertTriangle className="w-3.5 h-3.5 text-sky-400 shrink-0 mt-0.5" />
            <span>
              Este movimiento es un <strong>reembolso vinculado</strong>: debe permanecer en Ingresos Netos y no superar el importe del gasto original.
            </span>
          </div>
        )}
        {!isReimbursement && reimbursedAmt > 0 && (
          <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[10.5px] text-amber-200 flex items-start gap-2">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
            <span>
              Gasto con <strong>{formatEuro(reimbursedAmt)}</strong> en reembolsos vinculados. El importe mínimo permitido es {formatEuro(reimbursedAmt)}.
            </span>
          </div>
        )}

        {/* Importe + Fecha */}
        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-1">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Importe (€)</span>
            <input
              type="text"
              inputMode="decimal"
              value={amountStr}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setAmountStr(e.target.value)}
              className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2 text-sm font-mono font-black text-emerald-300 focus:outline-none focus:border-emerald-500/60"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1">
              <Calendar className="w-3 h-3" />
              <span>Fecha</span>
            </span>
            <input
              type="date"
              value={date}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setDate(e.target.value)}
              className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-2.5 py-2 text-xs font-semibold text-slate-100 focus:outline-none focus:border-emerald-500/60"
            />
          </label>
        </div>

        {/* Subcategoría agrupada */}
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Subcategoría</span>
          <select
            value={subcategoryId}
            onChange={(e: ChangeEvent<HTMLSelectElement>) => setSubcategoryId(Number(e.target.value))}
            className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2 text-xs font-semibold text-slate-100 focus:outline-none focus:border-emerald-500/60"
          >
            {groupedSubcategories.map(([groupName, subs]) => (
              <optgroup key={groupName} label={groupName}>
                {subs.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>

        {/* Concepto */}
        <label className="flex flex-col gap-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Concepto</span>
          <input
            type="text"
            value={description}
            maxLength={100}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setDescription(e.target.value)}
            placeholder="Ej. Cena Trattoria #viaje-roma"
            className="w-full rounded-xl bg-[#070B12] border border-white/[0.10] px-3 py-2 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500/60"
          />
        </label>

        {/* Etiquetas # */}
        <div className="flex flex-col gap-1.5 rounded-2xl bg-[#070B12]/70 border border-white/[0.06] p-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-300 flex items-center gap-1">
              <Hash className="w-3 h-3" />
              <span>Etiquetas ({tags.length}/8)</span>
            </span>
          </div>

          {tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {tags.map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => handleToggleTag(t)}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[10.5px] font-bold active:scale-95"
                >
                  <span>{t}</span>
                  <X className="w-3 h-3 text-indigo-300" />
                </button>
              ))}
            </div>
          )}

          <div className="flex items-center gap-1.5">
            <input
              type="text"
              value={tagDraft}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setTagDraft(e.target.value)}
              onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  handleAddTag();
                }
              }}
              placeholder="Añadir etiqueta (ej. viaje-roma)..."
              maxLength={32}
              className="flex-1 rounded-xl bg-[#0F172A] border border-white/[0.08] px-2.5 py-1.5 text-[11px] text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-400/60"
            />
            <button
              type="button"
              onClick={() => handleAddTag()}
              className="px-2.5 py-1.5 rounded-xl bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[11px] font-bold active:scale-95 flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Añadir</span>
            </button>
          </div>

          {frequentTags.length > 0 && (
            <div className="flex items-center gap-1 overflow-x-auto no-scrollbar pt-0.5">
              {frequentTags.slice(0, 10).map((ft) => {
                const active = tags.includes(ft);
                return (
                  <button
                    key={ft}
                    type="button"
                    onClick={() => handleToggleTag(ft)}
                    className={`px-2 py-0.5 rounded-lg text-[10px] font-bold whitespace-nowrap shrink-0 border transition-all ${
                      active
                        ? "bg-indigo-500/30 border-indigo-400/60 text-indigo-100"
                        : "bg-[#0F172A] border-white/[0.06] text-slate-400 hover:text-indigo-200"
                    }`}
                  >
                    {ft}
                  </button>
                );
              })}
            </div>
          )}
          <p className="text-[9.5px] text-slate-500 leading-tight">
            💡 También puedes escribir <span className="text-indigo-300 font-semibold">#etiqueta</span> dentro del Concepto y se detectará sola al guardar.
          </p>
        </div>

        {/* Compartido + Ticket */}
        <div className="flex items-center justify-between gap-2">
          {!isSelectedIncome && !isReimbursement && reimbursedAmt <= 0 ? (
            <button
              type="button"
              onClick={() => setIsReimbursable((prev) => !prev)}
              className={`flex-1 py-2 px-3 rounded-xl border text-[11px] font-bold flex items-center justify-center gap-1.5 active:scale-95 transition-all ${
                isReimbursable
                  ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                  : "bg-[#070B12] border-white/[0.08] text-slate-400"
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              <span>{isReimbursable ? "🤝 Compartido" : "Marcar compartido"}</span>
            </button>
          ) : (
            <div className="flex-1" />
          )}

          <input
            type="file"
            accept="image/*"
            capture="environment"
            ref={fileInputRef}
            onChange={handlePhotoChange}
            className="hidden"
          />
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="py-2 px-3 rounded-xl bg-[#070B12] border border-white/[0.08] text-emerald-400 text-[11px] font-bold flex items-center gap-1.5 active:scale-95"
            >
              <Camera className="w-3.5 h-3.5" />
              <span>{currentReceiptPreview ? "Cambiar ticket" : "Añadir ticket"}</span>
            </button>
            {currentReceiptPreview && (
              <button
                type="button"
                onClick={() => {
                  setReceiptBase64(null);
                  setRemoveReceipt(true);
                }}
                className="p-2 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-[11px] font-bold active:scale-95"
                title="Quitar foto del ticket"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Error de validación */}
        {errorMessage && (
          <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/40 text-rose-200 text-[11px] font-semibold">
            {errorMessage}
          </div>
        )}

        {/* Botones de acción */}
        <div className="flex gap-2 pt-1">
          <button
            type="button"
            disabled={isSaving}
            onClick={onClose}
            className="flex-1 py-2.5 rounded-xl bg-[#172033] hover:bg-slate-800 border border-white/[0.08] text-slate-300 font-bold text-xs active:scale-95 transition-all"
          >
            Cancelar
          </button>
          <button
            type="button"
            disabled={isSaving}
            onClick={handleSubmit}
            className="flex-1 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-black text-xs active:scale-95 transition-all flex items-center justify-center gap-1.5 shadow-lg shadow-emerald-500/20 disabled:opacity-50"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{isSaving ? "Guardando..." : "Guardar Cambios"}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
