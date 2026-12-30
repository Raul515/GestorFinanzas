import {
  CatalogData,
  FixedCommitmentsTemplatesResponse,
  FixedCommitmentTemplateItem,
  HistoricalTransactionItem,
  MobileCyclePreviewResponse,
  MobileMonthlyGuidelinesResponse,
  MobileMonthlySummary,
  MobilePersonalFundsSyncResponse,
  MobileTransaction,
  MobileVersionInfo,
  MonthlyFixedCommitmentItem,
  MonthlyFixedCommitmentsResponse,
  OnboardingApplyRequest,
  OnboardingApplyResponse,
  OnboardingStatusResponse,
  PersonalFundItem,
  PersonalFundsOverviewData,
  QueuedFundMovement,
  SearchResponse,
  SubcategoryItem,
} from "../types";
import { isNativeOrLocalOrigin, normalizeServerUrl } from "../utils/formatters";
import { getStoredPairingToken, getStoredServerUrl } from "./storage/config";

export const getBaseApiUrl = (): string => {
  const customUrl = getStoredServerUrl();
  if (customUrl) return customUrl;

  if (typeof window !== "undefined" && window.location.origin) {
    const orig = window.location.origin;
    if (!isNativeOrLocalOrigin(orig)) {
      return orig;
    }
  }
  return "http://localhost:8000";
};

export interface TestConnectionResult {
  success: boolean;
  isPaired: boolean;
  message: string;
  statusCode?: number;
}

export interface PairWithPinResult {
  success: boolean;
  pairingToken?: string;
  message: string;
}

const getCommonHeaders = (): Record<string, string> => {
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  const token = getStoredPairingToken();
  if (token) {
    headers["X-Mobile-Pairing-Token"] = token;
  }
  return headers;
};

export const fetchWithTimeout = async (
  url: string,
  options: RequestInit = {},
  timeoutMs = 8000
): Promise<Response> => {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timeoutId);
  }
};

const isAuthError = (status: number): boolean => status === 401 || status === 403;

export const pairWithPin = async (
  targetUrl: string,
  pin: string
): Promise<PairWithPinResult> => {
  const cleanUrl = normalizeServerUrl(targetUrl);
  if (!cleanUrl) {
    return { success: false, message: "La URL del servidor no puede estar vacía" };
  }
  const cleanPin = pin.trim();
  if (!/^\d{6}$/.test(cleanPin)) {
    return { success: false, message: "El PIN debe tener exactamente 6 dígitos numéricos" };
  }

  try {
    const res = await fetchWithTimeout(
      `${cleanUrl}/api/mobile/pair-pin`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ pin: cleanPin, device_name: "Mobile App" }),
      },
      4000
    );

    const data = await res.json().catch(() => ({}));
    if (res.ok && data.success && data.pairing_token) {
      return {
        success: true,
        pairingToken: data.pairing_token,
        message: data.message || "✓ Dispositivo vinculado con éxito.",
      };
    }
    return {
      success: false,
      message: data.detail || data.message || "PIN no válido o caducado.",
    };
  } catch (err) {
    console.warn("Error en pairWithPin:", err);
    return {
      success: false,
      message: "No se pudo conectar con el servidor. Verifica la URL o la red Wi-Fi.",
    };
  }
};

export const testServerConnection = async (
  targetUrl: string,
  token?: string
): Promise<TestConnectionResult> => {
  const cleanUrl = normalizeServerUrl(targetUrl);
  if (!cleanUrl) {
    return { success: false, isPaired: false, message: "La URL del servidor no puede estar vacía" };
  }

  try {
    const headers: Record<string, string> = { Accept: "application/json" };
    const effectiveToken = token !== undefined ? token.trim() : getStoredPairingToken() || "";
    if (effectiveToken) {
      headers["X-Mobile-Pairing-Token"] = effectiveToken;
    }

    const res = await fetchWithTimeout(`${cleanUrl}/api/mobile/status`, { headers }, 3000);

    if (res.ok) {
      const data = await res.json();
      const isPaired = typeof data.authenticated === "boolean" ? data.authenticated : false;
      if (isPaired) {
        return { success: true, isPaired: true, message: "¡Conectado y emparejado con éxito!", statusCode: res.status };
      }
      return {
        success: true,
        isPaired: false,
        message: effectiveToken
          ? "Servidor alcanzado, pero el token no coincide"
          : "Servidor alcanzado, pero falta introducir el token",
        statusCode: res.status,
      };
    }
    if (isAuthError(res.status)) {
      return {
        success: true,
        isPaired: false,
        message: "Acceso denegado: token no coincide con el servidor",
        statusCode: res.status,
      };
    }
    return {
      success: false,
      isPaired: false,
      message: `El servidor respondió con error HTTP ${res.status}`,
      statusCode: res.status,
    };
  } catch (err: any) {
    if (err?.name === "AbortError") {
      return { success: false, isPaired: false, message: "Tiempo de espera agotado (3s). Revisa la IP y la red" };
    }
    console.warn("Error probando conexión con servidor:", err);
    return { success: false, isPaired: false, message: "No se pudo conectar al servidor. Comprueba la IP y la red" };
  }
};

export const fetchCatalog = async (): Promise<CatalogData | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/catalog`,
      { headers: getCommonHeaders() },
      5000
    );
    if (!res.ok) {
      console.warn(`Error HTTP ${res.status} al obtener catálogo móvil`);
      return null;
    }
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchCatalog:", err);
    return null;
  }
};

export const syncTransactionsWithBackend = async (
  pendingTxs: MobileTransaction[]
): Promise<{
  success: boolean;
  processedCount: number;
  ignoredCount: number;
  isUnauthorized?: boolean;
  isValidationError?: boolean;
  validationDetail?: string;
} | null> => {
  if (pendingTxs.length === 0) {
    return { success: true, processedCount: 0, ignoredCount: 0 };
  }

  const payload = {
    device_id: "mobile-client",
    transactions: pendingTxs.map((t) => ({
      event_id: t.event_id,
      scope: t.scope,
      type: t.type || "EXPENSE",
      amount: t.amount,
      description: t.description,
      date: t.date,
      subcategory_id: t.subcategory_id,
      subcategory_name: t.subcategory_name,
      created_at_utc: t.created_at_utc,
      receipt_base64: t.receipt_base64,
      receipt_filename: t.receipt_filename,
      is_reimbursable: Boolean(t.is_reimbursable),
      reimburses_transaction_id: t.reimburses_transaction_id ?? null,
      reimburses_mobile_event_id: t.reimburses_mobile_event_id ?? null,
      tags: t.tags || [],
    })),
  };

  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/sync`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      12000
    );

    if (isAuthError(res.status)) {
      return { success: false, processedCount: 0, ignoredCount: 0, isUnauthorized: true };
    }

    if (res.status === 400 || res.status === 422) {
      const errBody = await res.json().catch(() => null);
      let detail = `Error de validación de datos (${res.status})`;
      if (errBody?.detail) {
        if (Array.isArray(errBody.detail)) {
          detail = errBody.detail
            .map((d: any) => `${(d.loc || []).join(".")}: ${d.msg || "inválido"}`)
            .join(" | ");
        } else {
          detail = String(errBody.detail);
        }
      }
      console.warn("Validación HTTP 422 en /api/mobile/sync:", detail);
      return {
        success: false,
        processedCount: 0,
        ignoredCount: 0,
        isValidationError: true,
        validationDetail: detail,
      };
    }

    if (!res.ok) {
      console.warn(`Error HTTP ${res.status} en syncTransactionsWithBackend`);
      return null;
    }
    const data = await res.json();
    return {
      success: data.success,
      processedCount: data.processed_count,
      ignoredCount: data.ignored_duplicates_count,
    };
  } catch (err) {
    console.warn("Error de red en syncTransactionsWithBackend:", err);
    return null;
  }
};

export const checkServerStatus = async (): Promise<{ isOnline: boolean; isPaired: boolean }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/status`,
      { headers: getCommonHeaders() },
      2500
    );

    if (isAuthError(res.status)) {
      return { isOnline: true, isPaired: false };
    }
    if (!res.ok) return { isOnline: false, isPaired: false };

    const data = await res.json();
    const storedToken = getStoredPairingToken();
    const isPaired =
      typeof data.authenticated === "boolean"
        ? data.authenticated
        : !!(storedToken && data.pairing_token && storedToken === data.pairing_token);

    return { isOnline: true, isPaired };
  } catch {
    return { isOnline: false, isPaired: false };
  }
};

export const fetchMonthlySummary = async (month?: string): Promise<MobileMonthlySummary | null> => {
  try {
    const query = month ? `?month=${encodeURIComponent(month)}` : "";
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/summary${query}`,
      { headers: getCommonHeaders() },
      6000
    );
    if (!res.ok) {
      console.warn(`Error HTTP ${res.status} en fetchMonthlySummary`);
      return null;
    }
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMonthlySummary:", err);
    return null;
  }
};

export const updateMonthlyBudget = async (
  subcategoryId: number,
  amount: number,
  month?: string
): Promise<boolean> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/budget`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          subcategory_id: subcategoryId,
          amount,
          month: month || undefined,
        }),
      },
      6000
    );
    return res.ok;
  } catch (err) {
    console.warn("Error de red en updateMonthlyBudget:", err);
    return false;
  }
};

export const createSubcategoryOnTheFly = async (
  name: string,
  categoryName: string
): Promise<SubcategoryItem | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/subcategory`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ name, category_name: categoryName }),
      },
      6000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en createSubcategoryOnTheFly:", err);
    return null;
  }
};

export const fetchLatestVersion = async (): Promise<MobileVersionInfo | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/version`,
      { headers: getCommonHeaders() },
      4000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchLatestVersion:", err);
    return null;
  }
};

export const getApkDownloadUrl = (): string => `${getBaseApiUrl()}/api/mobile/download-apk`;

export interface DeleteMobileTransactionResult {
  ok: boolean;
  blocked?: boolean;
  errorMessage?: string;
}

export const deleteMobileTransactionDetailed = async (
  idOrEventId: string | number
): Promise<DeleteMobileTransactionResult> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/transactions/${encodeURIComponent(String(idOrEventId))}`,
      {
        method: "DELETE",
        headers: getCommonHeaders(),
      },
      6000
    );
    if (res.ok || res.status === 404) {
      return { ok: true };
    }
    if (res.status === 400 || res.status === 409) {
      const data = await res.json().catch(() => ({}));
      return {
        ok: false,
        blocked: true,
        errorMessage: data.detail || "No se puede eliminar este movimiento por una restricción contable.",
      };
    }
    return { ok: false, blocked: false };
  } catch (err) {
    console.warn("Error de red en deleteMobileTransactionDetailed:", err);
    return { ok: false, blocked: false };
  }
};

export const deleteMobileTransaction = async (idOrEventId: string | number): Promise<boolean> => {
  const res = await deleteMobileTransactionDetailed(idOrEventId);
  return res.ok;
};

export const updateMobileTransactionReimbursable = async (
  idOrEventId: string | number,
  isReimbursable: boolean
): Promise<{ ok: boolean; item?: HistoricalTransactionItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/transactions/${encodeURIComponent(String(idOrEventId))}/reimbursable`,
      {
        method: "PATCH",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ is_reimbursable: Boolean(isReimbursable) }),
      },
      6000
    );
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
      return { ok: true, item: data as HistoricalTransactionItem };
    }
    return {
      ok: false,
      errorMessage: data.detail || "No se pudo actualizar el estado compartido del gasto.",
    };
  } catch (err) {
    console.warn("Error de red en updateMobileTransactionReimbursable:", err);
    return {
      ok: false,
      errorMessage: "Sin conexión con el servidor para actualizar este movimiento sincronizado.",
    };
  }
};

export interface UpdateMobileTransactionPayload {
  date?: string;
  amount?: number;
  description?: string;
  subcategory_id?: number;
  subcategory_name?: string;
  type?: "EXPENSE" | "INCOME";
  is_reimbursable?: boolean;
  tags?: string[];
  receipt_base64?: string | null;
  remove_receipt?: boolean;
}

export interface UpdateMobileTransactionResult {
  ok: boolean;
  item?: HistoricalTransactionItem;
  isUnauthorized?: boolean;
  isValidationError?: boolean;
  isNetworkError?: boolean;
  errorMessage?: string;
}

export const updateMobileTransaction = async (
  idOrEventId: string | number,
  payload: UpdateMobileTransactionPayload
): Promise<UpdateMobileTransactionResult> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/transactions/${encodeURIComponent(String(idOrEventId))}`,
      {
        method: "PUT",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );

    if (isAuthError(res.status)) {
      return {
        ok: false,
        isUnauthorized: true,
        errorMessage: "Token de emparejamiento inválido o expirado.",
      };
    }

    const data = await res.json().catch(() => ({}));
    if (res.ok) {
      return { ok: true, item: data as HistoricalTransactionItem };
    }

    if (res.status === 400 || res.status === 404 || res.status === 422) {
      return {
        ok: false,
        isValidationError: true,
        errorMessage: data.detail || `Error al editar el movimiento (HTTP ${res.status}).`,
      };
    }

    return {
      ok: false,
      errorMessage: data.detail || `Error HTTP ${res.status} al editar el movimiento.`,
    };
  } catch (err) {
    console.warn("Error de red en updateMobileTransaction:", err);
    return {
      ok: false,
      isNetworkError: true,
      errorMessage: "Sin conexión con el servidor. La edición se encolará localmente.",
    };
  }
};

export const searchMobileTransactions = async (
  query: string,
  limit = 50
): Promise<SearchResponse | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/transactions/search?q=${encodeURIComponent(query)}&limit=${limit}`,
      { headers: getCommonHeaders() },
      8000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en searchMobileTransactions:", err);
    return null;
  }
};

export const fetchHistoryCache = async (months = 12): Promise<HistoricalTransactionItem[] | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/transactions/history-cache?months=${months}`,
      { headers: getCommonHeaders() },
      8000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchHistoryCache:", err);
    return null;
  }
};

export const getReceiptImageUrl = (urlOrFilename?: string | null): string | undefined => {
  if (!urlOrFilename) return undefined;
  if (urlOrFilename.startsWith("data:") || urlOrFilename.startsWith("blob:")) return urlOrFilename;
  const path = urlOrFilename.startsWith("/api/") ? urlOrFilename : `/api/mobile/receipts/${urlOrFilename}`;
  return `${getBaseApiUrl()}${path}`;
};

export const fetchReceiptBlobUrl = async (imageUrl: string): Promise<string | null> => {
  try {
    const res = await fetchWithTimeout(
      imageUrl,
      { headers: getCommonHeaders() },
      8000
    );
    if (!res.ok) return null;
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  } catch (err) {
    console.warn("Error descargando comprobante autenticado:", err);
    return null;
  }
};

export const createMobilePersonalFund = async (payload: {
  name: string;
  block: "SAVINGS" | "WANTS" | "NEEDS";
  target_amount?: number | null;
}): Promise<{ ok: boolean; fund?: PersonalFundItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/personal-funds`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      return { ok: true, fund: body as PersonalFundItem };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al crear la hucha.`,
    };
  } catch (err) {
    console.warn("Error de red en createMobilePersonalFund:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para crear la hucha." };
  }
};

export const deleteMobilePersonalFund = async (
  subcategoryId: number
): Promise<{
  ok: boolean;
  message?: string;
  deletedMode?: "PHYSICAL" | "ARCHIVED";
  errorMessage?: string;
}> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/personal-funds/${subcategoryId}`,
      {
        method: "DELETE",
        headers: getCommonHeaders(),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok && body?.success) {
      return {
        ok: true,
        message: body.message || "Hucha eliminada correctamente.",
        deletedMode: body.deleted_mode,
      };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al eliminar la hucha.`,
    };
  } catch (err) {
    console.warn("Error de red en deleteMobilePersonalFund:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para eliminar la hucha." };
  }
};

export const fetchMobilePersonalFunds = async (): Promise<PersonalFundsOverviewData | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/personal-funds`,
      { headers: getCommonHeaders() },
      8000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMobilePersonalFunds:", err);
    return null;
  }
};

export interface SyncPersonalFundsResult {
  response: MobilePersonalFundsSyncResponse | null;
  isUnauthorized?: boolean;
  isValidationError?: boolean;
}

export const syncMobileFundMovements = async (
  movements: QueuedFundMovement[]
): Promise<SyncPersonalFundsResult> => {
  const ordered = [...movements].sort((a, b) =>
    (a.created_at_utc || "").localeCompare(b.created_at_utc || "")
  );
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/personal-funds/sync`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          device_id: "mobile-app",
          movements: ordered.map((m) => ({
            event_id: m.event_id,
            action_type: m.action_type,
            subcategory_id: m.subcategory_id,
            to_subcategory_id: m.to_subcategory_id ?? null,
            amount: m.amount ?? null,
            movement_date: m.movement_date,
            description: m.description || "",
            target_amount: m.target_amount ?? null,
            created_at_utc: m.created_at_utc,
          })),
        }),
      },
      12000
    );

    if (res.ok) {
      return { response: await res.json() };
    }
    if (isAuthError(res.status)) {
      return { response: null, isUnauthorized: true };
    }
    if (res.status === 422 || res.status === 400) {
      return { response: null, isValidationError: true };
    }
    return { response: null };
  } catch (err) {
    console.warn("Error de red en syncMobileFundMovements:", err);
    return { response: null };
  }
};

export const deleteMobileFundMovement = async (
  idOrEventId: string | number
): Promise<{ ok: boolean; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/personal-funds/movements/${encodeURIComponent(String(idOrEventId))}`,
      {
        method: "DELETE",
        headers: getCommonHeaders(),
      },
      6000
    );
    if (res.ok || res.status === 404) {
      return { ok: true };
    }
    const errData = await res.json().catch(() => ({}));
    return {
      ok: false,
      errorMessage: errData.detail || `Error HTTP ${res.status} al deshacer movimiento.`,
    };
  } catch (err) {
    console.warn("Error de red en deleteMobileFundMovement:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

// ---------------------------------------------------------------------------
// Compromisos Fijos Mensuales y Asistente de Onboarding (Spec 023)
// ---------------------------------------------------------------------------

export const fetchMobileOnboardingStatus = async (): Promise<OnboardingStatusResponse | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/status`,
      { headers: getCommonHeaders() },
      6000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMobileOnboardingStatus:", err);
    return null;
  }
};

export const fetchMobileCyclePreview = async (
  cycleStartDay: number
): Promise<MobileCyclePreviewResponse | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/cycle-preview?cycle_start_day=${encodeURIComponent(String(cycleStartDay))}`,
      { headers: getCommonHeaders() },
      5000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMobileCyclePreview:", err);
    return null;
  }
};

export const applyMobileOnboarding = async (
  payload: OnboardingApplyRequest
): Promise<{ ok: boolean; data?: OnboardingApplyResponse; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/onboarding`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      return { ok: true, data: body };
    }
    return {
      ok: false,
      errorMessage: body.detail || `Error HTTP ${res.status} al guardar la configuración.`,
    };
  } catch (err) {
    console.warn("Error de red en applyMobileOnboarding:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

export const fetchMobileFixedTemplates = async (): Promise<FixedCommitmentsTemplatesResponse | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/templates`,
      { headers: getCommonHeaders() },
      6000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMobileFixedTemplates:", err);
    return null;
  }
};

export const createMobileFixedTemplate = async (payload: {
  name: string;
  subcategory_id: number;
  amount: number;
  charge_day?: number | null;
  is_active?: boolean;
  propagate_to_current_cycle?: boolean;
}): Promise<{ ok: boolean; data?: FixedCommitmentTemplateItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/templates`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      8000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data: body };
    return { ok: false, errorMessage: body.detail || `Error HTTP ${res.status} al crear la partida fija.` };
  } catch (err) {
    console.warn("Error de red en createMobileFixedTemplate:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

export const updateMobileFixedTemplate = async (
  templateId: number,
  payload: {
    name?: string;
    subcategory_id?: number;
    amount?: number;
    charge_day?: number | null;
    clear_charge_day?: boolean;
    is_active?: boolean;
    propagate_to_current_cycle?: boolean;
  }
): Promise<{ ok: boolean; data?: FixedCommitmentTemplateItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/templates/${templateId}`,
      {
        method: "PUT",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      8000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data: body };
    return { ok: false, errorMessage: body.detail || `Error HTTP ${res.status} al actualizar la partida fija.` };
  } catch (err) {
    console.warn("Error de red en updateMobileFixedTemplate:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

export const deleteMobileFixedTemplate = async (
  templateId: number,
  propagateToCurrentCycle = true
): Promise<{ ok: boolean; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/templates/${templateId}?propagate_to_current_cycle=${propagateToCurrentCycle ? "true" : "false"}`,
      {
        method: "DELETE",
        headers: getCommonHeaders(),
      },
      8000
    );
    if (res.ok) return { ok: true };
    const body = await res.json().catch(() => ({}));
    return { ok: false, errorMessage: body.detail || `Error HTTP ${res.status} al eliminar la partida fija.` };
  } catch (err) {
    console.warn("Error de red en deleteMobileFixedTemplate:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

export const fetchMobileMonthlyFixedCommitments = async (
  month: string
): Promise<MonthlyFixedCommitmentsResponse | null> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/monthly/${encodeURIComponent(month)}`,
      { headers: getCommonHeaders() },
      6000
    );
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.warn("Error de red en fetchMobileMonthlyFixedCommitments:", err);
    return null;
  }
};

export const updateMobileMonthlyFixedCommitmentAmount = async (
  itemId: number,
  amount: number
): Promise<{ ok: boolean; data?: MonthlyFixedCommitmentItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/monthly/${itemId}`,
      {
        method: "PATCH",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ amount }),
      },
      8000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data: body };
    return { ok: false, errorMessage: body.detail || `Error HTTP ${res.status} al ajustar el importe.` };
  } catch (err) {
    console.warn("Error de red en updateMobileMonthlyFixedCommitmentAmount:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

export const resetMobileMonthlyFixedCommitment = async (
  itemId: number
): Promise<{ ok: boolean; data?: MonthlyFixedCommitmentItem; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/fixed-commitments/monthly/${itemId}/reset`,
      {
        method: "POST",
        headers: getCommonHeaders(),
      },
      8000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data: body };
    return { ok: false, errorMessage: body.detail || `Error HTTP ${res.status} al restablecer el importe.` };
  } catch (err) {
    console.warn("Error de red en resetMobileMonthlyFixedCommitment:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};

// ==============================================================================
// PAUTAS DETERMINISTAS Y BARRIDO DE CIERRE DE CICLO EN MÓVIL (SPEC 024)
// ==============================================================================

const GUIDELINES_CACHE_KEY = "gestor_mobile_guidelines_cache";

export const loadCachedMobileGuidelines = (
  monthStr: string
): MobileMonthlyGuidelinesResponse | null => {
  try {
    const raw = localStorage.getItem(GUIDELINES_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Record<string, MobileMonthlyGuidelinesResponse>;
    return parsed?.[monthStr] || null;
  } catch {
    return null;
  }
};

export const saveCachedMobileGuidelines = (
  monthStr: string,
  payload: MobileMonthlyGuidelinesResponse
): void => {
  try {
    const raw = localStorage.getItem(GUIDELINES_CACHE_KEY);
    const parsed = raw ? (JSON.parse(raw) as Record<string, MobileMonthlyGuidelinesResponse>) : {};
    parsed[monthStr] = payload;
    // Conservar como máximo los últimos 18 ciclos cacheados
    const keys = Object.keys(parsed).sort((a, b) => b.localeCompare(a));
    if (keys.length > 18) {
      for (const oldKey of keys.slice(18)) {
        delete parsed[oldKey];
      }
    }
    localStorage.setItem(GUIDELINES_CACHE_KEY, JSON.stringify(parsed));
  } catch {
    // Ignorar errores de cuota de almacenamiento
  }
};

export const fetchMobileGuidelines = async (
  monthStr?: string
): Promise<MobileMonthlyGuidelinesResponse | null> => {
  try {
    const q = monthStr ? `?month=${encodeURIComponent(monthStr)}` : "";
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines${q}`,
      { headers: getCommonHeaders() },
      8000
    );
    if (!res.ok) return null;
    const data = (await res.json()) as MobileMonthlyGuidelinesResponse;
    if (data?.report?.month_key) {
      saveCachedMobileGuidelines(data.report.month_key, data);
    }
    return data;
  } catch (err) {
    console.warn("Error de red en fetchMobileGuidelines:", err);
    return null;
  }
};

export const executeMobileSweep = async (payload: {
  month_key: string;
  amount: number;
  target_subcategory_id?: number | null;
  mode?: "DEFAULT_SAVINGS" | "INHERIT_STRATEGY" | "CUSTOM_SPLIT";
  allocations?: Array<{ subcategory_id: number; amount: number; percentage?: number | null }>;
}): Promise<{ ok: boolean; message?: string; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines/sweep`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok && body?.success) {
      return { ok: true, message: body.message || "Barrido ejecutado con éxito." };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al ejecutar el barrido.`,
    };
  } catch (err) {
    console.warn("Error de red en executeMobileSweep:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para ejecutar el barrido." };
  }
};

export const applyMobileGuidelineStrategy = async (payload: {
  month_key: string;
  strategy_type: string;
  is_partial: boolean;
  savings_allocations: Array<{ subcategory_id: number; amount: number; percentage?: number | null }>;
  wants_allocations: Array<{ subcategory_id: number; amount: number; percentage?: number | null }>;
}): Promise<{ ok: boolean; message?: string; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines/apply-strategy`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok && body?.success) {
      return { ok: true, message: body.message || "Estrategia aplicada con éxito." };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al aplicar la estrategia.`,
    };
  } catch (err) {
    console.warn("Error de red en applyMobileGuidelineStrategy:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para aplicar la estrategia." };
  }
};

export const revertMobileGuidelineStrategy = async (
  monthKey: string,
  scenarioType: string
): Promise<{ ok: boolean; message?: string; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines/revert-strategy`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ month_key: monthKey, scenario_type: scenarioType }),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok && body?.success) {
      return { ok: true, message: body.message || "Acción revertida con éxito." };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al deshacer la acción.`,
    };
  } catch (err) {
    console.warn("Error de red en revertMobileGuidelineStrategy:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para revertir la acción." };
  }
};

export const compensateMobileDeficit = async (payload: {
  month_key: string;
  action_type:
    | "WANTS_COMPENSATION_NEXT_MONTH"
    | "WANTS_TARGET_COMPENSATION_NEXT_MONTH"
    | "NEEDS_ABSORPTION_CURRENT_WANTS"
    | "FREEZE_WANTS";
  amount?: number;
  target_subcategory_id?: number | null;
  target_subcategory_ids?: number[] | null;
}): Promise<{ ok: boolean; message?: string; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines/compensate-deficit`,
      {
        method: "POST",
        headers: {
          ...getCommonHeaders(),
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      },
      10000
    );
    const body = await res.json().catch(() => ({}));
    if (res.ok && body?.success) {
      return { ok: true, message: body.message || "Compensación aplicada con éxito." };
    }
    return {
      ok: false,
      errorMessage: body.detail || body.message || `Error HTTP ${res.status} al aplicar la compensación.`,
    };
  } catch (err) {
    console.warn("Error de red en compensateMobileDeficit:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor para aplicar la compensación." };
  }
};

export const deleteMobileTargetAdjustment = async (
  adjustmentId: number
): Promise<{ ok: boolean; errorMessage?: string }> => {
  try {
    const res = await fetchWithTimeout(
      `${getBaseApiUrl()}/api/mobile/guidelines/target-adjustments/${adjustmentId}`,
      {
        method: "DELETE",
        headers: getCommonHeaders(),
      },
      8000
    );
    if (res.ok) return { ok: true };
    const body = await res.json().catch(() => ({}));
    return {
      ok: false,
      errorMessage: body.detail || `Error HTTP ${res.status} al anular el recorte compensatorio.`,
    };
  } catch (err) {
    console.warn("Error de red en deleteMobileTargetAdjustment:", err);
    return { ok: false, errorMessage: "Sin conexión con el servidor." };
  }
};
