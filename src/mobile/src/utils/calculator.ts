/**
 * Evaluador aritmético determinista y seguro (sin eval) para el teclado numérico móvil (Spec 020 RF-2).
 * Soporta +, -, ÷ (/), × (*) con separador decimal coma o punto y redondeo a 2 decimales (>= 0).
 */

const OPERATOR_REGEX = /[+\-÷×/*]/;
const TRAILING_OPERATOR_REGEX = /[+\-÷×/*]+$/;

export const hasArithmeticOperator = (expr: string): boolean => {
  if (!expr) return false;
  return OPERATOR_REGEX.test(expr);
};

export const roundCurrency = (val: number): number => {
  if (!Number.isFinite(val) || val <= 0) return 0;
  return Math.max(0, Math.round((val + Number.EPSILON) * 100) / 100);
};

export const formatCalculatedAmount = (val: number): string => {
  const rounded = roundCurrency(val);
  if (rounded === 0) return "0";
  if (Number.isInteger(rounded)) {
    return String(rounded);
  }
  return rounded.toFixed(2).replace(".", ",");
};

export const formatExpressionDisplay = (expr: string): string => {
  if (!expr) return "0";
  return expr
    .replace(/\//g, "÷")
    .replace(/\*/g, "×")
    .replace(/([+\-÷×])/g, " $1 ")
    .replace(/\s+/g, " ")
    .trim();
};

type Token =
  | { type: "num"; value: number }
  | { type: "op"; value: "+" | "-" | "*" | "/" };

const normalizeOp = (ch: string): "+" | "-" | "*" | "/" | null => {
  if (ch === "+") return "+";
  if (ch === "-") return "-";
  if (ch === "×" || ch === "*") return "*";
  if (ch === "÷" || ch === "/") return "/";
  return null;
};

export const evaluateExpression = (rawExpr: string): number => {
  if (!rawExpr) return 0;
  const cleaned = rawExpr
    .trim()
    .replace(/\s+/g, "")
    .replace(/,/g, ".")
    .replace(TRAILING_OPERATOR_REGEX, "");

  if (!cleaned) return 0;

  // Caso rápido sin operadores
  if (!OPERATOR_REGEX.test(cleaned)) {
    const direct = Number.parseFloat(cleaned);
    return roundCurrency(Number.isFinite(direct) ? direct : 0);
  }

  // Tokenización lineal determinista
  const tokens: Token[] = [];
  let numBuffer = "";

  for (let i = 0; i < cleaned.length; i++) {
    const ch = cleaned[i];
    const op = normalizeOp(ch);
    if (op) {
      if (numBuffer !== "") {
        const parsed = Number.parseFloat(numBuffer);
        tokens.push({ type: "num", value: Number.isFinite(parsed) ? parsed : 0 });
        numBuffer = "";
      } else if (tokens.length === 0) {
        tokens.push({ type: "num", value: 0 });
      }
      // Si hay operadores consecutivos residuales, prevalece el último
      if (tokens.length > 0 && tokens[tokens.length - 1].type === "op") {
        tokens[tokens.length - 1] = { type: "op", value: op };
      } else {
        tokens.push({ type: "op", value: op });
      }
    } else if ((ch >= "0" && ch <= "9") || ch === ".") {
      if (ch === "." && numBuffer.includes(".")) {
        continue;
      }
      numBuffer += ch;
    }
  }

  if (numBuffer !== "") {
    const parsed = Number.parseFloat(numBuffer);
    tokens.push({ type: "num", value: Number.isFinite(parsed) ? parsed : 0 });
  }

  if (tokens.length === 0) return 0;
  if (tokens[tokens.length - 1].type === "op") {
    tokens.pop();
  }

  // Paso 1: resolver multiplicaciones y divisiones (*, /)
  const pass1: Token[] = [];
  let i = 0;
  while (i < tokens.length) {
    const tok = tokens[i];
    if (tok.type === "op" && (tok.value === "*" || tok.value === "/")) {
      const prev = pass1.pop();
      const next = tokens[i + 1];
      const left = prev && prev.type === "num" ? prev.value : 0;
      const right = next && next.type === "num" ? next.value : 0;
      if (tok.value === "/") {
        if (right === 0) {
          return 0; // Protección explícita ante división por cero
        }
        pass1.push({ type: "num", value: left / right });
      } else {
        pass1.push({ type: "num", value: left * right });
      }
      i += 2;
    } else {
      pass1.push(tok);
      i += 1;
    }
  }

  // Paso 2: resolver sumas y restas (+, -)
  let acc = pass1[0]?.type === "num" ? pass1[0].value : 0;
  for (let j = 1; j < pass1.length; j += 2) {
    const opTok = pass1[j];
    const nextTok = pass1[j + 1];
    if (!opTok || opTok.type !== "op" || !nextTok || nextTok.type !== "num") {
      break;
    }
    if (opTok.value === "+") {
      acc += nextTok.value;
    } else if (opTok.value === "-") {
      acc -= nextTok.value;
    }
  }

  return roundCurrency(acc);
};

export const divideExpressionByTwo = (rawExpr: string): {
  resultStr: string;
  previewExpr: string;
} => {
  const baseVal = evaluateExpression(rawExpr);
  if (baseVal <= 0) {
    return { resultStr: "0", previewExpr: "" };
  }
  const baseDisplay = formatCalculatedAmount(baseVal);
  const divided = roundCurrency(baseVal / 2);
  return {
    resultStr: formatCalculatedAmount(divided),
    previewExpr: `${baseDisplay} ÷ 2 =`,
  };
};
