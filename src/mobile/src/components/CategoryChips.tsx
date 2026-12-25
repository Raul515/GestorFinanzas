import { useState, ChangeEvent } from "react";
import { Search, X, Check, Plus } from "lucide-react";
import { SubcategoryItem } from "../types";
import {
  EXPENSE_BLOCK_META,
  EXPENSE_BLOCK_ORDER,
  ExpenseBudgetBlock,
  classifyBudgetBlock,
  getSubcategoryEmoji,
  sortSubcategoriesForBlock,
} from "../utils/categories";

export { getSubcategoryEmoji };

interface CategoryChipsProps {
  subcategories: SubcategoryItem[];
  selectedSubcategoryId: number | null;
  onSelectSubcategory: (subcat: SubcategoryItem) => void;
  onCreateSubcategory?: (
    name: string,
    categoryName: string
  ) => Promise<SubcategoryItem | null> | SubcategoryItem | null;
  txType?: "EXPENSE" | "INCOME";
  activeBlock?: ExpenseBudgetBlock;
  onSelectBlock?: (block: ExpenseBudgetBlock) => void;
}

export const CategoryChips = ({
  subcategories,
  selectedSubcategoryId,
  onSelectSubcategory,
  onCreateSubcategory,
  txType = "EXPENSE",
  activeBlock = "WANTS",
  onSelectBlock,
}: CategoryChipsProps) => {
  const isIncome = txType === "INCOME";
  const [modalOpen, setModalOpen] = useState(false);
  const [modalBlock, setModalBlock] = useState<ExpenseBudgetBlock>(activeBlock);
  const [searchQuery, setSearchQuery] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [newSubcatName, setNewSubcatName] = useState("");
  const [newCategoryName, setNewCategoryName] = useState(() =>
    isIncome ? "Ingresos Netos" : EXPENSE_BLOCK_META[activeBlock].categoryName
  );

  // Subcategorías visibles en el carrusel horizontal principal
  const blockSubcategories = isIncome
    ? sortSubcategoriesForBlock(subcategories)
    : sortSubcategoriesForBlock(
        subcategories.filter((s) => classifyBudgetBlock(s) === activeBlock)
      );

  const selectedObj = selectedSubcategoryId
    ? blockSubcategories.find((s) => s.id === selectedSubcategoryId)
    : undefined;
  const activeChips = [...blockSubcategories];
  if (selectedObj && activeChips.indexOf(selectedObj) > 5) {
    activeChips.splice(activeChips.indexOf(selectedObj), 1);
    activeChips.unshift(selectedObj);
  }

  // Lista mostrada en el modal "Ver todas"
  const trimmedQuery = searchQuery.trim().toLowerCase();
  const isGlobalSearch = trimmedQuery.length > 0;
  const filteredModalList = isGlobalSearch
    ? sortSubcategoriesForBlock(
        subcategories.filter(
          (s) =>
            s.name.toLowerCase().includes(trimmedQuery) ||
            s.category_name.toLowerCase().includes(trimmedQuery)
        )
      )
    : isIncome
    ? sortSubcategoriesForBlock(subcategories)
    : sortSubcategoriesForBlock(
        subcategories.filter((s) => classifyBudgetBlock(s) === modalBlock)
      );

  const handleOpenModal = () => {
    setModalBlock(activeBlock);
    setSearchQuery("");
    setIsCreating(false);
    setModalOpen(true);
  };

  const handleOpenCreateForm = () => {
    setNewSubcatName(searchQuery.trim());
    setNewCategoryName(
      isIncome ? "Ingresos Netos" : EXPENSE_BLOCK_META[modalBlock].categoryName
    );
    setIsCreating(true);
  };

  const handleSubmitNewSubcategory = async () => {
    if (!newSubcatName.trim()) return;

    if (onCreateSubcategory) {
      const created = await onCreateSubcategory(newSubcatName.trim(), newCategoryName);
      if (created) {
        onSelectSubcategory(created);
      }
    } else {
      const tempSubcat: SubcategoryItem = {
        id: -Date.now(),
        name: newSubcatName.trim(),
        category_id: isIncome
          ? 1
          : newCategoryName.includes("50%")
          ? 2
          : newCategoryName.includes("20%")
          ? 4
          : 3,
        category_name: newCategoryName,
        category_type: isIncome ? "income" : "expense",
        is_frequent: true,
      };
      onSelectSubcategory(tempSubcat);
    }

    setIsCreating(false);
    setSearchQuery("");
    setModalOpen(false);
  };

  return (
    <div className="w-full flex flex-col gap-1.5">
      {/* Nivel 1: Segmented Control de 3 bloques 50/30/20 (solo en modo Gasto) */}
      {!isIncome && (
        <div className="grid grid-cols-3 gap-1 bg-[#0F172A] p-0.5 rounded-xl border border-white/[0.08]">
          {EXPENSE_BLOCK_ORDER.map((blockKey) => {
            const meta = EXPENSE_BLOCK_META[blockKey];
            const isActive = activeBlock === blockKey;
            return (
              <button
                key={blockKey}
                type="button"
                onClick={() => onSelectBlock?.(blockKey)}
                className={`py-1.5 px-2 rounded-lg text-[11px] font-bold flex items-center justify-center gap-1 transition-all border active:scale-95 ${
                  isActive
                    ? meta.activeClass
                    : "border-transparent text-slate-400 hover:text-slate-200"
                }`}
              >
                <span className="text-xs leading-none">{meta.emoji}</span>
                <span className="truncate">{meta.shortLabel}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Nivel 2: Carrusel horizontal filtrado exclusivamente por el bloque activo */}
      <div
        className="flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5 px-0.5"
        style={{
          WebkitOverflowScrolling: "touch",
          touchAction: "pan-x",
          overscrollBehaviorX: "contain",
        }}
      >
        {activeChips.map((subcat) => {
          const isSelected = selectedSubcategoryId === subcat.id;
          const emoji = getSubcategoryEmoji(subcat.name);
          const blockMeta = !isIncome ? EXPENSE_BLOCK_META[activeBlock] : null;
          return (
            <button
              key={subcat.id}
              type="button"
              onClick={() => onSelectSubcategory(subcat)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap transition-all border shrink-0 active:scale-95 ${
                isSelected
                  ? blockMeta
                    ? `${blockMeta.activeClass} ring-1 ring-white/10`
                    : "bg-sky-500/[0.18] text-sky-300 border-sky-500/60 shadow-[0_0_12px_rgba(56,189,248,0.2)]"
                  : "bg-[#0F172A] text-slate-300 border-white/[0.08] hover:border-slate-700 active:bg-[#172033]"
              }`}
            >
              <span className="text-sm">{emoji}</span>
              <span>{subcat.name}</span>
            </button>
          );
        })}

        {/* Botón para abrir modal con pestañas y búsqueda global */}
        <button
          type="button"
          onClick={handleOpenModal}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap border border-white/[0.08] bg-[#0F172A] text-slate-400 hover:text-slate-200 shrink-0 active:scale-95 active:bg-[#172033]"
        >
          <Search className="w-3.5 h-3.5 text-slate-400" />
          <span>Ver todas</span>
        </button>
      </div>

      {/* Modal / Selector completo con pestañas por bloque y búsqueda global */}
      {modalOpen && (
        <div className="fixed top-0 left-0 right-0 h-[var(--vvh,100dvh)] z-50 bg-black/85 backdrop-blur-md flex flex-col justify-end sm:justify-center p-0 sm:p-4 animate-fade-in">
          <div className="bg-[#0B1324] border border-white/[0.08] rounded-t-3xl sm:rounded-2xl h-[min(78dvh,calc(var(--vvh,100dvh)*0.88))] max-h-[calc(var(--vvh,100dvh)*0.90)] flex flex-col w-full max-w-md mx-auto shadow-2xl overflow-hidden pb-[env(safe-area-inset-bottom,0px)]">
            {/* Cabecera del modal */}
            <div className="flex items-center justify-between p-4 border-b border-white/[0.08]">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  <Search className="w-4 h-4" />
                </div>
                <h3 className="font-extrabold text-slate-100 text-sm">
                  {isCreating ? "Nueva Subcategoría" : "Seleccionar Subcategoría"}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => {
                  setModalOpen(false);
                  setIsCreating(false);
                }}
                className="p-1 rounded-full text-slate-400 hover:text-slate-200 active:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {isCreating ? (
              /* Mini-formulario de alta rápida al vuelo */
              <div className="p-4 flex flex-col gap-4">
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium text-slate-400">
                    Nombre de la subcategoría
                  </label>
                  <input
                    type="text"
                    value={newSubcatName}
                    onChange={(e: ChangeEvent<HTMLInputElement>) => setNewSubcatName(e.target.value)}
                    placeholder="Ej. Pádel, Sushi, Spotify..."
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                    autoFocus
                  />
                </div>

                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-medium text-slate-400">
                    Tipo ({isIncome ? "Categoría de Ingreso" : "Regla 50/30/20"})
                  </label>
                  {isIncome ? (
                    <div className="grid grid-cols-1 gap-2">
                      <button
                        type="button"
                        onClick={() => setNewCategoryName("Ingresos Netos")}
                        className="p-2 rounded-xl text-xs font-bold border text-center transition-all bg-sky-500/20 border-sky-500 text-sky-300"
                      >
                        💰 Ingresos Netos
                      </button>
                    </div>
                  ) : (
                    <div className="grid grid-cols-3 gap-2">
                      {EXPENSE_BLOCK_ORDER.map((blockKey) => {
                        const meta = EXPENSE_BLOCK_META[blockKey];
                        const isChosen = newCategoryName === meta.categoryName;
                        return (
                          <button
                            key={blockKey}
                            type="button"
                            onClick={() => setNewCategoryName(meta.categoryName)}
                            className={`p-2 rounded-xl text-xs border text-center transition-all ${
                              isChosen
                                ? `${meta.activeClass} font-bold`
                                : "bg-slate-950 border-slate-800 text-slate-400 font-medium"
                            }`}
                          >
                            {meta.emoji} {meta.shortLabel}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsCreating(false)}
                    className="flex-1 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-sm font-semibold active:bg-slate-700"
                  >
                    Atrás
                  </button>
                  <button
                    type="button"
                    onClick={handleSubmitNewSubcategory}
                    disabled={!newSubcatName.trim()}
                    className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-sm font-bold active:bg-emerald-400 disabled:opacity-50"
                  >
                    Crear y Usar
                  </button>
                </div>
              </div>
            ) : (
              /* Vista normal con pestañas de categoría + búsqueda global */
              <>
                <div className="p-3 border-b border-slate-800 flex flex-col gap-2">
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e: ChangeEvent<HTMLInputElement>) => setSearchQuery(e.target.value)}
                      placeholder="Buscar en todas las categorías..."
                      className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
                      autoFocus
                    />
                    <button
                      type="button"
                      onClick={handleOpenCreateForm}
                      className="p-2 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/20 active:scale-95 shrink-0"
                      title="Nueva subcategoría"
                    >
                      <Plus className="w-5 h-5" />
                    </button>
                  </div>

                  {!isIncome && !isGlobalSearch && (
                    <div className="grid grid-cols-3 gap-1 bg-slate-950 p-0.5 rounded-xl border border-white/[0.06]">
                      {EXPENSE_BLOCK_ORDER.map((blockKey) => {
                        const meta = EXPENSE_BLOCK_META[blockKey];
                        const isTabActive = modalBlock === blockKey;
                        const count = subcategories.filter(
                          (s) => classifyBudgetBlock(s) === blockKey
                        ).length;
                        return (
                          <button
                            key={blockKey}
                            type="button"
                            onClick={() => setModalBlock(blockKey)}
                            className={`py-1.5 px-1.5 rounded-lg text-[11px] font-bold flex items-center justify-center gap-1 transition-all border ${
                              isTabActive
                                ? meta.activeClass
                                : "border-transparent text-slate-400 hover:text-slate-200"
                            }`}
                          >
                            <span>{meta.emoji}</span>
                            <span className="truncate">{meta.shortLabel}</span>
                            <span className="text-[9.5px] opacity-70">{count}</span>
                          </button>
                        );
                      })}
                    </div>
                  )}

                  {!isIncome && isGlobalSearch && (
                    <div className="text-[10.5px] text-slate-400 px-0.5">
                      Mostrando resultados en las 3 categorías ({filteredModalList.length})
                    </div>
                  )}
                </div>

                {/* Lista con scroll */}
                <div className="overflow-y-auto p-3 flex flex-col gap-1.5 divide-y divide-white/[0.06]">
                  {filteredModalList.length === 0 ? (
                    <div className="py-6 flex flex-col items-center justify-center gap-3 text-center">
                      <span className="text-slate-500 text-sm">
                        No se encontró "{searchQuery}".
                      </span>
                      <button
                        type="button"
                        onClick={handleOpenCreateForm}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 text-xs font-bold active:scale-95"
                      >
                        <Plus className="w-4 h-4" />
                        <span>Crear "{searchQuery || "Nueva"}"</span>
                      </button>
                    </div>
                  ) : (
                    <>
                      {filteredModalList.map((subcat) => {
                        const isSelected = selectedSubcategoryId === subcat.id;
                        const emoji = getSubcategoryEmoji(subcat.name);
                        const itemBlock = classifyBudgetBlock(subcat);
                        const itemMeta =
                          itemBlock !== "INCOME" ? EXPENSE_BLOCK_META[itemBlock] : null;
                        return (
                          <button
                            key={subcat.id}
                            type="button"
                            onClick={() => {
                              onSelectSubcategory(subcat);
                              setSearchQuery("");
                              setModalOpen(false);
                            }}
                            className={`flex items-center justify-between p-3 rounded-xl transition-all text-left ${
                              isSelected
                                ? "bg-emerald-500/15 text-emerald-300 font-semibold"
                                : "hover:bg-slate-800/60 active:bg-slate-800 text-slate-200"
                            }`}
                          >
                            <div className="flex items-center gap-3 min-w-0">
                              <span className="text-xl shrink-0">{emoji}</span>
                              <div className="min-w-0">
                                <div className="text-sm font-medium truncate">{subcat.name}</div>
                                <div className="flex items-center gap-1.5 mt-0.5">
                                  {itemMeta ? (
                                    <span
                                      className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${itemMeta.badgeClass}`}
                                    >
                                      {itemMeta.emoji} {itemMeta.shortLabel}
                                    </span>
                                  ) : (
                                    <span className="text-[11px] text-slate-500">
                                      {subcat.category_name}
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>
                            {isSelected && <Check className="w-5 h-5 text-emerald-400 shrink-0" />}
                          </button>
                        );
                      })}

                      {/* Botón al final de la lista para crear otra */}
                      <button
                        type="button"
                        onClick={handleOpenCreateForm}
                        className="flex items-center justify-center gap-2 p-3 mt-2 rounded-xl border border-dashed border-slate-800 text-slate-400 hover:text-emerald-400 text-xs font-semibold"
                      >
                        <Plus className="w-4 h-4" />
                        <span>Añadir otra subcategoría al vuelo</span>
                      </button>
                    </>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
