import { ChangeEvent, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Compass,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import {
  MobileCyclePreviewResponse,
  OnboardingCommitmentInput,
  OnboardingStatusResponse,
  SubcategoryItem,
} from "../types";
import {
  applyMobileOnboarding,
  fetchMobileCyclePreview,
  fetchMobileOnboardingStatus,
} from "../services/api";
import { classifyBudgetBlock } from "../utils/categories";
import { formatDateDisplay, formatEuro } from "../utils/formatters";
import { usePrivacyMode } from "../context/PrivacyContext";

interface OnboardingWizardModalProps {
  isOpen: boolean;
  isServerOnline: boolean;
  subcategories: SubcategoryItem[];
  onClose: (dismissed: boolean) => void;
  onCompleted: (message: string) => void;
}

interface DraftRow {
  uid: number;
  id?: number | null;
  name: string;
  subcategory_id: number;
  amountText: string;
  charge_day: number | null;
  is_active: boolean;
}

const QUICK_SUGGESTIONS: Array<{ label: string; name: string; keywords: string[] }> = [
  { label: "🏠 Alquiler", name: "Alquiler / Hipoteca", keywords: ["vivienda", "alquiler", "hipoteca"] },
  { label: "💡 Luz / Gas", name: "Luz y Gas", keywords: ["suministros", "luz", "agua", "gas"] },
  { label: "📶 Fibra / Móvil", name: "Internet y Móvil", keywords: ["suministros", "internet", "telefon"] },
  { label: "🏋️ Gimnasio", name: "Gimnasio", keywords: ["gimnasio", "deporte", "salud", "caprichos", "ocio"] },
  { label: "🎬 Suscripciones", name: "Suscripciones", keywords: ["suscrip", "entretenimiento", "ocio"] },
  { label: "🏦 Ahorro Hucha", name: "Ahorro Fijo Mensual", keywords: ["fondo de emergencia", "amortizacion", "ahorro"] },
];

const normalizeStr = (text: string): string =>
  (text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();

const parseAmountInput = (raw: string): number => {
  const cleaned = (raw || "").replace(",", ".").trim();
  const num = Number(cleaned);
  return Number.isFinite(num) && num >= 0 ? Math.round(num * 100) / 100 : 0;
};

const isIncomeSub = (sub: SubcategoryItem): boolean =>
  sub.category_type === "income" || normalizeStr(sub.category_name).includes("ingreso");

const findBestSubId = (subs: SubcategoryItem[], keywords: string[]): number => {
  if (subs.length === 0) return 0;
  for (const kw of keywords) {
    const nKw = normalizeStr(kw);
    const hit = subs.find((s) => normalizeStr(s.name).includes(nKw));
    if (hit) return hit.id;
  }
  return subs[0].id;
};

export const OnboardingWizardModal = ({
  isOpen,
  isServerOnline,
  subcategories,
  onClose,
  onCompleted,
}: OnboardingWizardModalProps) => {
  usePrivacyMode();

  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusData, setStatusData] = useState<OnboardingStatusResponse | null>(null);

  const [cycleStartDay, setCycleStartDay] = useState(1);
  const [cyclePreview, setCyclePreview] = useState<MobileCyclePreviewResponse | null>(null);
  const [incomeRows, setIncomeRows] = useState<DraftRow[]>([]);
  const [expenseRows, setExpenseRows] = useState<DraftRow[]>([]);
  const [nextUid, setNextUid] = useState(1);
  const [efBalanceText, setEfBalanceText] = useState("0");
  const [efTargetMonths, setEfTargetMonths] = useState(3);
  const [applyToCurrentCycle, setApplyToCurrentCycle] = useState(true);

  const incomeSubs = useMemo(() => subcategories.filter(isIncomeSub), [subcategories]);
  const expenseSubs = useMemo(() => subcategories.filter((s) => !isIncomeSub(s)), [subcategories]);
  const groupedExpenseSubs = useMemo(() => {
    const groups: Record<"NEEDS" | "WANTS" | "SAVINGS", SubcategoryItem[]> = {
      NEEDS: [],
      WANTS: [],
      SAVINGS: [],
    };
    expenseSubs.forEach((s) => {
      const b = classifyBudgetBlock(s);
      if (b !== "INCOME") {
        groups[b].push(s);
      }
    });
    return groups;
  }, [expenseSubs]);

  const subById = useMemo(() => {
    const m = new Map<number, SubcategoryItem>();
    subcategories.forEach((s) => m.set(s.id, s));
    return m;
  }, [subcategories]);

  useEffect(() => {
    if (!isOpen) return;
    setStep(1);
    setErrorMsg(null);
    setCyclePreview(null);
    if (!isServerOnline) return;

    let cancelled = false;
    setLoading(true);
    fetchMobileOnboardingStatus()
      .then((res) => {
        if (cancelled || !res) return;
        setStatusData(res);
        setCycleStartDay(res.cycle_start_day || 1);
        setEfBalanceText(String(res.emergency_fund_balance ?? 0));
        setEfTargetMonths(Math.max(3, res.emergency_fund_target_months || 3));
        setApplyToCurrentCycle(true);

        let uid = 1;
        const inc: DraftRow[] = [];
        const exp: DraftRow[] = [];
        (res.templates || []).forEach((tpl) => {
          const row: DraftRow = {
            uid: uid++,
            id: tpl.id,
            name: tpl.name,
            subcategory_id: tpl.subcategory_id,
            amountText: String(tpl.amount ?? 0),
            charge_day: tpl.charge_day ?? null,
            is_active: tpl.is_active,
          };
          if (tpl.block === "INCOME") inc.push(row);
          else exp.push(row);
        });

        if (inc.length === 0 && incomeSubs.length > 0) {
          inc.push({
            uid: uid++,
            id: null,
            name: "Nómina",
            subcategory_id: findBestSubId(incomeSubs, ["nomina", "salario", "sueldo"]),
            amountText: "",
            charge_day: null,
            is_active: true,
          });
        }
        setIncomeRows(inc);
        setExpenseRows(exp);
        setNextUid(uid);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, isServerOnline, incomeSubs]);

  useEffect(() => {
    if (!isOpen || !isServerOnline || !statusData) return;
    let cancelled = false;
    fetchMobileCyclePreview(cycleStartDay).then((prev) => {
      if (!cancelled) setCyclePreview(prev);
    });
    return () => {
      cancelled = true;
    };
  }, [isOpen, isServerOnline, statusData, cycleStartDay]);

  if (!isOpen) return null;

  const totalIncome = Math.round(
    incomeRows.reduce((acc, r) => acc + parseAmountInput(r.amountText), 0) * 100
  ) / 100;
  const totalFixedExpenses = Math.round(
    expenseRows
      .filter((r) => r.is_active)
      .reduce((acc, r) => acc + parseAmountInput(r.amountText), 0) * 100
  ) / 100;
  const totalFixedNeeds = Math.round(
    expenseRows
      .filter((r) => {
        if (!r.is_active) return false;
        const sub = subById.get(r.subcategory_id);
        return sub ? classifyBudgetBlock(sub) === "NEEDS" : false;
      })
      .reduce((acc, r) => acc + parseAmountInput(r.amountText), 0) * 100
  ) / 100;
  const freeMargin = Math.round((totalIncome - totalFixedExpenses) * 100) / 100;
  const efBalanceNum = parseAmountInput(efBalanceText);
  const efTargetAmount = Math.round(totalFixedNeeds * efTargetMonths * 100) / 100;

  const addIncomeRow = () => {
    const subId = findBestSubId(incomeSubs, ["otros ingresos", "nomina"]);
    setIncomeRows((prev) => [
      ...prev,
      {
        uid: nextUid,
        id: null,
        name: "",
        subcategory_id: subId,
        amountText: "",
        charge_day: null,
        is_active: true,
      },
    ]);
    setNextUid((n) => n + 1);
  };

  const addExpenseRow = (defaultName = "", keywords: string[] = []) => {
    const subId = keywords.length > 0 ? findBestSubId(expenseSubs, keywords) : expenseSubs[0]?.id || 0;
    setExpenseRows((prev) => [
      ...prev,
      {
        uid: nextUid,
        id: null,
        name: defaultName,
        subcategory_id: subId,
        amountText: "",
        charge_day: null,
        is_active: true,
      },
    ]);
    setNextUid((n) => n + 1);
  };

  const updateRow = (
    setter: (fn: (prev: DraftRow[]) => DraftRow[]) => void,
    uid: number,
    patch: Partial<DraftRow>
  ) => {
    setter((prev) => prev.map((r) => (r.uid === uid ? { ...r, ...patch } : r)));
  };

  const removeRow = (setter: (fn: (prev: DraftRow[]) => DraftRow[]) => void, uid: number) => {
    setter((prev) => prev.filter((r) => r.uid !== uid));
  };

  const handleSaveAll = async () => {
    setErrorMsg(null);
    const items: OnboardingCommitmentInput[] = [];
    for (const row of [...incomeRows, ...expenseRows]) {
      const cleanName = row.name.trim();
      const amt = parseAmountInput(row.amountText);
      if (!cleanName && amt <= 0) continue;
      const fallbackName = subById.get(row.subcategory_id)?.name || "Partida fija";
      items.push({
        id: row.id ?? null,
        name: cleanName || fallbackName,
        subcategory_id: row.subcategory_id,
        amount: amt,
        charge_day: row.charge_day,
        is_active: row.is_active,
      });
    }

    setSaving(true);
    try {
      const res = await applyMobileOnboarding({
        cycle_start_day: cycleStartDay,
        items,
        emergency_fund_balance: efBalanceNum,
        emergency_fund_target_months: Math.max(3, efTargetMonths),
        apply_to_current_cycle: applyToCurrentCycle,
      });
      if (res.ok) {
        const extra = res.data?.cycle_message ? ` ${res.data.cycle_message}` : "";
        onCompleted(`${res.data?.message || "Configuración guardada."}${extra}`);
      } else {
        setErrorMsg(res.errorMessage || "No se pudo guardar la configuración.");
      }
    } finally {
      setSaving(false);
    }
  };

  const stepLabels = [
    "Ciclo de Nómina",
    "Ingresos Fijos",
    "Gastos y Ahorro Fijo",
    "Fondo de Emergencia",
  ];

  return (
    <div className="fixed inset-0 z-50 bg-[#070B12] flex flex-col text-slate-100">
      {/* Cabecera */}
      <header className="pt-[max(env(safe-area-inset-top,0px),12px)] pb-2.5 px-3 border-b border-white/[0.08] bg-[#0F172A]/95 backdrop-blur-md flex items-center justify-between gap-2 max-w-sm mx-auto w-full shrink-0">
        <div className="flex items-center gap-2 min-w-0">
          <div className="p-1.5 rounded-xl bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 shrink-0">
            <Compass className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-xs font-black text-slate-100 truncate">
              Asistente de Configuración
            </h2>
            <p className="text-[10px] text-slate-400 font-medium truncate">
              Paso {step} de 4 · {stepLabels[step - 1]}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => onClose(true)}
          className="p-1.5 rounded-xl bg-slate-800/80 border border-white/[0.08] text-slate-300 active:scale-95"
          aria-label="Cerrar asistente"
        >
          <X className="w-4 h-4" />
        </button>
      </header>

      {/* Barra de progreso */}
      <div className="px-3 pt-2 pb-1 max-w-sm mx-auto w-full shrink-0">
        <div className="grid grid-cols-4 gap-1.5">
          {[1, 2, 3, 4].map((s) => (
            <div
              key={s}
              className={`h-1.5 rounded-full transition-all ${
                s <= step ? "bg-emerald-400" : "bg-slate-800"
              }`}
            />
          ))}
        </div>
      </div>

      {/* Contenido scrollable */}
      <div className="flex-1 overflow-y-auto px-3 py-2.5 max-w-sm mx-auto w-full flex flex-col gap-3">
        {!isServerOnline ? (
          <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/25 text-amber-200 text-xs flex flex-col gap-2">
            <div className="flex items-center gap-2 font-bold">
              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
              <span>Conexión requerida</span>
            </div>
            <p className="text-[11px] text-amber-200/80 leading-relaxed">
              El Asistente de Configuración Inicial guarda tu nómina y gastos fijos directamente en el servidor PC. Conéctate primero para ejecutarlo.
            </p>
          </div>
        ) : loading ? (
          <div className="py-16 flex flex-col items-center justify-center gap-2 text-slate-400 text-xs">
            <RefreshCw className="w-6 h-6 animate-spin text-emerald-400" />
            <span>Cargando tu configuración...</span>
          </div>
        ) : (
          <>
            {statusData?.has_existing_data && (
              <div className="px-3 py-2 rounded-xl bg-sky-500/10 border border-sky-500/25 text-[10.5px] text-sky-200 leading-snug">
                Tus datos actuales están precargados. Al guardar se actualizará tu plantilla sin alterar meses pasados.
              </div>
            )}

            {errorMsg && (
              <div className="p-2.5 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-200 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            {/* PASO 1: DÍA DE NÓMINA */}
            {step === 1 && (
              <div className="flex flex-col gap-3">
                <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-2.5">
                  <h3 className="text-sm font-black text-slate-100">
                    📅 ¿Qué día del mes cobras tu nómina?
                  </h3>
                  <p className="text-[11px] text-slate-400 leading-relaxed">
                    Tus ciclos financieros irán de nómina a nómina (ej. día 25 → del 25 al 24 del mes siguiente). Si prefieres meses naturales, elige el día 1.
                  </p>
                  <select
                    value={cycleStartDay}
                    onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                      setCycleStartDay(Number(e.target.value))
                    }
                    className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2.5 text-sm font-bold text-slate-100 focus:outline-none focus:border-emerald-500/60"
                  >
                    {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => (
                      <option key={d} value={d}>
                        Día {d} de cada mes
                      </option>
                    ))}
                  </select>

                  {cyclePreview && (
                    <div
                      className={`p-2.5 rounded-xl text-[11px] leading-snug border ${
                        cyclePreview.uses_grace_window
                          ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-200"
                          : "bg-slate-800/70 border-white/[0.08] text-slate-300"
                      }`}
                    >
                      {cyclePreview.scenario === "NO_CHANGE" && statusData
                        ? `📅 Ciclo actual (${statusData.current_month_key}): del ${formatDateDisplay(
                            statusData.current_cycle_start
                          )} al ${formatDateDisplay(statusData.current_cycle_end)}.`
                        : cyclePreview.message}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* PASO 2: INGRESOS FIJOS (ENTRADAS ILIMITADAS) */}
            {step === 2 && (
              <div className="flex flex-col gap-2.5">
                <div className="px-1">
                  <h3 className="text-sm font-black text-slate-100">
                    💶 Nómina e Ingresos Fijos Mensuales
                  </h3>
                  <p className="text-[11px] text-slate-400 mt-0.5">
                    Añade todas las entradas de ingresos fijos que necesites. El día habitual es opcional.
                  </p>
                </div>

                {incomeRows.map((row) => (
                  <div
                    key={row.uid}
                    className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col gap-2"
                  >
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={row.name}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          updateRow(setIncomeRows, row.uid, { name: e.target.value })
                        }
                        placeholder="Ej: Nómina Empresa"
                        className="flex-1 min-w-0 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-bold text-slate-100 placeholder:text-slate-500"
                      />
                      <button
                        type="button"
                        onClick={() => removeRow(setIncomeRows, row.uid)}
                        className="p-2 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 active:scale-95 shrink-0"
                        aria-label="Quitar ingreso"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <div className="grid grid-cols-3 gap-1.5">
                      <select
                        value={row.subcategory_id}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                          updateRow(setIncomeRows, row.uid, { subcategory_id: Number(e.target.value) })
                        }
                        className="col-span-3 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[11px] text-slate-200"
                      >
                        {incomeSubs.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </select>
                      <input
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="0.01"
                        value={row.amountText}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          updateRow(setIncomeRows, row.uid, { amountText: e.target.value })
                        }
                        placeholder="Importe €"
                        className="col-span-2 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-mono font-bold text-emerald-300"
                      />
                      <select
                        value={row.charge_day ?? ""}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                          updateRow(setIncomeRows, row.uid, {
                            charge_day: e.target.value ? Number(e.target.value) : null,
                          })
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
                  </div>
                ))}

                <button
                  type="button"
                  onClick={addIncomeRow}
                  className="w-full py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-bold flex items-center justify-center gap-1.5 active:scale-95"
                >
                  <Plus className="w-4 h-4" />
                  <span>Añadir ingreso fijo</span>
                </button>

                <div className="p-3 rounded-2xl bg-[#0F172A] border border-white/[0.08] flex items-center justify-between text-xs">
                  <span className="text-slate-400 font-semibold">Total Ingresos Fijos</span>
                  <span className="font-mono font-black text-emerald-400">
                    {formatEuro(totalIncome)}
                  </span>
                </div>
              </div>
            )}

            {/* PASO 3: GASTOS Y AHORROS FIJOS (ENTRADAS ILIMITADAS) */}
            {step === 3 && (
              <div className="flex flex-col gap-2.5">
                <div className="px-1">
                  <h3 className="text-sm font-black text-slate-100">
                    🧾 Gastos y Ahorros Fijos Mensuales
                  </h3>
                  <p className="text-[10.5px] text-slate-400 mt-0.5 leading-snug">
                    Solo pagos automáticos mensuales (alquiler, recibos, suscripciones, cuota fija a hucha). Los gastos variables diarios van en Captura.
                  </p>
                </div>

                {/* Píldoras de añadido rápido */}
                <div className="grid grid-cols-3 gap-1.5">
                  {QUICK_SUGGESTIONS.map((sug) => (
                    <button
                      key={sug.label}
                      type="button"
                      onClick={() => addExpenseRow(sug.name, sug.keywords)}
                      className="px-2 py-2 rounded-xl bg-[#0F172A] border border-white/[0.1] hover:border-emerald-500/40 text-[10.5px] font-bold text-slate-200 active:scale-95 truncate"
                    >
                      {sug.label}
                    </button>
                  ))}
                </div>

                {expenseRows.map((row) => (
                  <div
                    key={row.uid}
                    className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3 flex flex-col gap-2"
                  >
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        value={row.name}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          updateRow(setExpenseRows, row.uid, { name: e.target.value })
                        }
                        placeholder="Ej: Alquiler, Luz, Netflix..."
                        className="flex-1 min-w-0 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-bold text-slate-100 placeholder:text-slate-500"
                      />
                      <button
                        type="button"
                        onClick={() => removeRow(setExpenseRows, row.uid)}
                        className="p-2 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 active:scale-95 shrink-0"
                        aria-label="Quitar partida"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <select
                      value={row.subcategory_id}
                      onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                        updateRow(setExpenseRows, row.uid, { subcategory_id: Number(e.target.value) })
                      }
                      className="w-full bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-1.5 text-[11px] text-slate-200"
                    >
                      {groupedExpenseSubs.NEEDS.length > 0 && (
                        <optgroup label="Necesidades (50%)">
                          {groupedExpenseSubs.NEEDS.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </optgroup>
                      )}
                      {groupedExpenseSubs.WANTS.length > 0 && (
                        <optgroup label="Deseos (30%)">
                          {groupedExpenseSubs.WANTS.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </optgroup>
                      )}
                      {groupedExpenseSubs.SAVINGS.length > 0 && (
                        <optgroup label="Ahorro e Inversión (20%)">
                          {groupedExpenseSubs.SAVINGS.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </optgroup>
                      )}
                    </select>
                    <div className="grid grid-cols-3 gap-1.5">
                      <input
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="0.01"
                        value={row.amountText}
                        onChange={(e: ChangeEvent<HTMLInputElement>) =>
                          updateRow(setExpenseRows, row.uid, { amountText: e.target.value })
                        }
                        placeholder="€/mes"
                        className="col-span-2 bg-[#070B12] border border-white/[0.1] rounded-xl px-2.5 py-2 text-xs font-mono font-bold text-slate-100"
                      />
                      <select
                        value={row.charge_day ?? ""}
                        onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                          updateRow(setExpenseRows, row.uid, {
                            charge_day: e.target.value ? Number(e.target.value) : null,
                          })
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
                  </div>
                ))}

                <button
                  type="button"
                  onClick={() => addExpenseRow("", [])}
                  className="w-full py-2.5 rounded-xl bg-slate-800/80 border border-white/[0.12] text-slate-200 text-xs font-bold flex items-center justify-center gap-1.5 active:scale-95"
                >
                  <Plus className="w-4 h-4" />
                  <span>Añadir entrada personalizada</span>
                </button>

                {/* Resumen vivo 50/30/20 */}
                <div className="p-3 rounded-2xl bg-[#0F172A] border border-white/[0.08] grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <div className="text-[9.5px] uppercase text-slate-400 font-bold">Compromisos Fijos</div>
                    <div className="font-mono font-black text-rose-400">{formatEuro(totalFixedExpenses)}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-[9.5px] uppercase text-slate-400 font-bold">Margen Libre</div>
                    <div
                      className={`font-mono font-black ${
                        freeMargin >= 0 ? "text-emerald-400" : "text-amber-400"
                      }`}
                    >
                      {formatEuro(freeMargin)}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* PASO 4: FONDO DE EMERGENCIA Y CONFIRMACIÓN */}
            {step === 4 && (
              <div className="flex flex-col gap-3">
                <div className="bg-[#0F172A] border border-white/[0.08] rounded-2xl p-3.5 flex flex-col gap-3">
                  <div className="flex items-center gap-2">
                    <div className="p-1.5 rounded-xl bg-emerald-500/15 text-emerald-400 border border-emerald-500/25">
                      <ShieldCheck className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-sm font-black text-slate-100">Fondo de Emergencia</h3>
                      <p className="text-[10px] text-slate-400">Colchón mínimo de 3 meses (Principio 8)</p>
                    </div>
                  </div>

                  <div className="flex flex-col gap-1">
                    <label className="text-[11px] font-bold text-slate-300">
                      Saldo real que ya tienes apartado hoy (€)
                    </label>
                    <input
                      type="number"
                      inputMode="decimal"
                      min="0"
                      step="10"
                      value={efBalanceText}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => setEfBalanceText(e.target.value)}
                      className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2.5 text-sm font-mono font-bold text-emerald-300"
                    />
                  </div>

                  <div className="flex flex-col gap-1">
                    <label className="text-[11px] font-bold text-slate-300">
                      Meses objetivo de cobertura (mín. 3)
                    </label>
                    <select
                      value={efTargetMonths}
                      onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                        setEfTargetMonths(Math.max(3, Number(e.target.value)))
                      }
                      className="w-full bg-[#070B12] border border-white/[0.12] rounded-xl px-3 py-2.5 text-sm font-bold text-slate-100"
                    >
                      {[3, 4, 5, 6, 9, 12].map((m) => (
                        <option key={m} value={m}>
                          {m} meses de Necesidades
                        </option>
                      ))}
                    </select>
                  </div>

                  {totalFixedNeeds > 0 && (
                    <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-[11px] text-emerald-200 leading-snug">
                      🎯 Meta estimada ({efTargetMonths} meses × {formatEuro(totalFixedNeeds)}):{" "}
                      <span className="font-mono font-black">{formatEuro(efTargetAmount)}</span>
                    </div>
                  )}

                  <label className="flex items-start gap-2.5 pt-1 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={applyToCurrentCycle}
                      onChange={(e: ChangeEvent<HTMLInputElement>) =>
                        setApplyToCurrentCycle(e.target.checked)
                      }
                      className="mt-0.5 rounded border-slate-600 bg-slate-900 text-emerald-500"
                    />
                    <span className="text-[11px] text-slate-300 leading-snug">
                      Aplicar estos fijos también al ciclo actual ({statusData?.current_month_key || "actual"}). Nunca altera meses pasados.
                    </span>
                  </label>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Pie fijo con navegación */}
      <footer className="px-3 pt-2.5 pb-[max(env(safe-area-inset-bottom,0px),12px)] border-t border-white/[0.08] bg-[#0F172A]/95 max-w-sm mx-auto w-full shrink-0 flex items-center gap-2">
        {!isServerOnline ? (
          <button
            type="button"
            onClick={() => onClose(true)}
            className="w-full py-2.5 rounded-xl bg-slate-800 text-slate-200 text-xs font-bold"
          >
            Cerrar
          </button>
        ) : (
          <>
            {step === 1 ? (
              <button
                type="button"
                onClick={() => onClose(true)}
                className="flex-1 py-2.5 rounded-xl bg-slate-800/90 border border-white/[0.08] text-slate-300 text-xs font-bold active:scale-95"
              >
                Más tarde
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setStep((s) => Math.max(1, s - 1))}
                className="flex-1 py-2.5 rounded-xl bg-slate-800/90 border border-white/[0.08] text-slate-200 text-xs font-bold flex items-center justify-center gap-1 active:scale-95"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Anterior</span>
              </button>
            )}

            {step < 4 ? (
              <button
                type="button"
                disabled={loading}
                onClick={() => setStep((s) => Math.min(4, s + 1))}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black active:scale-95 disabled:opacity-50"
              >
                Siguiente →
              </button>
            ) : (
              <button
                type="button"
                disabled={saving}
                onClick={handleSaveAll}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-xs font-black flex items-center justify-center gap-1.5 active:scale-95 disabled:opacity-50"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-4 h-4" />}
                <span>{saving ? "Guardando..." : "Guardar"}</span>
              </button>
            )}
          </>
        )}
      </footer>
    </div>
  );
};
