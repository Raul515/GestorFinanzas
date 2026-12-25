import { SubcategoryItem } from "../types";

export type BudgetBlock = "NEEDS" | "WANTS" | "SAVINGS" | "INCOME";
export type ExpenseBudgetBlock = "NEEDS" | "WANTS" | "SAVINGS";

export const EXPENSE_BLOCK_ORDER: ExpenseBudgetBlock[] = ["NEEDS", "WANTS", "SAVINGS"];

export const EXPENSE_BLOCK_META: Record<
  ExpenseBudgetBlock,
  {
    shortLabel: string;
    categoryName: string;
    emoji: string;
    activeClass: string;
    badgeClass: string;
  }
> = {
  NEEDS: {
    shortLabel: "Necesidad",
    categoryName: "Necesidades Básicas (50%)",
    emoji: "🛒",
    activeClass:
      "bg-emerald-500/20 border-emerald-500/60 text-emerald-300 shadow-[0_0_10px_rgba(16,185,129,0.2)]",
    badgeClass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  },
  WANTS: {
    shortLabel: "Deseo",
    categoryName: "Deseos (30%)",
    emoji: "☕",
    activeClass:
      "bg-amber-500/20 border-amber-500/60 text-amber-300 shadow-[0_0_10px_rgba(245,158,11,0.2)]",
    badgeClass: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  },
  SAVINGS: {
    shortLabel: "Ahorro",
    categoryName: "Ahorro e Inversión (20%)",
    emoji: "📈",
    activeClass:
      "bg-indigo-500/20 border-indigo-500/60 text-indigo-300 shadow-[0_0_10px_rgba(99,102,241,0.2)]",
    badgeClass: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  },
};

export const sortSubcategoriesForBlock = (items: SubcategoryItem[]): SubcategoryItem[] =>
  [...items].sort((a, b) => {
    if (Boolean(a.is_frequent) !== Boolean(b.is_frequent)) {
      return a.is_frequent ? -1 : 1;
    }
    return a.name.localeCompare(b.name, "es");
  });

export const isIncomeSubcategory = (
  sub?: Pick<SubcategoryItem, "category_type" | "category_name"> | null
): boolean => {
  if (!sub) return false;
  const cType = (sub.category_type || "").toLowerCase();
  const cName = (sub.category_name || "").toLowerCase();
  return cType === "income" || cType === "ingreso" || cName.includes("ingreso");
};

export const classifyBudgetBlock = (
  sub?: Pick<SubcategoryItem, "category_id" | "category_name" | "category_type"> | null
): BudgetBlock => {
  if (!sub) return "WANTS";
  if (isIncomeSubcategory(sub)) return "INCOME";
  const catLower = (sub.category_name || "").toLowerCase();
  if (catLower.includes("necesidad") || catLower.includes("50") || sub.category_id === 2) {
    return "NEEDS";
  }
  if (catLower.includes("ahorro") || catLower.includes("invers") || catLower.includes("20") || sub.category_id === 4) {
    return "SAVINGS";
  }
  return "WANTS";
};

export const buildTempSubcategory = (
  name: string,
  categoryName: string,
  isIncome = false
): SubcategoryItem => ({
  id: -Math.floor(Date.now() % 1000000),
  name: name.trim(),
  category_id: isIncome ? 1 : categoryName.toLowerCase().includes("necesidad") ? 2 : categoryName.toLowerCase().includes("ahorro") ? 4 : 3,
  category_name: categoryName,
  category_type: isIncome ? "income" : "expense",
  is_frequent: true,
});

export const getSubcategoryEmoji = (name: string): string => {
  const lower = (name || "").toLowerCase();
  if (lower.includes("nómina") || lower.includes("nomina") || lower.includes("salario") || lower.includes("sueldo")) return "💰";
  if (lower.includes("bizum")) return "📲";
  if (lower.includes("devoluc") || lower.includes("reembols")) return "🔄";
  if (lower.includes("venta") || lower.includes("vinted") || lower.includes("wallapop")) return "🏷️";
  if (lower.includes("ingreso") || lower.includes("interes") || lower.includes("dividend")) return "💵";
  if (lower.includes("café") || lower.includes("cafe") || lower.includes("desayun")) return "☕";
  if (lower.includes("super") || lower.includes("compra") || lower.includes("mercadona") || lower.includes("aliment")) return "🛒";
  if (lower.includes("restauran") || lower.includes("cen") || lower.includes("comid") || lower.includes("bar")) return "🍽️";
  if (lower.includes("gasol") || lower.includes("combust") || lower.includes("diesel")) return "⛽";
  if (lower.includes("farmac") || lower.includes("medic") || lower.includes("salud")) return "💊";
  if (lower.includes("transpor") || lower.includes("metro") || lower.includes("bus") || lower.includes("tren")) return "🚇";
  if (lower.includes("pádel") || lower.includes("padel") || lower.includes("gimnas") || lower.includes("deport")) return "🎾";
  if (lower.includes("alquiler") || lower.includes("hipoteca") || lower.includes("hogar") || lower.includes("vivienda")) return "🏠";
  if (lower.includes("luz") || lower.includes("agua") || lower.includes("gas") || lower.includes("suministr")) return "💡";
  if (lower.includes("suscrip") || lower.includes("netflix") || lower.includes("spotify") || lower.includes("internet")) return "📱";
  if (lower.includes("ropa") || lower.includes("calzad")) return "👕";
  if (lower.includes("viaj") || lower.includes("hotel") || lower.includes("vuelo")) return "✈️";
  if (lower.includes("emergenc") || lower.includes("colch")) return "🛡️";
  if (lower.includes("ahorr") || lower.includes("invers")) return "📈";
  return "🏷️";
};
