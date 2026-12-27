import { useState, useEffect, useMemo, useRef, ChangeEvent, KeyboardEvent } from "react";
import { Zap, Calendar, CheckCircle2, AlertTriangle, Sparkles, Camera, X, Users, Link2, Hash, Plus } from "lucide-react";
import { NumericKeypad } from "./NumericKeypad";
import { CategoryChips, getSubcategoryEmoji } from "./CategoryChips";
import { ConceptSuggestions } from "./ConceptSuggestions";
import { QuickPresetChips } from "./QuickPresetChips";
import { ManagePresetsModal } from "./ManagePresetsModal";
import {
  SubcategoryItem,
  MobileTransaction,
  MobileMonthlySummary,
  QuickPresetItem,
  HistoricalTransactionItem,
} from "../types";
import { formatDateDisplay, formatEuro, getLocalDateString } from "../utils/formatters";
import { extractHashtagsFromDescription, normalizeSingleTag, normalizeTags } from "../utils/tags";
import { isLinkedMobileReimbursement } from "../services/offlineEngine";
import {
  evaluateExpression,
  formatCalculatedAmount,
  formatExpressionDisplay,
  hasArithmeticOperator,
} from "../utils/calculator";
import { usePrivacyMode } from "../context/PrivacyContext";
import {
  ExpenseBudgetBlock,
  classifyBudgetBlock,
  isIncomeSubcategory,
} from "../utils/categories";
import {
  loadStoredQuickPresets,
  saveStoredQuickPresets,
  findMatchingSubcategory,
} from "../services/storage";

interface QuickCaptureViewProps {
  subcategories: SubcategoryItem[];
  frequentConcepts: string[];
  frequentTags?: string[];
  presets?: QuickPresetItem[];
  onUpdatePresets?: (updated: QuickPresetItem[]) => void;
  monthlySummary?: MobileMonthlySummary | null;
  monthlySummariesMap?: Record<string, MobileMonthlySummary>;
  localTransactions?: MobileTransaction[];
  historyCache?: HistoricalTransactionItem[];
  onSaveExpense: (tx: MobileTransaction) => void;
  onDeleteExpense?: (eventId: string) => void;
  onCreateSubcategory?: (name: string, categoryName: string) => Promise<SubcategoryItem | null> | SubcategoryItem | null;
}

interface ReimbursableCandidate {
  key: string;
  serverId: number;
  mobileEventId: string | null;
  description: string;
  subcategoryName: string;
  date: string;
  grossAmount: number;
  remainingAmount: number;
  isReimbursable: boolean;
}

export const QuickCaptureView = ({
  subcategories,
  frequentConcepts,
  frequentTags = [],
  presets: externalPresets,
  onUpdatePresets,
  monthlySummary,
  monthlySummariesMap,
  localTransactions = [],
  historyCache = [],
  onSaveExpense,
  onDeleteExpense,
  onCreateSubcategory,
}: QuickCaptureViewProps) => {
  const { isPrivacyMode } = usePrivacyMode();
  const [txType, setTxType] = useState<"EXPENSE" | "INCOME">("EXPENSE");
  const [activeBlock, setActiveBlock] = useState<ExpenseBudgetBlock>("WANTS");
  const [amountStr, setAmountStr] = useState("0");
  const [expressionPreview, setExpressionPreview] = useState("");
  const [isReimbursable, setIsReimbursable] = useState(false);
  const [reimburseTargetKey, setReimburseTargetKey] = useState<string | null>(null);
  const [selectedSubcat, setSelectedSubcat] = useState<SubcategoryItem | null>(null);
  const [concept, setConcept] = useState("");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [isTagPanelOpen, setIsTagPanelOpen] = useState(false);
  const [tagDraft, setTagDraft] = useState("");
  const [selectedDate, setSelectedDate] = useState(() => getLocalDateString());
  const [receiptBase64, setReceiptBase64] = useState<string | null>(null);
  const [toastInfo, setToastInfo] = useState<{ message: string; eventId?: string } | null>(null);
  const [internalPresets, setInternalPresets] = useState<QuickPresetItem[]>(loadStoredQuickPresets);
  const presets = externalPresets ?? internalPresets;
  const [isManageModalOpen, setIsManageModalOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Sincronizar subcategoría seleccionada y presets cuando llega el catálogo real desde el PC
  useEffect(() => {
    const relevant = subcategories.filter((s) =>
      txType === "INCOME" ? isIncomeSubcategory(s) : !isIncomeSubcategory(s)
    );
    setSelectedSubcat((prev) => {
      if (!prev) {
        return null; // Respetar selección explícita vacía (Opción 2b)
      }
      const refreshed =
        relevant.find((s) => s.id === prev.id) ||
        relevant.find((s) => s.name === prev.name);
      return refreshed || null;
    });

    if (subcategories.length > 0 && !externalPresets) {
      setInternalPresets((prevPresets) => {
        let changed = false;
        const nextPresets = prevPresets.map((p) => {
          const matched = findMatchingSubcategory(p, subcategories);
          if (matched && (!p.subcategory_id || p.subcategory_id !== matched.id || p.subcategory_name !== matched.name)) {
            changed = true;
            return { ...p, subcategory_id: matched.id, subcategory_name: matched.name };
          }
          return p;
        });
        if (changed) {
          saveStoredQuickPresets(nextPresets);
          return nextPresets;
        }
        return prevPresets;
      });
    }
  }, [subcategories, txType, externalPresets]);

  const handleTypeSwitch = (type: "EXPENSE" | "INCOME") => {
    setTxType(type);
    setReimburseTargetKey(null);
    if (type === "INCOME") {
      setIsReimbursable(false);
      const relevantSubcats = subcategories.filter((s) => isIncomeSubcategory(s));
      setSelectedSubcat(relevantSubcats.find((s) => s.is_frequent) || relevantSubcats[0] || null);
    } else {
      setSelectedSubcat(null);
    }
  };

  // Candidatos de gasto reciente (últimos 45 días) disponibles para compensar con un Bizum/reembolso
  const reimbursableCandidates = useMemo<ReimbursableCandidate[]>(() => {
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - 45);
    const cutoffIso = getLocalDateString(cutoff);

    const pendingReimbByEvt = new Map<string, number>();
    const pendingReimbById = new Map<number, number>();
    for (const lt of localTransactions) {
      if (lt.status !== "PENDING_SYNC" || !isLinkedMobileReimbursement(lt)) continue;
      const rAmt = Number(lt.amount) || 0;
      if (rAmt <= 0) continue;
      if (lt.reimburses_mobile_event_id) {
        const k = lt.reimburses_mobile_event_id.trim();
        pendingReimbByEvt.set(k, (pendingReimbByEvt.get(k) || 0) + rAmt);
      }
      if (lt.reimburses_transaction_id && lt.reimburses_transaction_id > 0) {
        const idK = Number(lt.reimburses_transaction_id);
        pendingReimbById.set(idK, (pendingReimbById.get(idK) || 0) + rAmt);
      }
    }

    const candidates: ReimbursableCandidate[] = [];
    const seenEventIds = new Set<string>();

    // 1. Gastos de historyCache marcados explícitamente como 🤝 Compartido (Spec 020 Fase 4)
    for (const h of historyCache) {
      if (
        !h.date ||
        h.date < cutoffIso ||
        h.type === "INCOME" ||
        !h.is_reimbursable ||
        h.reimburses_transaction_id != null ||
        h.reimburses_mobile_event_id
      ) {
        continue;
      }
      if (h.mobile_event_id) {
        seenEventIds.add(h.mobile_event_id);
      }
      const gross = Math.round((Number(h.amount) || 0) * 100) / 100;
      const serverReimb = Number(h.reimbursed_amount) || 0;
      const pendingLocal =
        (h.id > 0 ? pendingReimbById.get(h.id) || 0 : 0) +
        (h.mobile_event_id ? pendingReimbByEvt.get(h.mobile_event_id) || 0 : 0);
      const remaining = Math.round(Math.max(0, gross - serverReimb - pendingLocal) * 100) / 100;
      if (remaining <= 0.005) continue;

      candidates.push({
        key: `id:${h.id}`,
        serverId: h.id,
        mobileEventId: h.mobile_event_id || null,
        description: h.description || h.subcategory_name,
        subcategoryName: h.subcategory_name,
        date: h.date,
        grossAmount: gross,
        remainingAmount: remaining,
        isReimbursable: true,
      });
    }

    // 2. Gastos locales marcados como 🤝 Compartido aún no presentes en historyCache
    for (const lt of localTransactions) {
      if (
        lt.status === "SYNC_ERROR" ||
        !lt.date ||
        lt.date < cutoffIso ||
        lt.type === "INCOME" ||
        !lt.is_reimbursable ||
        isLinkedMobileReimbursement(lt) ||
        (lt.event_id && seenEventIds.has(lt.event_id))
      ) {
        continue;
      }
      const gross = Math.round((Number(lt.amount) || 0) * 100) / 100;
      const pendingLocal = lt.event_id ? pendingReimbByEvt.get(lt.event_id) || 0 : 0;
      const remaining = Math.round(Math.max(0, gross - pendingLocal) * 100) / 100;
      if (remaining <= 0.005) continue;

      candidates.push({
        key: `evt:${lt.event_id}`,
        serverId: 0,
        mobileEventId: lt.event_id,
        description: lt.description || lt.subcategory_name,
        subcategoryName: lt.subcategory_name,
        date: lt.date,
        grossAmount: gross,
        remainingAmount: remaining,
        isReimbursable: true,
      });
    }

    return candidates.sort((a, b) => b.date.localeCompare(a.date));
  }, [localTransactions, historyCache]);

  const selectedReimburseTarget = useMemo(
    () => reimbursableCandidates.find((c) => c.key === reimburseTargetKey) || null,
    [reimbursableCandidates, reimburseTargetKey]
  );

  const handleSelectBlock = (nextBlock: ExpenseBudgetBlock) => {
    if (nextBlock === activeBlock) return;
    setActiveBlock(nextBlock);
    setSelectedSubcat(null);
  };

  const handleSelectSubcategory = (subcat: SubcategoryItem) => {
    if (txType === "EXPENSE") {
      const block = classifyBudgetBlock(subcat);
      if (block !== "INCOME") {
        setActiveBlock(block);
      }
    }
    setSelectedSubcat(subcat);
  };

  // Captura y compresión client-side en Canvas HTML5 (< 200 KB)
  const handlePhotoCapture = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (event) => {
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
          const compressed = canvas.toDataURL("image/jpeg", 0.7);
          setReceiptBase64(compressed);
        }
      };
      if (typeof event.target?.result === "string") {
        img.src = event.target.result;
      }
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  };

  // Evaluar importe numérico de forma determinista (soporta expresiones aritméticas activas sin eval)
  const numericAmount = evaluateExpression(amountStr);
  const isExpressionActive = hasArithmeticOperator(amountStr);
  const resolvedAmountLabel = isExpressionActive
    ? formatCalculatedAmount(numericAmount)
    : amountStr;
  const isReimbursementOverLimit = Boolean(
    txType === "INCOME" &&
      selectedReimburseTarget &&
      numericAmount > selectedReimburseTarget.remainingAmount + 0.001
  );
  const canSave =
    numericAmount > 0 && selectedSubcat !== null && !isReimbursementOverLimit;

  // Lógica predictiva del semáforo de Deseos (30%) - solo aplica en modo Gasto
  const isWants =
    txType === "EXPENSE" &&
    selectedSubcat !== null &&
    (selectedSubcat.category_name.toLowerCase().includes("deseo") || selectedSubcat.category_id === 3);

  const txMonth = (selectedDate || getLocalDateString()).substring(0, 7);
  const activeCaptureSummary =
    monthlySummariesMap?.[txMonth] ||
    (monthlySummary?.month === txMonth ? monthlySummary : null);
  const wantsBudget = activeCaptureSummary?.wants?.budget || 0;
  const currentWantsSpent = activeCaptureSummary?.wants?.spent || 0;

  let wantsAlert = null;
  if (isWants && wantsBudget > 0) {
    const projectedSpent = currentWantsSpent + numericAmount;
    const remainingAfter = wantsBudget - projectedSpent;
    const projectedRatio = projectedSpent / wantsBudget;

    if (projectedRatio >= 1.0) {
      wantsAlert = {
        level: "OVER_LIMIT" as const,
        title: "🚨 Techo de Deseos Superado",
        desc: `Excederás tu presupuesto de ocio en ${formatEuro(Math.abs(remainingAfter))} (Proyectado: ${formatEuro(projectedSpent)} / ${formatEuro(wantsBudget)})`,
        bgColor: "bg-rose-950/40",
        borderColor: "border-rose-500/60",
        textColor: "text-rose-400",
        badge: "Déficit Ocio",
        badgeClass: "bg-rose-500 text-white",
      };
    } else if (projectedRatio >= 0.80) {
      wantsAlert = {
        level: "WARNING" as const,
        title: "⚠️ Atención: Cerca del Límite",
        desc: `Quedarán solo ${formatEuro(remainingAfter)} disponibles de ocio este mes (${Math.round(projectedRatio * 100)}% consumido)`,
        bgColor: "bg-amber-950/40",
        borderColor: "border-amber-500/50",
        textColor: "text-amber-400",
        badge: "Consumo Alto",
        badgeClass: "bg-amber-500 text-slate-950 font-bold",
      };
    } else {
      wantsAlert = {
        level: "OPTIMAL" as const,
        title: "🟢 Margen de Ocio Saludable",
        desc: `Quedarán ${formatEuro(remainingAfter)} disponibles en Deseos (${Math.round(projectedRatio * 100)}% consumido)`,
        bgColor: "bg-emerald-950/20",
        borderColor: "border-emerald-500/30",
        textColor: "text-emerald-400",
        badge: "Margen OK",
        badgeClass: "bg-emerald-500/20 text-emerald-400",
      };
    }
  }

  const handleSave = () => {
    if (!canSave || !selectedSubcat) return;

    if (typeof navigator !== "undefined" && navigator.vibrate) {
      navigator.vibrate(40);
    }

    const rawDescription =
      concept.trim() ||
      (txType === "INCOME" && selectedReimburseTarget
        ? `Reembolso Bizum - ${selectedReimburseTarget.description}`
        : selectedSubcat.name);
    const pendingDraftTag = normalizeSingleTag(tagDraft);
    const mergedExplicitTags = pendingDraftTag
      ? normalizeTags([...selectedTags, pendingDraftTag])
      : selectedTags;
    const { cleanDescription, tags: finalTags } = extractHashtagsFromDescription(
      rawDescription,
      mergedExplicitTags
    );

    const newTx: MobileTransaction = {
      event_id: `mob-${Date.now()}-${Math.random().toString(36).substring(2, 9)}`,
      scope: "PERSONAL",
      type: txType,
      amount: Math.round(numericAmount * 100) / 100,
      description: cleanDescription || selectedSubcat.name,
      date: selectedDate,
      subcategory_id: selectedSubcat.id,
      subcategory_name: selectedSubcat.name,
      created_at_utc: new Date().toISOString(),
      status: "PENDING_SYNC",
      receipt_base64: receiptBase64 || undefined,
      is_reimbursable: txType === "EXPENSE" ? isReimbursable : false,
      reimburses_transaction_id:
        txType === "INCOME" && selectedReimburseTarget && selectedReimburseTarget.serverId > 0
          ? selectedReimburseTarget.serverId
          : null,
      reimburses_mobile_event_id:
        txType === "INCOME" && selectedReimburseTarget
          ? selectedReimburseTarget.mobileEventId
          : null,
      tags: finalTags,
    };

    onSaveExpense(newTx);

    // Resetear formulario inmediatamente (< 100 ms)
    setAmountStr("0");
    setExpressionPreview("");
    setConcept("");
    setSelectedTags([]);
    setTagDraft("");
    setIsTagPanelOpen(false);
    setReceiptBase64(null);
    setIsReimbursable(false);
    setReimburseTargetKey(null);
    setToastInfo({
      message:
        txType === "INCOME" && selectedReimburseTarget
          ? "¡Reembolso vinculado al gasto neto!"
          : `¡${txType === "INCOME" ? "Ingreso" : "Gasto"} guardado correctamente!`,
      eventId: newTx.event_id,
    });
    setTimeout(() => setToastInfo(null), 3000);
  };

  // Atajos Rápidos: Tap corto (precarga de formulario)
  const handleSelectPreset = (preset: QuickPresetItem) => {
    setTxType("EXPENSE");
    setExpressionPreview("");
    setAmountStr(preset.amount.toString().replace(".", ","));
    const matched = findMatchingSubcategory(preset, subcategories);
    if (matched) {
      const block = classifyBudgetBlock(matched);
      if (block !== "INCOME") {
        setActiveBlock(block);
      }
      setSelectedSubcat(matched);
    }
    setConcept(preset.concept || preset.name);
  };

  // Atajos Rápidos: Pulsación larga (1-Tap directo con salvaguarda)
  const handleDirectSavePreset = (preset: QuickPresetItem) => {
    const targetSubcat =
      findMatchingSubcategory(preset, subcategories) ||
      selectedSubcat ||
      subcategories[0];

    if (!targetSubcat) return;

    // Salvaguarda del Techo de Presupuesto de Deseos (Fase 10)
    const isWants =
      targetSubcat.category_name.toLowerCase().includes("deseo") ||
      targetSubcat.category_id === 3;

    if (isWants && wantsBudget > 0) {
      const projectedSpent = currentWantsSpent + preset.amount;
      if (projectedSpent >= wantsBudget) {
        // Bloqueo de 1-Tap: precargar formulario y alertar con semáforo rojo
        if (typeof navigator !== "undefined" && navigator.vibrate) {
          navigator.vibrate([40, 60, 40]);
        }
        handleSelectPreset(preset);
        return;
      }
    }

    if (typeof navigator !== "undefined" && navigator.vibrate) {
      navigator.vibrate(40);
    }

    const newTx: MobileTransaction = {
      event_id: `mob-${Date.now()}-${Math.random().toString(36).substring(2, 9)}`,
      scope: "PERSONAL",
      type: "EXPENSE",
      amount: Math.round(preset.amount * 100) / 100,
      description: preset.concept.trim() || preset.name,
      date: selectedDate,
      subcategory_id: targetSubcat.id,
      subcategory_name: targetSubcat.name,
      created_at_utc: new Date().toISOString(),
      status: "PENDING_SYNC",
    };

    onSaveExpense(newTx);

    setToastInfo({
      message: `¡${preset.emoji} ${preset.name} (${isPrivacyMode ? formatEuro(preset.amount) : `${preset.amount.toFixed(2).replace(".", ",")} €`}) guardado!`,
      eventId: newTx.event_id,
    });
    setTimeout(() => {
      setToastInfo(null);
    }, 4000);
  };

  const handleSavePresets = (updated: QuickPresetItem[]) => {
    if (onUpdatePresets) {
      onUpdatePresets(updated);
    } else {
      setInternalPresets(updated);
      saveStoredQuickPresets(updated);
    }
  };

  const handleToggleCaptureTag = (tag: string) => {
    setSelectedTags((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : normalizeTags([...prev, tag])
    );
  };

  const handleAddCaptureTagDraft = () => {
    const norm = normalizeSingleTag(tagDraft);
    if (!norm) {
      setTagDraft("");
      return;
    }
    setSelectedTags((prev) => normalizeTags([...prev, norm]));
    setTagDraft("");
  };

  return (
    <div className="flex-1 flex flex-col gap-1.5 max-w-sm mx-auto w-full px-3 py-2 pb-4 overflow-y-auto no-scrollbar">
      {/* Toast de confirmación rápida con soporte para Deshacer (1-Tap) y Safe-Area iOS */}
      {toastInfo && (
        <div className="fixed top-[calc(12px+env(safe-area-inset-top,0px))] inset-x-3 z-50 flex justify-center pointer-events-none">
          <div className="pointer-events-auto max-w-full bg-emerald-500 text-slate-950 font-bold px-3.5 py-1.5 rounded-full shadow-lg flex items-center gap-2 text-xs animate-fade-in">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span className="leading-tight">{toastInfo.message}</span>
            {toastInfo.eventId && onDeleteExpense && (
              <button
                type="button"
                onClick={() => {
                  onDeleteExpense(toastInfo.eventId!);
                  setToastInfo(null);
                }}
                className="bg-slate-950 text-white font-bold px-2 py-0.5 rounded-full text-[10px] hover:bg-slate-800 active:scale-95 transition-all ml-1 shrink-0"
              >
                Deshacer
              </button>
            )}
          </div>
        </div>
      )}

      {/* Cabecera compacta: Ámbito, Selector de Tipo y Fecha */}
      <div className="flex items-center justify-between pb-1 pt-0.5 gap-1.5">
        <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#0F172A] border border-white/[0.08] text-[10.5px] font-semibold text-slate-300 shrink-0">
          <span>👤</span>
          <span>Personal</span>
        </div>

        {/* Selector de Tipo: Gasto / Ingreso (Fase 13) */}
        <div className="flex bg-[#0F172A] p-0.5 rounded-full border border-white/[0.08] gap-0.5 shrink-0">
          <button
            type="button"
            onClick={() => handleTypeSwitch("EXPENSE")}
            className={`py-0.5 px-2.5 rounded-full text-[10.5px] font-bold transition-all flex items-center gap-1 ${
              txType === "EXPENSE"
                ? "bg-rose-500/20 text-rose-300 border border-rose-500/40 shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-rose-400" />
            <span>Gasto</span>
          </button>
          <button
            type="button"
            onClick={() => handleTypeSwitch("INCOME")}
            className={`py-0.5 px-2.5 rounded-full text-[10.5px] font-bold transition-all flex items-center gap-1 ${
              txType === "INCOME"
                ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            <span>Ingreso</span>
          </button>
        </div>

        {/* Selector de Fecha */}
        <label className="relative inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#0F172A] border border-white/[0.08] text-[10.5px] font-medium text-slate-300 cursor-pointer active:bg-slate-800 shrink-0">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>{formatDateDisplay(selectedDate)}</span>
          <input
            type="date"
            value={selectedDate}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setSelectedDate(e.target.value || getLocalDateString())}
            className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
          />
        </label>
      </div>

      {/* Atajos Rápidos de Importe y Presets Frecuentes 1-Tap (Fase 14) */}
      {txType === "EXPENSE" && (
        <QuickPresetChips
          presets={presets}
          onSelectPreset={handleSelectPreset}
          onDirectSave={handleDirectSavePreset}
          onOpenManageModal={() => setIsManageModalOpen(true)}
        />
      )}

      {/* Display Hero del Importe (permanece visible en Modo Privacidad según RF-1) */}
      <div className="flex flex-col items-center justify-center my-0.5 py-0.5">
        {(isExpressionActive || expressionPreview) && (
          <div className="text-[11px] font-mono font-semibold text-sky-300/90 bg-sky-500/10 border border-sky-500/20 rounded-full px-2.5 py-0.5 mb-0.5">
            {isExpressionActive
              ? `${formatExpressionDisplay(amountStr)} = ${resolvedAmountLabel} €`
              : expressionPreview}
          </div>
        )}
        <div className="flex items-baseline justify-center gap-1 text-slate-100 font-mono select-none max-w-full px-2">
          <span className="text-2xl font-light text-slate-500">€</span>
          <span className={`${
            amountStr.length > 10
              ? "text-2xl sm:text-3xl"
              : amountStr.length > 7
              ? "text-3xl sm:text-4xl"
              : "text-4xl sm:text-5xl"
          } font-black tracking-tight truncate ${
            txType === "INCOME"
              ? "text-emerald-400"
              : wantsAlert?.level === "OVER_LIMIT"
              ? "text-rose-400"
              : wantsAlert?.level === "WARNING"
              ? "text-amber-400"
              : "text-emerald-400"
          }`}>
            {txType === "INCOME"
              ? `+${isExpressionActive ? formatExpressionDisplay(amountStr) : amountStr}`
              : isExpressionActive
              ? formatExpressionDisplay(amountStr)
              : amountStr}
          </span>
        </div>

        {/* Semáforo Predictivo de Techo de Deseos como Micro-Badge flotante (Fase 10) */}
        {wantsAlert && (
          <div
            className={`mt-1 px-2.5 py-1 rounded-full border ${wantsAlert.borderColor} ${wantsAlert.bgColor} flex items-center gap-1.5 shadow-sm transition-all duration-200 animate-fade-in max-w-xs`}
          >
            {wantsAlert.level === "OVER_LIMIT" ? (
              <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0 animate-pulse" />
            ) : wantsAlert.level === "WARNING" ? (
              <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            ) : (
              <Sparkles className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
            )}
            <span className={`text-[10px] font-bold ${wantsAlert.textColor} truncate`}>
              {wantsAlert.desc}
            </span>
          </div>
        )}

        {/* Aviso si el reembolso supera el saldo pendiente del gasto vinculado */}
        {isReimbursementOverLimit && selectedReimburseTarget && (
          <div className="mt-1 px-2.5 py-1 rounded-full border border-rose-500/60 bg-rose-950/40 flex items-center gap-1.5 shadow-sm max-w-xs">
            <AlertTriangle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
            <span className="text-[10px] font-bold text-rose-300 truncate">
              Supera el pendiente reembolsable ({formatEuro(selectedReimburseTarget.remainingAmount)})
            </span>
          </div>
        )}
      </div>

      {/* Selector de Reembolso Bizum (en modo Ingreso) o Píldora Gasto Compartido (en modo Gasto) — Spec 020 RF-3 */}
      {txType === "INCOME" && reimbursableCandidates.length > 0 && (
        <div className="rounded-2xl bg-[#0F172A] border border-sky-500/25 p-2 flex flex-col gap-1.5 shadow-sm">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[10px] font-extrabold uppercase tracking-wider text-sky-300 flex items-center gap-1">
              <Link2 className="w-3 h-3 text-sky-400" />
              <span>🔗 Compensar un gasto reciente (Bizum)</span>
            </span>
            {selectedReimburseTarget && (
              <button
                type="button"
                onClick={() => setReimburseTargetKey(null)}
                className="text-[10px] font-bold text-slate-400 hover:text-rose-300 px-1.5 py-0.5 rounded bg-slate-800/80"
              >
                Desvincular
              </button>
            )}
          </div>
          <select
            value={reimburseTargetKey || ""}
            onChange={(e: ChangeEvent<HTMLSelectElement>) => {
              const nextKey = e.target.value || null;
              setReimburseTargetKey(nextKey);
              if (nextKey) {
                const target = reimbursableCandidates.find((c) => c.key === nextKey);
                if (target && !concept.trim()) {
                  setConcept(`Reembolso Bizum - ${target.description}`);
                }
                // Autoseleccionar canónicamente 'Devoluciones y Reembolsos' (Spec 020 Fase 4)
                const incomeSubcats = subcategories.filter((s) => isIncomeSubcategory(s));
                const canonicalReimbSub =
                  incomeSubcats.find((s) => s.name.toLowerCase().includes("devoluciones y reembolsos")) ||
                  incomeSubcats.find((s) => {
                    const n = s.name.toLowerCase();
                    return n.includes("reembolso") || n.includes("devolucion") || n.includes("devolución");
                  });
                if (canonicalReimbSub) {
                  setSelectedSubcat(canonicalReimbSub);
                }
              }
            }}
            className="w-full rounded-xl bg-[#070B12] border border-white/[0.08] px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 focus:outline-none focus:border-sky-500/60"
          >
            <option value="">No vincular (Ingreso ordinario)</option>
            {reimbursableCandidates.map((cand) => (
              <option key={cand.key} value={cand.key}>
                🤝 {cand.description} ({formatDateDisplay(cand.date)}) — Pendiente: {formatEuro(cand.remainingAmount)}
              </option>
            ))}
          </select>
          {selectedReimburseTarget && (
            <div className="flex items-center justify-between gap-1.5 px-1 text-[10px] text-sky-200/90">
              <span className="truncate">
                Descuenta de <strong>{selectedReimburseTarget.subcategoryName}</strong> (no infla ingresos)
              </span>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  onClick={() => {
                    setExpressionPreview("");
                    setAmountStr(formatCalculatedAmount(selectedReimburseTarget.remainingAmount / 2));
                  }}
                  className="px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 font-bold active:scale-95"
                >
                  50%
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setExpressionPreview("");
                    setAmountStr(formatCalculatedAmount(selectedReimburseTarget.remainingAmount));
                  }}
                  className="px-1.5 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 font-bold active:scale-95"
                >
                  Máx
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Selector jerárquico Categoría -> Subcategoría (RF-26) */}
      <div className="my-0.5 flex flex-col gap-1">
        <div className="flex items-center justify-between text-[10px] text-slate-400 px-0.5">
          <span className="font-bold uppercase tracking-wider">
            {txType === "INCOME" ? "Subcategoría de ingreso:" : "Categoría y subcategoría:"}
          </span>
          <span
            className={`font-extrabold rounded-lg px-2 py-0.5 truncate max-w-[190px] border ${
              selectedSubcat
                ? "text-emerald-400 bg-emerald-500/[0.12] border-emerald-500/30"
                : "text-slate-400 bg-slate-900 border-white/[0.06]"
            }`}
          >
            {selectedSubcat ? `${getSubcategoryEmoji(selectedSubcat.name)} ${selectedSubcat.name}` : "Sin elegir"}
          </span>
        </div>
        <CategoryChips
          subcategories={subcategories.filter((s) =>
            txType === "INCOME" ? isIncomeSubcategory(s) : !isIncomeSubcategory(s)
          )}
          selectedSubcategoryId={selectedSubcat?.id || null}
          onSelectSubcategory={handleSelectSubcategory}
          onCreateSubcategory={onCreateSubcategory}
          txType={txType}
          activeBlock={activeBlock}
          onSelectBlock={handleSelectBlock}
        />
      </div>

      {/* Concepto + Compartido + Cámara (Fila 1) y 2/3 Conceptos Frecuentes + 1/3 # Etiqueta (Fila 2) */}
      <div className="my-0.5 w-full">
        <input
          type="file"
          accept="image/*"
          capture="environment"
          ref={fileInputRef}
          onChange={handlePhotoCapture}
          className="hidden"
        />
        <ConceptSuggestions
          concept={concept}
          onChangeConcept={(val) => setConcept(val)}
          frequentConcepts={frequentConcepts}
          rightSlot={
            <div className="flex items-center gap-1.5 shrink-0">
              {txType === "EXPENSE" && (
                <button
                  type="button"
                  onClick={() => setIsReimbursable((prev) => !prev)}
                  className={`h-[34px] px-2.5 flex items-center gap-1 rounded-xl border text-[10.5px] font-bold active:scale-95 transition-all shadow-sm shrink-0 ${
                    isReimbursable
                      ? "bg-sky-500/20 border-sky-400/50 text-sky-300"
                      : "bg-[#0F172A] border-white/[0.08] text-slate-400 hover:text-slate-200"
                  }`}
                  title="Marcar gasto compartido (esperas Bizum/reembolso)"
                >
                  <Users className="w-3.5 h-3.5" />
                  <span>Compartido</span>
                </button>
              )}

              {!receiptBase64 ? (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="h-[34px] w-[38px] flex items-center justify-center rounded-xl bg-[#0F172A] border border-white/[0.08] text-slate-300 hover:text-emerald-400 active:scale-95 transition-all shadow-sm shrink-0"
                  title="Adjuntar foto del ticket"
                >
                  <Camera className="w-4 h-4 text-emerald-400" />
                </button>
              ) : (
                <div className="h-[34px] flex items-center gap-1.5 px-1.5 bg-emerald-500/10 border border-emerald-500/30 rounded-xl shrink-0">
                  <img
                    src={receiptBase64}
                    alt="Ticket adjunto"
                    className="w-6 h-6 object-cover rounded-lg border border-emerald-500/40"
                  />
                  <button
                    type="button"
                    onClick={() => setReceiptBase64(null)}
                    className="p-1 rounded-full text-slate-400 hover:text-rose-400 active:bg-slate-800"
                    title="Quitar foto"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </div>
          }
          secondRowRightSlot={
            <button
              type="button"
              onClick={() => setIsTagPanelOpen((prev) => !prev)}
              className={`w-[116px] py-1 px-2.5 rounded-lg border text-[10.5px] font-bold flex items-center justify-center gap-1 active:scale-95 transition-all shadow-sm ${
                selectedTags.length > 0 || isTagPanelOpen
                  ? "bg-indigo-500/20 border-indigo-400/50 text-indigo-200"
                  : "bg-[#0F172A] border-white/[0.08] text-slate-400 hover:text-indigo-200"
              }`}
              title="Añadir etiquetas #hashtag a este movimiento"
            >
              <Hash className="w-3 h-3 shrink-0" />
              <span className="truncate">
                {selectedTags.length > 0 ? `Etiqueta (${selectedTags.length})` : "Etiqueta"}
              </span>
            </button>
          }
          belowSlot={
            (isTagPanelOpen || selectedTags.length > 0) ? (
              <div className="rounded-xl bg-[#0F172A] border border-indigo-500/25 p-2 flex flex-col gap-1.5 animate-fade-in">
                {selectedTags.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {selectedTags.map((tag) => (
                      <button
                        key={tag}
                        type="button"
                        onClick={() => handleToggleCaptureTag(tag)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-500/25 border border-indigo-400/40 text-indigo-100 text-[10px] font-bold active:scale-95"
                      >
                        <span>{tag}</span>
                        <X className="w-2.5 h-2.5" />
                      </button>
                    ))}
                  </div>
                )}

                {isTagPanelOpen && (
                  <>
                    {frequentTags.length > 0 && (
                      <div className="flex items-center gap-1 overflow-x-auto no-scrollbar py-0.5">
                        {frequentTags.slice(0, 10).map((ft) => {
                          const active = selectedTags.includes(ft);
                          return (
                            <button
                              key={ft}
                              type="button"
                              onClick={() => handleToggleCaptureTag(ft)}
                              className={`px-2 py-0.5 rounded-md text-[10px] font-bold whitespace-nowrap shrink-0 border transition-all ${
                                active
                                  ? "bg-indigo-500/30 border-indigo-400/60 text-indigo-100"
                                  : "bg-[#070B12] border-white/[0.06] text-slate-400 hover:text-indigo-200"
                              }`}
                            >
                              {ft}
                            </button>
                          );
                        })}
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
                            handleAddCaptureTagDraft();
                          }
                        }}
                        placeholder="+ nueva etiqueta (ej. viaje-roma)"
                        maxLength={32}
                        className="flex-1 rounded-lg bg-[#070B12] border border-white/[0.08] px-2.5 py-1 text-[10.5px] text-slate-100 placeholder-slate-500 focus:outline-none focus:border-indigo-400/60"
                      />
                      <button
                        type="button"
                        onClick={handleAddCaptureTagDraft}
                        className="px-2 py-1 rounded-lg bg-indigo-500/20 border border-indigo-400/40 text-indigo-200 text-[10.5px] font-bold active:scale-95 flex items-center gap-0.5"
                      >
                        <Plus className="w-3 h-3" />
                        <span>Añadir</span>
                      </button>
                    </div>

                    <p className="text-[9.5px] text-slate-400 leading-tight px-0.5">
                      💡 También puedes escribir <span className="text-indigo-300 font-semibold">#etiqueta</span> directamente en el Concepto y se detectará sola al guardar.
                    </p>
                  </>
                )}
              </div>
            ) : null
          }
        />
      </div>

      {/* Teclado Numérico Ergonómico con Calculadora Integrada */}
      <div className="my-0.5">
        <NumericKeypad
          amountString={amountStr}
          onChangeAmount={(val) => setAmountStr(val)}
          onExpressionResolved={(preview) => setExpressionPreview(preview)}
        />
      </div>

      {/* Botón Prominente de Guardado */}
      <div className="pt-1.5 pb-0.5">
        <button
          type="button"
          disabled={!canSave}
          onClick={handleSave}
          className={`w-full py-3 rounded-2xl flex items-center justify-center gap-2 font-black text-sm tracking-wide transition-all select-none shadow-lg ${
            canSave
              ? "bg-gradient-to-r from-emerald-500 to-emerald-400 hover:from-emerald-400 hover:to-emerald-300 text-slate-950 shadow-emerald-500/25 active:scale-[0.98]"
              : "bg-[#0F172A] border border-white/[0.06] text-slate-600 cursor-not-allowed opacity-50"
          }`}
        >
          <Zap className="w-4 h-4 fill-current" />
          <span>
            {numericAmount <= 0
              ? "Introduce un importe"
              : !selectedSubcat
              ? "Selecciona una subcategoría"
              : isReimbursementOverLimit
              ? "Importe mayor al pendiente"
              : txType === "INCOME"
              ? selectedReimburseTarget
                ? `Vincular Reembolso (+${resolvedAmountLabel} €)`
                : `Guardar Ingreso (+${resolvedAmountLabel} €)`
              : `Guardar Gasto (${resolvedAmountLabel} €)`}
          </span>
        </button>
      </div>
      {/* Modal de Gestión de Atajos Rápidos */}
      <ManagePresetsModal
        isOpen={isManageModalOpen}
        presets={presets}
        subcategories={subcategories}
        onClose={() => setIsManageModalOpen(false)}
        onSavePresets={handleSavePresets}
      />
    </div>
  );
};
