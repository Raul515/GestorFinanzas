import { ChangeEvent, useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Briefcase,
  Check,
  Compass,
  Pause,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
} from "lucide-react";
import {
  FixedCommitmentBlock,
  FixedCommitmentsTemplatesResponse,
  FixedCommitmentTemplateItem,
  MonthlyFixedCommitmentItem,
  SubcategoryItem,
} from "../types";
import {
  createMobileFixedTemplate,
  deleteMobileFixedTemplate,
  fetchMobileFixedTemplates,
  fetchMobileMonthlyFixedCommitments,
  resetMobileMonthlyFixedCommitment,
  updateMobileFixedTemplate,
  updateMobileMonthlyFixedCommitmentAmount,
} from "../services/api";
import { classifyBudgetBlock } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface FixedCommitmentsModalProps {
  isOpen: boolean;
  monthStr: string;
  monthLabel: string;
  isServerOnline: boolean;
  subcategories: SubcategoryItem[];
  cachedMonthlyItems: MonthlyFixedCommitmentItem[];
  initialTab?: "cycle" | "templates";
  onClose: () => void;
  onOpenWizard: () => void;
  onDataChanged: (toastMsg: string) => void;
}

const BLOCK_META: Record<
  FixedCommitmentBlock,
  { label: string; colorClass: string; badgeClass: string }
> = {
  INCOME: {
    label: "Ingresos Fijos",
    colorClass: "text-sky-400",
    badgeClass: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  },
  NEEDS: {
    label: "Necesidades Fijas (50%)",
    colorClass: "text-emerald-400",
    badgeClass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  },
  WANTS: {
    label: "Deseos Fijos (30%)",
    colorClass: "text-amber-400",
    badgeClass: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  },
  SAVINGS: {
    label: "Ahorro Fijo en Huchas (20%)",
    colorClass: "text-indigo-400",
    badgeClass: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  },
};

const BLOCK_KEYS: FixedCommitmentBlock[] = ["INCOME", "NEEDS", "WANTS", "SAVINGS"];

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

const isIncomeSub = (sub: SubcategoryItem): boolean =>
  sub.category_type === "income" ||
  (sub.category_name || "").toLowerCase().includes("ingreso");

const parseAmount = (raw: string): number => {
  const num = Number((raw || "").replace(",", ".").trim());
  return Number.isFinite(num) && num >= 0 ? Math.round(num * 100) / 100 : 0;
};

export const FixedCommitmentsModal = ({
  isOpen,
  monthStr,
  monthLabel,
  isServerOnline,
  subcategories,
  cachedMonthlyItems,
  initialTab = "cycle",
  onClose,
  onOpenWizard,
  onDataChanged,
}: FixedCommitmentsModalProps) => {
  usePrivacyMode();
  const displayMonthLabel =
    monthLabel && !/^\d{4}-\d{2}$/.test(monthLabel.trim())
      ? monthLabel
      : formatMonthLabelEs(monthStr);
  const [tab, setTab] = useState<"cycle" | "templates">(initialTab);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [monthlyItems, setMonthlyItems] = useState<MonthlyFixedCommitmentItem[]>(cachedMonthlyItems);
  const [isFutureUninitialized, setIsFutureUninitialized] = useState(false);
  const [editingMonthlyId, setEditingMonthlyId] = useState<number | null>(null);
  const [editingMonthlyAmt, setEditingMonthlyAmt] = useState("");

  const [templatesResp, setTemplatesResp] = useState<FixedCommitmentsTemplatesResponse | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [newName, setNewName] = useState("");
  const [newSubId, setNewSubId] = useState<number>(() => subcategories[0]?.id || 0);
  const [newAmt, setNewAmt] = useState("");
  const [newDay, setNewDay] = useState<number | null>(null);
  const [newPropagate, setNewPropagate] = useState(true);

  const [editingTplId, setEditingTplId] = useState<number | null>(null);
  const [edTplName, setEdTplName] = useState("");
  const [edTplSubId, setEdTplSubId] = useState<number>(0);
  const [edTplAmt, setEdTplAmt] = useState("");
  const [edTplDay, setEdTplDay] = useState<number | null>(null);
  const [edTplPropagate, setEdTplPropagate] = useState(true);
  const [confirmDeleteTplId, setConfirmDeleteTplId] = useState<number | null>(null);

  const groupedSubs = useMemo(() => {
    const groups: Record<FixedCommitmentBlock, SubcategoryItem[]> = {
      INCOME: [],
      NEEDS: [],
      WANTS: [],
      SAVINGS: [],
    };
    subcategories.forEach((s) => {
      if (isIncomeSub(s)) groups.INCOME.push(s);
      else groups[classifyBudgetBlock(s)].push(s);
    });
    return groups;
  }, [subcategories]);

  const loadAll = useCallback(async () => {
    setErrorMsg(null);
    if (!isServerOnline) {
      setMonthlyItems(cachedMonthlyItems);
      return;
    }
    setLoading(true);
    try {
      const [mRes, tRes] = await Promise.all([
        fetchMobileMonthlyFixedCommitments(monthStr),
        fetchMobileFixedTemplates(),
      ]);
      if (mRes) {
        setMonthlyItems(mRes.items || []);
        setIsFutureUninitialized(Boolean(mRes.is_future_uninitialized));
      } else {
        setMonthlyItems(cachedMonthlyItems);
      }
      if (tRes) {
        setTemplatesResp(tRes);
      }
    } finally {
      setLoading(false);
    }
  }, [isServerOnline, monthStr, cachedMonthlyItems]);

  useEffect(() => {
    if (subcategories.length > 0 && newSubId === 0) {
      setNewSubId(subcategories[0].id);
    }
  }, [subcategories, newSubId]);

  useEffect(() => {
    if (!isOpen) return;
    setTab(initialTab);
    setEditingMonthlyId(null);
    setEditingTplId(null);
    setConfirmDeleteTplId(null);
    setShowAddForm(false);
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, initialTab, monthStr, isServerOnline]);

  const cycleTotals = useMemo(() => {
    let inc = 0;
    let exp = 0;
    monthlyItems.forEach((i) => {
      if (i.block === "INCOME") inc += i.amount;
      else exp += i.amount;
    });
    return {
      income: Math.round(inc * 100) / 100,
      expenses: Math.round(exp * 100) / 100,
      free: Math.round((inc - exp) * 100) / 100,
    };
  }, [monthlyItems]);

  if (!isOpen) return null;

  const handleSaveMonthlyAmt = async (itemId: number) => {
    setBusyId(itemId);
    setErrorMsg(null);
    try {
      const res = await updateMobileMonthlyFixedCommitmentAmount(itemId, parseAmount(editingMonthlyAmt));
      if (res.ok) {
        setEditingMonthlyId(null);
        await loadAll();
        onDataChanged("Importe del ciclo actualizado.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo actualizar el importe.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleResetMonthly = async (itemId: number) => {
    setBusyId(itemId);
    setErrorMsg(null);
    try {
      const res = await resetMobileMonthlyFixedCommitment(itemId);
      if (res.ok) {
        setEditingMonthlyId(null);
        await loadAll();
        onDataChanged("Importe restablecido a la plantilla.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo restablecer el importe.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleCreateTemplate = async () => {
    if (!newName.trim()) {
      setErrorMsg("Introduce un nombre para la partida fija.");
      return;
    }
    setBusyId(-1);
    setErrorMsg(null);
    try {
      const res = await createMobileFixedTemplate({
        name: newName.trim(),
        subcategory_id: newSubId || subcategories[0]?.id || 0,
        amount: parseAmount(newAmt),
        charge_day: newDay,
        is_active: true,
        propagate_to_current_cycle: newPropagate,
      });
      if (res.ok) {
        setNewName("");
        setNewAmt("");
        setNewDay(null);
        setShowAddForm(false);
        await loadAll();
        onDataChanged("Partida fija añadida.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo crear la partida fija.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const startEditTemplate = (tpl: FixedCommitmentTemplateItem) => {
    setEditingTplId(tpl.id);
    setEdTplName(tpl.name);
    setEdTplSubId(tpl.subcategory_id);
    setEdTplAmt(String(tpl.amount));
    setEdTplDay(tpl.charge_day ?? null);
    setEdTplPropagate(true);
    setConfirmDeleteTplId(null);
  };

  const handleSaveTemplate = async (tplId: number) => {
    if (!edTplName.trim()) {
      setErrorMsg("El nombre no puede quedar vacío.");
      return;
    }
    setBusyId(tplId);
    setErrorMsg(null);
    try {
      const res = await updateMobileFixedTemplate(tplId, {
        name: edTplName.trim(),
        subcategory_id: edTplSubId,
        amount: parseAmount(edTplAmt),
        charge_day: edTplDay,
        clear_charge_day: edTplDay === null,
        propagate_to_current_cycle: edTplPropagate,
      });
      if (res.ok) {
        setEditingTplId(null);
        await loadAll();
        onDataChanged("Partida fija actualizada.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo actualizar la partida fija.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleTogglePause = async (tpl: FixedCommitmentTemplateItem) => {
    setBusyId(tpl.id);
    setErrorMsg(null);
    try {
      const res = await updateMobileFixedTemplate(tpl.id, {
        is_active: !tpl.is_active,
        propagate_to_current_cycle: true,
      });
      if (res.ok) {
        await loadAll();
        onDataChanged(tpl.is_active ? "Partida pausada." : "Partida reactivada.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo cambiar el estado.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteTemplate = async (tplId: number) => {
    setBusyId(tplId);
    setErrorMsg(null);
    try {
      const res = await deleteMobileFixedTemplate(tplId, true);
      if (res.ok) {
        setConfirmDeleteTplId(null);
        await loadAll();
        onDataChanged("Partida fija eliminada.");
      } else {
        setErrorMsg(res.errorMessage || "No se pudo eliminar la partida fija.");
      }
    } finally {
      setBusyId(null);
    }
  };

  const renderSubcategoryOptions = () => (
    <>
      {BLOCK_KEYS.map((bk) =>
        groupedSubs[bk].length > 0 ? (
          <optgroup key={bk} label={BLOCK_META[bk].label}>
            {groupedSubs[bk].map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </optgroup>
        ) : null
      )}
    </>
  );

  return (
    <div className="fixed inset-0 z-40 bg-[#070B12] flex flex-col text-slate-100">
      {/* Cabecera */}
      <header className="pt-[max(env(safe-area-inset-top,0px),12px)] pb-2.5 px-3 border-b border-white/[0.08] bg-[#0F172A]/95 backdrop-blur-md flex items-center justify-between gap-2 max-w-sm mx-auto w-full shrink-0">
        <button
          type="button"
          onClick={onClose}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-800/80 border border-white/[0.08] text-xs font-bold text-slate-200 active:scale-95 shrink-0"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Volver</span>
        </button>

        <div className="flex items-center gap-1.5 min-w-0">
          <Briefcase className="w-4 h-4 text-emerald-400 shrink-0" />
          <span className="text-xs font-black text-slate-100 truncate">Nómina y Fijos</span>
        </div>

        <button
          type="button"
          onClick={onOpenWizard}
          disabled={!isServerOnline}
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-[10.5px] font-extrabold text-emerald-300 active:scale-95 disabled:opacity-40 shrink-0"
          title="Abrir Asistente de Configuración Inicial"
        >
          <Compass className="w-3.5 h-3.5" />
          <span>Asistente</span>
        </button>
      </header>

      {/* Selector Este Ciclo | Plantilla Mensual */}
      <div className="px-3 pt-2.5 pb-1.5 max-w-sm mx-auto w-full shrink-0">
        <div className="grid grid-cols-2 gap-1 p-1 rounded-2xl bg-[#0F172A] border border-white/[0.08]">
          <button
            type="button"
            onClick={() => setTab("cycle")}
            className={`py-2 px-2 rounded-xl text-[11px] font-bold transition-all ${
              tab === "cycle"
                ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                : "text-slate-400 border border-transparent"
            }`}
          >
            📌 {displayMonthLabel}
          </button>
          <button
            type="button"
            onClick={() => setTab("templates")}
            className={`py-2 px-2 rounded-xl text-[11px] font-bold transition-all ${
              tab === "templates"
                ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                : "text-slate-400 border border-transparent"
            }`}
          >
            🔁 Plantilla Mensual
          </button>
        </div>
      </div>

      {/* Cuerpo scrollable */}
      <div className="flex-1 overflow-y-auto px-3 py-2 max-w-sm mx-auto w-full flex flex-col gap-2.5 pb-[max(env(safe-area-inset-bottom,0px),16px)]">
        {!isServerOnline && (
          <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/25 text-amber-200 text-[11px] flex items-center gap-2">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            <span>Modo Offline: solo lectura. Conéctate al PC para editar fijos.</span>
          </div>
        )}

        {errorMsg && (
          <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-200 text-[11px] flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {loading && (
          <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-400">
            <RefreshCw className="w-4 h-4 animate-spin text-emerald-400" />
            <span>Cargando partidas fijas...</span>
          </div>
        )}

        {/* TAB 1: FIJOS DEL CICLO */}
        {!loading && tab === "cycle" && (
          <>
            <div className="grid grid-cols-3 gap-1.5">
              <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                <span className="text-[9px] font-bold uppercase text-slate-400">Ingresos</span>
                <div className="text-xs font-black font-mono text-sky-400 mt-0.5">
                  {formatEuro(cycleTotals.income)}
                </div>
              </div>
              <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                <span className="text-[9px] font-bold uppercase text-slate-400">Fijos</span>
                <div className="text-xs font-black font-mono text-rose-400 mt-0.5">
                  {formatEuro(cycleTotals.expenses)}
                </div>
              </div>
              <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                <span className="text-[9px] font-bold uppercase text-slate-400">Libre</span>
                <div
                  className={`text-xs font-black font-mono mt-0.5 ${
                    cycleTotals.free >= 0 ? "text-emerald-400" : "text-amber-400"
                  }`}
                >
                  {formatEuro(cycleTotals.free)}
                </div>
              </div>
            </div>

            <p className="text-[10.5px] text-slate-400 px-1 leading-snug">
              Toca ✏️ para ajustar el importe de un recibo solo en {displayMonthLabel}. Para gastos o ingresos puntuales de un solo día usa <strong className="text-slate-200">Captura</strong>.
            </p>

            {isFutureUninitialized ? (
              <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-xs text-slate-400 text-center">
                {displayMonthLabel} es un ciclo futuro: tus partidas activas se materializarán solas al llegar su Día 1.
              </div>
            ) : monthlyItems.length === 0 ? (
              <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-xs text-slate-400 text-center flex flex-col gap-2">
                <span>No hay compromisos fijos en {displayMonthLabel}.</span>
                {isServerOnline && (
                  <button
                    type="button"
                    onClick={onOpenWizard}
                    className="mx-auto px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-bold"
                  >
                    🧭 Configurar con Asistente
                  </button>
                )}
              </div>
            ) : (
              BLOCK_KEYS.map((bk) => {
                const bItems = monthlyItems.filter((i) => i.block === bk);
                if (bItems.length === 0) return null;
                const meta = BLOCK_META[bk];
                return (
                  <div key={bk} className="flex flex-col gap-1.5">
                    <div className={`text-[10.5px] font-black uppercase tracking-wider px-1 pt-1 ${meta.colorClass}`}>
                      {meta.label}
                    </div>
                    {bItems.map((it) => {
                      const isEditing = editingMonthlyId === it.id;
                      return (
                        <div
                          key={it.id}
                          className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col gap-2"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <div className="text-xs font-bold text-slate-100 flex items-center gap-1.5 flex-wrap">
                                <span className="truncate">{it.name}</span>
                                {it.is_modified_from_template && (
                                  <span className="text-[9px] px-1.5 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/30 text-sky-300 font-bold">
                                    Ajustado
                                  </span>
                                )}
                              </div>
                              <div className="text-[10px] text-slate-400 truncate mt-0.5">
                                {it.subcategory_name}
                                {it.due_date ? ` · 📅 ${formatDateDisplay(it.due_date)}` : ""}
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5 shrink-0">
                              <span className="font-mono font-black text-xs text-slate-100">
                                {formatEuro(it.amount)}
                              </span>
                              {isServerOnline && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      if (isEditing) {
                                        setEditingMonthlyId(null);
                                      } else {
                                        setEditingMonthlyId(it.id);
                                        setEditingMonthlyAmt(String(it.amount));
                                      }
                                    }}
                                    className="p-1.5 rounded-xl bg-slate-800 border border-white/[0.08] text-slate-300 active:scale-95"
                                    aria-label="Editar importe del ciclo"
                                  >
                                    <Pencil className="w-3.5 h-3.5" />
                                  </button>
                                  {it.is_modified_from_template && it.template_id && (
                                    <button
                                      type="button"
                                      disabled={busyId === it.id}
                                      onClick={() => handleResetMonthly(it.id)}
                                      className="p-1.5 rounded-xl bg-sky-500/10 border border-sky-500/25 text-sky-300 active:scale-95 disabled:opacity-50"
                                      title="Restablecer al valor de plantilla"
                                    >
                                      <RotateCcw className="w-3.5 h-3.5" />
                                    </button>
                                  )}
                                </>
                              )}
                            </div>
                          </div>

                          {isEditing && (
                            <div className="pt-2 border-t border-white/[0.06] flex items-center gap-2">
                              <input
                                type="number"
                                inputMode="decimal"
                                min="0"
                                step="0.01"
                                value={editingMonthlyAmt}
                                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                                  setEditingMonthlyAmt(e.target.value)
                                }
                                className="flex-1 bg-[#070B12] border border-emerald-500/40 rounded-xl px-2.5 py-1.5 text-xs font-mono font-bold text-slate-100"
                              />
                              <button
                                type="button"
                                disabled={busyId === it.id}
                                onClick={() => handleSaveMonthlyAmt(it.id)}
                                className="px-3 py-1.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black flex items-center gap-1 active:scale-95 disabled:opacity-50"
                              >
                                <Check className="w-3.5 h-3.5" />
                                <span>Guardar</span>
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })
            )}
          </>
        )}

        {/* TAB 2: PLANTILLA MENSUAL */}
        {!loading && tab === "templates" && (
          <>
            {!isServerOnline ? (
              <div className="p-4 rounded-2xl bg-[#0F172A] border border-white/[0.08] text-xs text-slate-400 text-center">
                Conéctate a tu servidor PC para añadir, editar o pausar partidas de tu Plantilla Mensual.
              </div>
            ) : (
              <>
                {templatesResp && (
                  <div className="grid grid-cols-3 gap-1.5">
                    <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                      <span className="text-[9px] font-bold uppercase text-slate-400">Ingresos</span>
                      <div className="text-xs font-black font-mono text-sky-400 mt-0.5">
                        {formatEuro(templatesResp.total_income)}
                      </div>
                    </div>
                    <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                      <span className="text-[9px] font-bold uppercase text-slate-400">Fijos Act.</span>
                      <div className="text-xs font-black font-mono text-rose-400 mt-0.5">
                        {formatEuro(
                          templatesResp.total_needs +
                            templatesResp.total_wants +
                            templatesResp.total_savings
                        )}
                      </div>
                    </div>
                    <div className="bg-[#0F172A] border border-white/[0.08] rounded-xl p-2.5">
                      <span className="text-[9px] font-bold uppercase text-slate-400">Libre</span>
                      <div
                        className={`text-xs font-black font-mono mt-0.5 ${
                          templatesResp.free_variable_margin >= 0 ? "text-emerald-400" : "text-amber-400"
                        }`}
                      >
                        {formatEuro(templatesResp.free_variable_margin)}
                      </div>
                    </div>
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => setShowAddForm((v) => !v)}
                  className="w-full py-2.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-extrabold flex items-center justify-center gap-1.5 active:scale-95"
                >
                  <Plus className="w-4 h-4" />
                  <span>{showAddForm ? "Cancelar nueva partida" : "Añadir Partida Fija Mensual"}</span>
                </button>

                {showAddForm && (
                  <div className="bg-[#0F172A] border border-emerald-500/30 rounded-2xl p-3 flex flex-col gap-2">
                    <input
                      type="text"
                      value={newName}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => setNewName(e.target.value)}
                      placeholder="Nombre (ej: Alquiler, Luz, Netflix...)"
                      className="w-full bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-bold text-slate-100"
                    />
                    <select
                      value={newSubId}
                      onChange={(e: ChangeEvent<HTMLSelectElement>) => setNewSubId(Number(e.target.value))}
                      className="w-full bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-[11px] text-slate-200"
                    >
                      {renderSubcategoryOptions()}
                    </select>
                    <div className="grid grid-cols-3 gap-1.5">
                      <input
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="0.01"
                        value={newAmt}
                        onChange={(e: ChangeEvent<HTMLInputElement>) => setNewAmt(e.target.value)}
                        placeholder="Importe €/mes"
                        className="col-span-2 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-mono font-bold text-slate-100"
                      />
                      <select
                        value={newDay ?? ""}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                          setNewDay(e.target.value ? Number(e.target.value) : null)
                        }
                        className="bg-[#070B12] border border-white/[0.1] rounded-xl px-2 py-2 text-[11px] text-slate-300"
                      >
                        <option value="">Sin día</option>
                        {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => (
                          <option key={d} value={d}>
                            Día {d}
                          </option>
                        ))}
                      </select>
                    </div>
                    <label className="flex items-center gap-2 text-[11px] text-slate-300">
                      <input
                        type="checkbox"
                        checked={newPropagate}
                        onChange={(e: ChangeEvent<HTMLInputElement>) => setNewPropagate(e.target.checked)}
                      />
                      <span>Aplicar también al ciclo actual ({formatMonthLabelEs(templatesResp?.current_month_key || monthStr)})</span>
                    </label>
                    <button
                      type="button"
                      disabled={busyId === -1}
                      onClick={handleCreateTemplate}
                      className="w-full py-2 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95 disabled:opacity-50"
                    >
                      💾 Guardar Partida Fija
                    </button>
                  </div>
                )}

                {BLOCK_KEYS.map((bk) => {
                  const list = (templatesResp?.items || []).filter((t) => t.block === bk);
                  if (list.length === 0) return null;
                  const meta = BLOCK_META[bk];
                  return (
                    <div key={bk} className="flex flex-col gap-1.5">
                      <div className={`text-[10.5px] font-black uppercase tracking-wider px-1 pt-1 ${meta.colorClass}`}>
                        {meta.label}
                      </div>
                      {list.map((tpl) => {
                        const isEd = editingTplId === tpl.id;
                        const isDel = confirmDeleteTplId === tpl.id;
                        return (
                          <div
                            key={tpl.id}
                            className={`bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col gap-2 ${
                              tpl.is_active ? "" : "opacity-65"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div className="min-w-0">
                                <div className="text-xs font-bold text-slate-100 flex items-center gap-1.5 flex-wrap">
                                  <span className="truncate">{tpl.name}</span>
                                  {!tpl.is_active && (
                                    <span className="text-[9px] px-1.5 py-0.5 rounded-md bg-amber-500/15 border border-amber-500/30 text-amber-300 font-bold">
                                      Pausada
                                    </span>
                                  )}
                                </div>
                                <div className="text-[10px] text-slate-400 truncate mt-0.5">
                                  {tpl.subcategory_name}
                                  {tpl.charge_day ? ` · 📅 Día ${tpl.charge_day}` : ""}
                                </div>
                              </div>

                              <div className="flex items-center gap-1 shrink-0">
                                <span className="font-mono font-black text-xs text-slate-100 mr-1">
                                  {formatEuro(tpl.amount)}
                                </span>
                                <button
                                  type="button"
                                  onClick={() => (isEd ? setEditingTplId(null) : startEditTemplate(tpl))}
                                  className="p-1.5 rounded-xl bg-slate-800 border border-white/[0.08] text-slate-300 active:scale-95"
                                  aria-label="Editar plantilla"
                                >
                                  <Pencil className="w-3.5 h-3.5" />
                                </button>
                                <button
                                  type="button"
                                  disabled={busyId === tpl.id}
                                  onClick={() => handleTogglePause(tpl)}
                                  className="p-1.5 rounded-xl bg-slate-800 border border-white/[0.08] text-amber-300 active:scale-95 disabled:opacity-50"
                                  aria-label={tpl.is_active ? "Pausar partida" : "Reactivar partida"}
                                >
                                  {tpl.is_active ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setConfirmDeleteTplId(isDel ? null : tpl.id);
                                    setEditingTplId(null);
                                  }}
                                  className="p-1.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 active:scale-95"
                                  aria-label="Eliminar plantilla"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>

                            {isEd && (
                              <div className="pt-2 border-t border-white/[0.06] flex flex-col gap-2">
                                <input
                                  type="text"
                                  value={edTplName}
                                  onChange={(e: ChangeEvent<HTMLInputElement>) => setEdTplName(e.target.value)}
                                  className="w-full bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-xs font-bold text-slate-100"
                                />
                                <select
                                  value={edTplSubId}
                                  onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                                    setEdTplSubId(Number(e.target.value))
                                  }
                                  className="w-full bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[11px] text-slate-200"
                                >
                                  {renderSubcategoryOptions()}
                                </select>
                                <div className="grid grid-cols-3 gap-1.5">
                                  <input
                                    type="number"
                                    inputMode="decimal"
                                    min="0"
                                    step="0.01"
                                    value={edTplAmt}
                                    onChange={(e: ChangeEvent<HTMLInputElement>) => setEdTplAmt(e.target.value)}
                                    className="col-span-2 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-xs font-mono font-bold text-slate-100"
                                  />
                                  <select
                                    value={edTplDay ?? ""}
                                    onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                                      setEdTplDay(e.target.value ? Number(e.target.value) : null)
                                    }
                                    className="bg-[#070B12] border border-white/[0.1] rounded-xl px-2 py-1.5 text-[11px] text-slate-300"
                                  >
                                    <option value="">Sin día</option>
                                    {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => (
                                      <option key={d} value={d}>
                                        Día {d}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                                <label className="flex items-center gap-2 text-[10.5px] text-slate-300">
                                  <input
                                    type="checkbox"
                                    checked={edTplPropagate}
                                    onChange={(e: ChangeEvent<HTMLInputElement>) =>
                                      setEdTplPropagate(e.target.checked)
                                    }
                                  />
                                  <span>Aplicar también al ciclo actual</span>
                                </label>
                                <button
                                  type="button"
                                  disabled={busyId === tpl.id}
                                  onClick={() => handleSaveTemplate(tpl.id)}
                                  className="w-full py-2 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95 disabled:opacity-50"
                                >
                                  Guardar cambios
                                </button>
                              </div>
                            )}

                            {isDel && (
                              <div className="pt-2 border-t border-rose-500/20 flex items-center justify-between gap-2 text-[11px]">
                                <span className="text-rose-200">¿Eliminar? (Pasado intacto)</span>
                                <button
                                  type="button"
                                  disabled={busyId === tpl.id}
                                  onClick={() => handleDeleteTemplate(tpl.id)}
                                  className="px-3 py-1 rounded-xl bg-rose-500 text-white font-black active:scale-95 disabled:opacity-50"
                                >
                                  Confirmar
                                </button>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
};
