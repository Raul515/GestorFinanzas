import { Delete } from "lucide-react";
import {
  divideExpressionByTwo,
  evaluateExpression,
  formatCalculatedAmount,
  formatExpressionDisplay,
  hasArithmeticOperator,
} from "../utils/calculator";

interface NumericKeypadProps {
  amountString: string;
  onChangeAmount: (newAmountString: string) => void;
  onExpressionResolved?: (previewExpr: string) => void;
}

const OPERATORS = new Set(["+", "-", "÷", "×", "/", "*"]);

const getLastOperand = (expr: string): string => {
  const parts = expr.split(/[+\-÷×/*]/);
  return parts[parts.length - 1] ?? "";
};

export const NumericKeypad = ({
  amountString,
  onChangeAmount,
  onExpressionResolved,
}: NumericKeypadProps) => {
  const triggerHaptic = (ms: number = 10) => {
    if (typeof navigator !== "undefined" && navigator.vibrate) {
      navigator.vibrate(ms);
    }
  };

  const handleKeyPress = (key: string) => {
    triggerHaptic();
    const lastChar = amountString.slice(-1);
    const endsWithOperator = OPERATORS.has(lastChar);
    const currentOperand = getLastOperand(amountString);

    if (key === ",") {
      if (currentOperand.includes(",")) return;
      if (!amountString || amountString === "0") {
        onExpressionResolved?.("");
        onChangeAmount("0,");
        return;
      }
      if (endsWithOperator) {
        onChangeAmount(`${amountString}0,`);
        return;
      }
      onChangeAmount(`${amountString},`);
      return;
    }

    if (key === "backspace") {
      onExpressionResolved?.("");
      if (amountString.length <= 1) {
        onChangeAmount("0");
      } else {
        onChangeAmount(amountString.slice(0, -1));
      }
      return;
    }

    // Si actualmente es "0", reemplazar por la cifra tecleada
    if (amountString === "0") {
      onExpressionResolved?.("");
      onChangeAmount(key);
      return;
    }

    // Si el operando actual tras un operador es "0", reemplazar ese "0" inicial
    if (currentOperand === "0" && !endsWithOperator) {
      onChangeAmount(`${amountString.slice(0, -1)}${key}`);
      return;
    }

    // Máximo 2 decimales en el operando activo
    if (currentOperand.includes(",")) {
      const decParts = currentOperand.split(",");
      if (decParts[1] && decParts[1].length >= 2) {
        return;
      }
    }

    // Limitar longitud: 8 caracteres por operando y 20 en expresión compuesta
    if (currentOperand.length >= 8 || amountString.length >= 20) return;

    if (!hasArithmeticOperator(amountString)) {
      onExpressionResolved?.("");
    }
    onChangeAmount(`${amountString}${key}`);
  };

  const handleOperatorPress = (op: "+" | "-" | "÷") => {
    triggerHaptic(12);
    if (!amountString || amountString === "0" || amountString === "0,") {
      return;
    }
    onExpressionResolved?.("");
    let base = amountString;
    if (base.endsWith(",")) {
      base = base.slice(0, -1);
    }
    const lastChar = base.slice(-1);
    if (OPERATORS.has(lastChar)) {
      onChangeAmount(`${base.slice(0, -1)}${op}`);
      return;
    }
    if (base.length >= 19) return;
    onChangeAmount(`${base}${op}`);
  };

  const handleDivideByTwo = () => {
    triggerHaptic(18);
    const { resultStr, previewExpr } = divideExpressionByTwo(amountString);
    onExpressionResolved?.(previewExpr);
    onChangeAmount(resultStr);
  };

  const handleEquals = () => {
    triggerHaptic(18);
    if (!hasArithmeticOperator(amountString)) {
      return;
    }
    const cleanedExpr = amountString.replace(/[+\-÷×/*,]+$/, "");
    const preview = hasArithmeticOperator(cleanedExpr)
      ? `${formatExpressionDisplay(cleanedExpr)} =`
      : "";
    const result = evaluateExpression(amountString);
    onExpressionResolved?.(preview);
    onChangeAmount(formatCalculatedAmount(result));
  };

  const handleQuickAdd = (euros: number) => {
    triggerHaptic(15);
    const current = evaluateExpression(amountString);
    onExpressionResolved?.("");
    onChangeAmount(formatCalculatedAmount(current + euros));
  };

  const keys = [
    ["1", "2", "3"],
    ["4", "5", "6"],
    ["7", "8", "9"],
    [",", "0", "backspace"],
  ];

  return (
    <div className="flex flex-col gap-1.5 w-full max-w-sm mx-auto">
      {/* Botones rápidos de incremento */}
      <div className="grid grid-cols-5 gap-1.5 px-0.5">
        {[1, 2, 5, 10, 20].map((val) => (
          <button
            key={val}
            type="button"
            onClick={() => handleQuickAdd(val)}
            className="py-1 rounded-xl bg-[#0F172A] border border-white/[0.08] text-[11px] font-bold text-emerald-400 hover:text-emerald-300 active:scale-95 active:bg-emerald-950/60 active:border-emerald-500/40 transition-all shadow-sm"
          >
            +{val}€
          </button>
        ))}
      </div>

      {/* Micro-barra de Calculadora Integrada (+, -, ÷, ÷2, =) — Spec 020 RF-2 */}
      <div className="grid grid-cols-5 gap-1.5 px-0.5">
        {(["+", "-", "÷"] as const).map((op) => (
          <button
            key={op}
            type="button"
            onClick={() => handleOperatorPress(op)}
            aria-label={`Operador ${op}`}
            className="py-1 rounded-xl bg-[#131D31] border border-sky-500/20 text-xs font-black text-sky-300 hover:text-sky-200 active:scale-95 active:bg-sky-950/60 active:border-sky-400/50 transition-all shadow-sm"
          >
            {op}
          </button>
        ))}
        <button
          type="button"
          onClick={handleDivideByTwo}
          aria-label="Dividir entre 2"
          title="Dividir importe actual a medias (÷2)"
          className="py-1 rounded-xl bg-[#131D31] border border-amber-500/25 text-[11px] font-black text-amber-300 hover:text-amber-200 active:scale-95 active:bg-amber-950/50 active:border-amber-400/50 transition-all shadow-sm"
        >
          ÷2
        </button>
        <button
          type="button"
          onClick={handleEquals}
          aria-label="Calcular resultado"
          className={`py-1 rounded-xl border text-xs font-black transition-all shadow-sm active:scale-95 ${
            hasArithmeticOperator(amountString)
              ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-300 shadow-[0_0_8px_rgba(16,185,129,0.2)]"
              : "bg-[#131D31] border-white/[0.08] text-slate-400"
          }`}
        >
          =
        </button>
      </div>

      {/* Cuadrícula numérica 3x4 con elevación táctil */}
      <div className="grid grid-cols-3 gap-1.5 p-0.5">
        {keys.flat().map((k, idx) => {
          const isBackspace = k === "backspace";
          const isComma = k === ",";
          return (
            <button
              key={idx}
              type="button"
              onClick={() => handleKeyPress(k)}
              className={`h-11 sm:h-13 rounded-2xl flex items-center justify-center font-bold transition-all select-none shadow-[0_2px_6px_rgba(0,0,0,0.35)] ${
                isBackspace
                  ? "bg-[#141E30] text-rose-400 border border-rose-500/20 active:bg-rose-950/40 active:scale-95 text-xl"
                  : isComma
                  ? "bg-[#10192A] text-slate-300 border border-white/[0.07] active:bg-[#1A263D] active:scale-95 text-3xl pb-1"
                  : "bg-[#10192A] text-slate-100 border border-white/[0.07] active:bg-[#1A263D] active:border-emerald-500/30 active:scale-95 text-2xl"
              }`}
            >
              {isBackspace ? <Delete className="w-5 h-5" /> : k}
            </button>
          );
        })}
      </div>
    </div>
  );
};
