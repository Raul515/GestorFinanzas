import { PersonalFundsOverviewData, QueuedFundMovement } from "../../types";
import { STORAGE_KEYS } from "./config";

export const loadStoredPersonalFundsCache = (): PersonalFundsOverviewData | null => {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.PERSONAL_FUNDS_CACHE);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && Array.isArray(parsed.funds)) {
      return parsed;
    }
  } catch {
    // fallback
  }
  return null;
};

export const saveStoredPersonalFundsCache = (overview: PersonalFundsOverviewData): void => {
  try {
    localStorage.setItem(STORAGE_KEYS.PERSONAL_FUNDS_CACHE, JSON.stringify(overview));
  } catch (err) {
    console.error("Error guardando caché de fondos personales:", err);
  }
};

export const loadStoredFundMovementsQueue = (): QueuedFundMovement[] => {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.FUND_MOVEMENTS_QUEUE);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
};

export const saveStoredFundMovementsQueue = (queue: QueuedFundMovement[]): void => {
  try {
    localStorage.setItem(STORAGE_KEYS.FUND_MOVEMENTS_QUEUE, JSON.stringify(queue));
  } catch (err) {
    console.error("Error guardando cola offline de huchas:", err);
  }
};

export const loadStoredPendingFundDeletes = (): string[] => {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.PENDING_FUND_DELETES);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
};

export const saveStoredPendingFundDeletes = (ids: string[]): void => {
  try {
    localStorage.setItem(STORAGE_KEYS.PENDING_FUND_DELETES, JSON.stringify(ids));
  } catch (err) {
    console.error("Error guardando borrados pendientes de huchas:", err);
  }
};

export const addPendingFundDelete = (idOrEventId: string | number): void => {
  const strId = String(idOrEventId).trim();
  if (!strId) return;
  const current = loadStoredPendingFundDeletes();
  if (!current.includes(strId)) {
    saveStoredPendingFundDeletes([...current, strId]);
  }
};

export const removePendingFundDelete = (idOrEventId: string | number): void => {
  const strId = String(idOrEventId).trim();
  const current = loadStoredPendingFundDeletes();
  saveStoredPendingFundDeletes(current.filter((id) => id !== strId));
};
