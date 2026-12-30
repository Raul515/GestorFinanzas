import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import { Capacitor } from "@capacitor/core";
import { Browser } from "@capacitor/browser";
import { QuickCaptureView } from "./components/QuickCaptureView";
import { SearchView } from "./components/SearchView";
import { PersonalFundsView } from "./components/PersonalFundsView";
import { HistoryView } from "./components/HistoryView";
import { MonthlySummaryView } from "./components/MonthlySummaryView";
import { NavigationBar } from "./components/NavigationBar";
import { ServerConfigModal } from "./components/ServerConfigModal";
import { EditTransactionFormValues, EditTransactionSheet } from "./components/EditTransactionSheet";
import { FixedCommitmentsModal } from "./components/FixedCommitmentsModal";
import { GuidelinesModal } from "./components/GuidelinesModal";
import { OnboardingWizardModal } from "./components/OnboardingWizardModal";
import {
  ActiveTab,
  HistoricalTransactionItem,
  MobileTransaction,
  MobileVersionInfo,
  PersonalFundMovementItem,
  PersonalFundsOverviewData,
  QueuedFundMovement,
  QueuedTransactionEdit,
  QuickPresetItem,
  SubcategoryItem,
  UnifiedTransactionItem,
} from "./types";
import {
  loadStoredTransactions,
  saveStoredTransactions,
  loadStoredCatalog,
  saveStoredCatalog,
  addSubcategoryToStoredCatalog,
  exportTransactionsToJsonFile,
  extractAndSavePairingTokenFromUrl,
  isIOSDevice,
  getStoredPairingToken,
  saveStoredPairingToken,
  clearStoredPairingToken,
  loadStoredPendingDeletes,
  addPendingDelete,
  removePendingDelete,
  loadStoredPendingEdits,
  upsertPendingEdit,
  removePendingEdit,
  loadStoredQuickPresets,
  saveStoredQuickPresets,
  addQuickPresetFromTransaction,
  findMatchingSubcategory,
  saveStoredMonthlySummary,
  loadStoredMonthlySummariesMap,
  upsertStoredMonthlySummary,
  loadStoredHistoryCache,
  saveStoredHistoryCache,
  getStoredServerUrl,
  saveStoredServerUrl,
  clearStoredServerUrl,
  extractAndSaveServerUrlFromUrl,
  isIncomeSubcategory,
  loadStoredPersonalFundsCache,
  saveStoredPersonalFundsCache,
  loadStoredFundMovementsQueue,
  saveStoredFundMovementsQueue,
  loadStoredPendingFundDeletes,
  addPendingFundDelete,
  removePendingFundDelete,
} from "./services/storage";
import {
  computeOfflineMonthlySummary,
  isLinkedMobileReimbursement,
  overlayPendingTransactionsOnSummary,
  projectOfflinePersonalFundsOverview,
} from "./services/offlineEngine";
import { classifyBudgetBlock, getSubcategoryEmoji } from "./utils/categories";
import { getCurrentFinancialMonthString } from "./utils/financialCycle";
import {
  getBaseApiUrl,
  fetchCatalog,
  syncTransactionsWithBackend,
  checkServerStatus,
  createSubcategoryOnTheFly,
  fetchLatestVersion,
  getApkDownloadUrl,
  deleteMobileTransactionDetailed,
  updateMobileTransaction,
  updateMobileTransactionReimbursable,
  fetchMonthlySummary,
  searchMobileTransactions,
  fetchHistoryCache,
  createMobilePersonalFund,
  deleteMobilePersonalFund,
  fetchMobilePersonalFunds,
  syncMobileFundMovements,
  deleteMobileFundMovement,
} from "./services/api";
import { CheckCircle2, Eye, EyeOff, Settings } from "lucide-react";
import { PrivacyProvider, usePrivacyMode } from "./context/PrivacyContext";

const APP_VERSION_NAME = typeof __APP_VERSION__ !== "undefined" ? __APP_VERSION__ : "1.11.4";
const CURRENT_APP_VERSION = { code: 30, name: APP_VERSION_NAME };

function AppContent() {
  const { isPrivacyMode, togglePrivacyMode } = usePrivacyMode();
  const [activeTab, setActiveTab] = useState<ActiveTab>("capture");
  const [catalog, setCatalog] = useState(loadStoredCatalog);
  const [transactions, setTransactions] = useState<MobileTransaction[]>(loadStoredTransactions);
  const [rawSummariesMap, setMonthlySummariesMap] = useState(loadStoredMonthlySummariesMap);
  const [historyCache, setHistoryCache] = useState<HistoricalTransactionItem[]>(loadStoredHistoryCache);
  const [rawFundsOverview, setRawFundsOverview] = useState<PersonalFundsOverviewData | null>(
    loadStoredPersonalFundsCache
  );
  const [fundMovementsQueue, setFundMovementsQueue] = useState<QueuedFundMovement[]>(
    loadStoredFundMovementsQueue
  );
  const [pendingEdits, setPendingEdits] = useState<QueuedTransactionEdit[]>(loadStoredPendingEdits);
  const [quickPresets, setQuickPresets] = useState<QuickPresetItem[]>(loadStoredQuickPresets);
  const [editingItem, setEditingItem] = useState<UnifiedTransactionItem | null>(null);
  const [globalToast, setGlobalToast] = useState<string | null>(null);
  const [isServerOnline, setIsServerOnline] = useState(false);
  const [isPaired, setIsPaired] = useState(true);
  const [isSyncing, setIsSyncing] = useState(false);
  const [availableUpdate, setAvailableUpdate] = useState<MobileVersionInfo | null>(null);
  const [latestApkInfo, setLatestApkInfo] = useState<MobileVersionInfo | null>(null);
  const [otaBannerDismissed, setOtaBannerDismissed] = useState(false);

  const activeCycleMonth = useMemo(
    () => getCurrentFinancialMonthString(catalog.cycle_rules),
    [catalog.cycle_rules]
  );

  const monthlySummariesMap = useMemo(() => {
    const baseCurrent =
      rawSummariesMap[activeCycleMonth] ||
      computeOfflineMonthlySummary(
        activeCycleMonth,
        [],
        catalog.personal_subcategories,
        undefined,
        catalog.cycle_rules
      );
    const enriched: Record<string, typeof baseCurrent> = {
      ...rawSummariesMap,
      [activeCycleMonth]: baseCurrent,
    };
    const result: Record<string, typeof baseCurrent> = {};
    Object.entries(enriched).forEach(([mKey, summary]) => {
      result[mKey] = overlayPendingTransactionsOnSummary(
        summary,
        transactions,
        catalog.personal_subcategories,
        catalog.cycle_rules
      );
    });
    return result;
  }, [rawSummariesMap, transactions, catalog.personal_subcategories, catalog.cycle_rules, activeCycleMonth]);

  const monthlySummary = monthlySummariesMap[activeCycleMonth] || null;
  const projectedFundsOverview = useMemo(
    () =>
      projectOfflinePersonalFundsOverview(
        rawFundsOverview,
        transactions,
        fundMovementsQueue,
        pendingEdits
      ),
    [rawFundsOverview, transactions, fundMovementsQueue, pendingEdits]
  );

  // Modal / Diálogo para configurar la URL del servidor y el token de emparejamiento
  const [showServerConfigModal, setShowServerConfigModal] = useState(false);
  // Modales de Spec 023 (Nómina y Gastos Fijos + Asistente de Configuración Inicial)
  const [showFixedModal, setShowFixedModal] = useState(false);
  const [fixedModalMonth, setFixedModalMonth] = useState<string>("");
  const [fixedModalMonthLabel, setFixedModalMonthLabel] = useState<string>("");
  const [fixedModalInitialTab, setFixedModalInitialTab] = useState<"cycle" | "templates">("cycle");
  const [showOnboardingWizard, setShowOnboardingWizard] = useState(false);
  const [onboardingDismissed, setOnboardingDismissed] = useState(false);
  // Modal de Spec 024 (Pautas Deterministas y Barrido de Cierre de Ciclo)
  const [showGuidelinesModal, setShowGuidelinesModal] = useState(false);
  const [guidelinesModalMonth, setGuidelinesModalMonth] = useState<string>("");
  const [guidelinesModalMonthLabel, setGuidelinesModalMonthLabel] = useState<string>("");
  const lastDataFetchRef = useRef<number>(0);

  const pendingCount =
    transactions.filter((t) => t.status === "PENDING_SYNC").length + pendingEdits.length;
  const syncErrorCount = transactions.filter((t) => t.status === "SYNC_ERROR").length;
  const pendingFundsCount = fundMovementsQueue.filter((m) => m.status === "PENDING_SYNC").length;

  const showToastMessage = useCallback((msg: string) => {
    setGlobalToast(msg);
    setTimeout(() => {
      setGlobalToast((prev) => (prev === msg ? null : prev));
    }, 3200);
  }, []);

  // Sincronizar IDs de presets cuando llega el catálogo actualizado
  useEffect(() => {
    if (catalog.personal_subcategories.length === 0) return;
    setQuickPresets((prev) => {
      let changed = false;
      const next = prev.map((p) => {
        const matched = findMatchingSubcategory(p, catalog.personal_subcategories);
        if (matched && (!p.subcategory_id || p.subcategory_id !== matched.id || p.subcategory_name !== matched.name)) {
          changed = true;
          return { ...p, subcategory_id: matched.id, subcategory_name: matched.name };
        }
        return p;
      });
      if (changed) {
        saveStoredQuickPresets(next);
        return next;
      }
      return prev;
    });
  }, [catalog.personal_subcategories]);

  // Extraer token y servidor de URL si vienen en la query string (?token=... o ?server=...)
  useEffect(() => {
    extractAndSavePairingTokenFromUrl();
    extractAndSaveServerUrlFromUrl();
  }, []);

  // Adaptar variable --vvh a visualViewport para que iOS Safari ajuste modales sobre el teclado virtual
  useEffect(() => {
    const syncVvh = () => {
      if (typeof window !== "undefined" && window.visualViewport && typeof document !== "undefined") {
        document.documentElement.style.setProperty("--vvh", `${window.visualViewport.height}px`);
      }
    };
    if (typeof window !== "undefined" && window.visualViewport) {
      window.visualViewport.addEventListener("resize", syncVvh);
      window.visualViewport.addEventListener("scroll", syncVvh);
      syncVvh();
      return () => {
        window.visualViewport?.removeEventListener("resize", syncVvh);
        window.visualViewport?.removeEventListener("scroll", syncVvh);
      };
    }
  }, []);

  // Carga desacoplada de catálogo, resumen mensual e histórico (solo bajo demanda o arranque)
  const refreshHeavyData = useCallback(async (force = false) => {
    const now = Date.now();
    if (!force && now - lastDataFetchRef.current < 60000) {
      return;
    }
    lastDataFetchRef.current = now;

    try {
      const remoteCatalog = await fetchCatalog();
      if (remoteCatalog) {
        setCatalog(remoteCatalog);
        saveStoredCatalog(remoteCatalog);
      }

      const remoteSummary = await fetchMonthlySummary();
      if (remoteSummary) {
        saveStoredMonthlySummary(remoteSummary);
        setMonthlySummariesMap(upsertStoredMonthlySummary(remoteSummary));
      }

      const remoteFunds = await fetchMobilePersonalFunds();
      if (remoteFunds) {
        setRawFundsOverview(remoteFunds);
        saveStoredPersonalFundsCache(remoteFunds);
      }

      const remoteHistory = await fetchHistoryCache(12);
      if (remoteHistory !== null) {
        setHistoryCache(remoteHistory);
        saveStoredHistoryCache(remoteHistory);

        // Reconciliación bidireccional: purgar transacciones SYNCED eliminadas desde PC/Streamlit
        // y sincronizar el estado compartido (is_reimbursable) actualizado desde PC
        const serverByEventId = new Map<string, HistoricalTransactionItem>();
        remoteHistory.forEach((t) => {
          if (t.mobile_event_id) serverByEventId.set(t.mobile_event_id, t);
        });
        const serverDates = remoteHistory.map((t) => t.date).filter(Boolean).sort();
        const minServerDate = serverDates.length > 0 ? serverDates[0] : null;

        setTransactions((prev) => {
          let changed = false;
          const reconciled: MobileTransaction[] = [];
          for (const t of prev) {
            if (t.status !== "SYNCED") {
              reconciled.push(t);
              continue;
            }
            if (minServerDate && t.date >= minServerDate && !serverByEventId.has(t.event_id)) {
              changed = true;
              continue;
            }
            const srv = serverByEventId.get(t.event_id);
            if (
              srv &&
              (Boolean(t.is_reimbursable) !== Boolean(srv.is_reimbursable) ||
                t.amount !== srv.amount ||
                t.description !== srv.description ||
                t.date !== srv.date ||
                t.subcategory_id !== srv.subcategory_id ||
                JSON.stringify(t.tags || []) !== JSON.stringify(srv.tags || []))
            ) {
              changed = true;
              reconciled.push({
                ...t,
                date: srv.date,
                amount: srv.amount,
                description: srv.description,
                subcategory_id: srv.subcategory_id,
                subcategory_name: srv.subcategory_name,
                is_reimbursable: Boolean(srv.is_reimbursable),
                tags: srv.tags || [],
              });
            } else {
              reconciled.push(t);
            }
          }
          if (changed) {
            saveStoredTransactions(reconciled);
            return reconciled;
          }
          return prev;
        });
      }
    } catch (e) {
      console.warn("Fallo en sincronización secundaria de datos móviles:", e);
    }
  }, []);

  // Comprobar conectividad y estado básico de salud de forma ligera
  const checkConnectivity = useCallback(async (): Promise<boolean> => {
    // Pausar sondeo si la pestaña móvil está en segundo plano para ahorrar batería y red
    if (typeof document !== "undefined" && document.visibilityState !== "visible") {
      return isServerOnline;
    }

    try {
      const wasOnline = isServerOnline;
      const status = await checkServerStatus();
      setIsServerOnline(status.isOnline);
      setIsPaired(status.isPaired);

      if (status.isOnline && status.isPaired) {
        if (!wasOnline || lastDataFetchRef.current === 0) {
          refreshHeavyData(true);
        }

        // Comprobar disponibilidad de APK en el servidor (solo Android)
        if (!isIOSDevice()) {
          const versionInfo = await fetchLatestVersion();
          if (versionInfo && versionInfo.apk_available) {
            setLatestApkInfo(versionInfo);
            // El banner superior OTA solo se muestra en la APK nativa instalada cuando hay una versión superior
            if (Capacitor.isNativePlatform() && versionInfo.version_code > CURRENT_APP_VERSION.code) {
              setAvailableUpdate(versionInfo);
            } else {
              setAvailableUpdate(null);
            }
          } else {
            setLatestApkInfo(null);
            setAvailableUpdate(null);
          }
        } else {
          setLatestApkInfo(null);
          setAvailableUpdate(null);
        }
      }
      return status.isOnline;
    } catch {
      setIsServerOnline(false);
      return false;
    }
  }, [isServerOnline, refreshHeavyData]);

  // Función de sincronización con el backend (orden estricto FIFO: borrados -> txs -> ediciones -> huchas)
  const handleTriggerSync = useCallback(async () => {
    const pending = transactions.filter((t) => t.status === "PENDING_SYNC");
    const pendingDeletes = loadStoredPendingDeletes();
    const queuedEdits = loadStoredPendingEdits();
    const pendingFunds = fundMovementsQueue.filter((m) => m.status === "PENDING_SYNC");
    const pendingFundDeletes = loadStoredPendingFundDeletes();
    if (
      (pending.length === 0 &&
        pendingDeletes.length === 0 &&
        queuedEdits.length === 0 &&
        pendingFunds.length === 0 &&
        pendingFundDeletes.length === 0) ||
      isSyncing
    ) {
      return;
    }

    setIsSyncing(true);
    try {
      // 1. Procesar borrados pendientes de transacciones y huchas
      if (pendingDeletes.length > 0) {
        for (const delId of pendingDeletes) {
          try {
            const delRes = await deleteMobileTransactionDetailed(delId);
            if (delRes.ok || delRes.blocked) {
              removePendingDelete(delId);
            }
          } catch {
            // Reintento en el siguiente ciclo
          }
        }
      }

      if (pendingFundDeletes.length > 0) {
        for (const delFundId of pendingFundDeletes) {
          try {
            const resDel = await deleteMobileFundMovement(delFundId);
            if (resDel.ok) {
              removePendingFundDelete(delFundId);
            }
          } catch {
            // Reintento en el siguiente ciclo
          }
        }
      }

      // 2. Ingestar transacciones nuevas en cola (antes que las retiradas/traspasos de huchas)
      if (pending.length > 0) {
        const result = await syncTransactionsWithBackend(pending);
        if (result && result.success) {
          setTransactions((prev) => {
            const updated = prev.map((t) =>
              t.status === "PENDING_SYNC" ? { ...t, status: "SYNCED" as const } : t
            );
            saveStoredTransactions(updated);
            return updated;
          });
          setIsServerOnline(true);
          setIsPaired(true);
        } else if (result && result.isUnauthorized) {
          setIsPaired(false);
          setShowServerConfigModal(true);
          return;
        } else if (result && result.isValidationError) {
          // Mitigación de Cola Envenenada (HTTP 422): evitar reintentos infinitos
          setTransactions((prev) => {
            const updated = prev.map((t) =>
              t.status === "PENDING_SYNC" ? { ...t, status: "SYNC_ERROR" as const } : t
            );
            saveStoredTransactions(updated);
            return updated;
          });
        } else {
          setIsServerOnline(false);
          return;
        }
      }

      // 2b. Procesar cola de ediciones pendientes (PENDING_EDITS)
      if (queuedEdits.length > 0) {
        for (const editItem of queuedEdits) {
          const editRes = await updateMobileTransaction(editItem.identifier, {
            date: editItem.date,
            amount: editItem.amount,
            description: editItem.description,
            subcategory_id: editItem.subcategory_id,
            subcategory_name: editItem.subcategory_name,
            type: editItem.type,
            is_reimbursable: editItem.is_reimbursable,
            tags: editItem.tags,
            receipt_base64: editItem.receipt_base64 ?? undefined,
            remove_receipt: editItem.remove_receipt,
          });
          if (editRes.ok || editRes.isValidationError) {
            const nextEdits = removePendingEdit(editItem.identifier);
            setPendingEdits(nextEdits);
            if (editRes.isValidationError && editRes.errorMessage && typeof window !== "undefined") {
              window.alert(`Edición offline rechazada por el servidor: ${editRes.errorMessage}`);
            }
          } else if (editRes.isUnauthorized) {
            setIsPaired(false);
            setShowServerConfigModal(true);
            return;
          } else if (editRes.isNetworkError) {
            setIsServerOnline(false);
            return;
          }
        }
      }

      // 3. Procesar cola FIFO de movimientos de huchas
      if (pendingFunds.length > 0) {
        const fundSync = await syncMobileFundMovements(pendingFunds);
        if (fundSync.response) {
          const resMap = new Map(fundSync.response.results.map((r) => [r.event_id, r]));
          setFundMovementsQueue((prev) => {
            const next = prev
              .map((item) => {
                const outcome = resMap.get(item.event_id);
                if (!outcome) return item;
                if (outcome.status === "ERROR") {
                  return {
                    ...item,
                    status: "SYNC_ERROR" as const,
                    error_message: outcome.message,
                  };
                }
                return null; // SYNCED / DUPLICATE -> pasa al historial SSOT del servidor
              })
              .filter((item): item is QueuedFundMovement => item !== null);
            saveStoredFundMovementsQueue(next);
            return next;
          });
          setIsServerOnline(true);
          setIsPaired(true);
        } else if (fundSync.isUnauthorized) {
          setIsPaired(false);
          setShowServerConfigModal(true);
          return;
        } else if (fundSync.isValidationError) {
          setFundMovementsQueue((prev) => {
            const next = prev.map((m) =>
              m.status === "PENDING_SYNC"
                ? { ...m, status: "SYNC_ERROR" as const, error_message: "Error de validación (HTTP 400/422)." }
                : m
            );
            saveStoredFundMovementsQueue(next);
            return next;
          });
        } else {
          setIsServerOnline(false);
          return;
        }
      }

      // 4. Refrescar estado SSOT completo tras sincronizar
      await refreshHeavyData(true);
    } catch {
      setIsServerOnline(false);
    } finally {
      setIsSyncing(false);
    }
  }, [transactions, fundMovementsQueue, isSyncing, refreshHeavyData]);

  // Sondeo adaptativo cada 60s con pausa en segundo plano y reconexión inmediata al volver Wi-Fi
  useEffect(() => {
    checkConnectivity();

    const interval = setInterval(() => {
      checkConnectivity();
    }, 60000);

    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        checkConnectivity();
      }
    };
    const handleOnline = () => {
      checkConnectivity();
    };
    const handleOffline = () => {
      setIsServerOnline(false);
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    return () => {
      clearInterval(interval);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [checkConnectivity]);

  // Refrescar datos pesados al cambiar de pestaña si están obsoletos
  useEffect(() => {
    if (
      (activeTab === "summary" || activeTab === "history" || activeTab === "search" || activeTab === "funds") &&
      isServerOnline &&
      isPaired
    ) {
      refreshHeavyData();
    }
  }, [activeTab, isServerOnline, isPaired, refreshHeavyData]);

  // Autodisparo no bloqueante del Asistente Inicial solo cuando el perfil personal está completamente vacío
  useEffect(() => {
    if (
      isServerOnline &&
      isPaired &&
      !onboardingDismissed &&
      !showOnboardingWizard &&
      !showServerConfigModal &&
      monthlySummary?.is_onboarding_pending === true
    ) {
      setShowOnboardingWizard(true);
    }
  }, [
    isServerOnline,
    isPaired,
    onboardingDismissed,
    showOnboardingWizard,
    showServerConfigModal,
    monthlySummary?.is_onboarding_pending,
  ]);

  const handleOpenFixedCommitments = useCallback(
    (monthStr?: string, monthLabel?: string, tab: "cycle" | "templates" = "cycle") => {
      const targetMonth = monthStr || activeCycleMonth;
      setFixedModalMonth(targetMonth);
      setFixedModalMonthLabel(monthLabel || targetMonth);
      setFixedModalInitialTab(tab);
      setShowFixedModal(true);
    },
    [activeCycleMonth]
  );

  const handleRefreshAfterFixedOrOnboarding = useCallback(
    async (toastMsg: string, closeWizard = false) => {
      if (closeWizard) {
        setShowOnboardingWizard(false);
        setOnboardingDismissed(true);
      }
      showToastMessage(toastMsg);
      try {
        const remoteCat = await fetchCatalog();
        if (remoteCat) {
          setCatalog(remoteCat);
          saveStoredCatalog(remoteCat);
        }
        const targetM = fixedModalMonth || activeCycleMonth;
        const freshSummary = await fetchMonthlySummary(targetM);
        if (freshSummary) {
          saveStoredMonthlySummary(freshSummary);
          setMonthlySummariesMap(upsertStoredMonthlySummary(freshSummary));
        }
      } catch {
        // Revalidación silenciosa; refreshHeavyData completa el refresco
      }
      await refreshHeavyData(true);
    },
    [activeCycleMonth, fixedModalMonth, refreshHeavyData, showToastMessage]
  );

  const handleOpenGuidelines = useCallback(
    (monthStr?: string, monthLabel?: string) => {
      const targetMonth = monthStr || activeCycleMonth;
      setGuidelinesModalMonth(targetMonth);
      setGuidelinesModalMonthLabel(monthLabel || "");
      setShowGuidelinesModal(true);
    },
    [activeCycleMonth]
  );

  const handleRefreshAfterGuidelines = useCallback(
    async (toastMsg: string) => {
      showToastMessage(toastMsg);
      try {
        const targetM = guidelinesModalMonth || activeCycleMonth;
        const freshSummary = await fetchMonthlySummary(targetM);
        if (freshSummary) {
          if (targetM === activeCycleMonth) {
            saveStoredMonthlySummary(freshSummary);
          }
          setMonthlySummariesMap(upsertStoredMonthlySummary(freshSummary));
        }
      } catch {
        // Revalidación silenciosa; refreshHeavyData completa el refresco
      }
      await refreshHeavyData(true);
    },
    [activeCycleMonth, guidelinesModalMonth, refreshHeavyData, showToastMessage]
  );

  // Auto-sync al detectar servidor online si hay pendientes y estamos emparejados
  useEffect(() => {
    if (isServerOnline && isPaired && (pendingCount > 0 || pendingFundsCount > 0) && !isSyncing) {
      handleTriggerSync();
    }
  }, [isServerOnline, isPaired, pendingCount, pendingFundsCount, isSyncing, handleTriggerSync]);

  const handleSaveExpense = (newTx: MobileTransaction) => {
    setTransactions((prev) => {
      const updated = [newTx, ...prev];
      saveStoredTransactions(updated);
      return updated;
    });

    // Intentar sincronizar inmediatamente si estamos conectados y emparejados
    if (isServerOnline && isPaired) {
      setTimeout(() => {
        handleTriggerSync();
      }, 300);
    }
  };

  const purgeTransactionFromLocalCaches = useCallback(
    (deletedTx: MobileTransaction) => {
      const targetEvt = deletedTx.event_id;
      const targetNumericId = /^\d+$/.test(targetEvt) ? Number(targetEvt) : null;
      const isDeletedReimb = isLinkedMobileReimbursement(deletedTx);
      const deletedAmt = Math.round((Number(deletedTx.amount) || 0) * 100) / 100;

      // 1. Purgar de historyCache (usado por Buscar, Historial Unificado y Selector de Reembolsos)
      setHistoryCache((prev) => {
        let changed = false;
        const next: HistoricalTransactionItem[] = [];
        for (const item of prev) {
          if (
            (item.mobile_event_id && item.mobile_event_id === targetEvt) ||
            (targetNumericId !== null && item.id === targetNumericId)
          ) {
            changed = true;
            continue;
          }
          if (
            isDeletedReimb &&
            ((deletedTx.reimburses_transaction_id && item.id === deletedTx.reimburses_transaction_id) ||
              (deletedTx.reimburses_mobile_event_id && item.mobile_event_id === deletedTx.reimburses_mobile_event_id))
          ) {
            const nextReimb = Math.round(Math.max(0, (Number(item.reimbursed_amount) || 0) - deletedAmt) * 100) / 100;
            const gross = Math.round((Number(item.amount) || 0) * 100) / 100;
            changed = true;
            next.push({
              ...item,
              reimbursed_amount: nextReimb,
              net_amount: Math.round(Math.max(0, gross - nextReimb) * 100) / 100,
            });
            continue;
          }
          next.push(item);
        }
        if (changed) {
          saveStoredHistoryCache(next);
          return next;
        }
        return prev;
      });

      // 2. Purgar de rawSummariesMap (usado por Calendario y Mi Mes) y recalcular totales en caché
      setMonthlySummariesMap((prevMap) => {
        let mapChanged = false;
        const nextMap = { ...prevMap };
        const subcatMap = new Map(catalog.personal_subcategories.map((s) => [s.id, s]));

        Object.entries(prevMap).forEach(([mKey, summary]) => {
          if (!summary || !Array.isArray(summary.transactions)) return;
          const hadDeleted = summary.transactions.some(
            (t) => t.mobile_event_id === targetEvt || (targetNumericId !== null && t.id === targetNumericId)
          );
          const hasReimbParent =
            isDeletedReimb &&
            summary.transactions.some(
              (t) =>
                (deletedTx.reimburses_transaction_id && t.id === deletedTx.reimburses_transaction_id) ||
                (deletedTx.reimburses_mobile_event_id && t.mobile_event_id === deletedTx.reimburses_mobile_event_id)
            );
          if (!hadDeleted && !hasReimbParent) return;

          mapChanged = true;
          let incomeDelta = 0;
          let spentDelta = 0;
          let needsDelta = 0;
          let wantsDelta = 0;
          let savingsDelta = 0;
          const subcatDelta: Record<number, number> = {};

          const applyBlockDelta = (subId: number, delta: number) => {
            if (!delta) return;
            spentDelta = Math.round((spentDelta + delta) * 100) / 100;
            const block = classifyBudgetBlock(subcatMap.get(subId));
            if (block === "NEEDS") needsDelta = Math.round((needsDelta + delta) * 100) / 100;
            else if (block === "SAVINGS") savingsDelta = Math.round((savingsDelta + delta) * 100) / 100;
            else wantsDelta = Math.round((wantsDelta + delta) * 100) / 100;
            subcatDelta[subId] = Math.round(((subcatDelta[subId] || 0) + delta) * 100) / 100;
          };

          const filteredTxs: HistoricalTransactionItem[] = [];
          for (const item of summary.transactions) {
            if (item.mobile_event_id === targetEvt || (targetNumericId !== null && item.id === targetNumericId)) {
              if (!isDeletedReimb) {
                const effAmt =
                  typeof item.net_amount === "number"
                    ? item.net_amount
                    : Math.max(0, (Number(item.amount) || 0) - (Number(item.reimbursed_amount) || 0));
                if (item.type === "INCOME") {
                  incomeDelta = Math.round((incomeDelta - (Number(item.amount) || 0)) * 100) / 100;
                } else {
                  applyBlockDelta(item.subcategory_id, -effAmt);
                }
              }
              continue;
            }
            if (
              isDeletedReimb &&
              ((deletedTx.reimburses_transaction_id && item.id === deletedTx.reimburses_transaction_id) ||
                (deletedTx.reimburses_mobile_event_id && item.mobile_event_id === deletedTx.reimburses_mobile_event_id))
            ) {
              const prevReimb = Number(item.reimbursed_amount) || 0;
              const nextReimb = Math.round(Math.max(0, prevReimb - deletedAmt) * 100) / 100;
              const restored = Math.round((prevReimb - nextReimb) * 100) / 100;
              const gross = Math.round((Number(item.amount) || 0) * 100) / 100;
              applyBlockDelta(item.subcategory_id, restored);
              filteredTxs.push({
                ...item,
                reimbursed_amount: nextReimb,
                net_amount: Math.round(Math.max(0, gross - nextReimb) * 100) / 100,
              });
              continue;
            }
            filteredTxs.push(item);
          }

          const nextIncome = Math.round(Math.max(0, summary.total_income + incomeDelta) * 100) / 100;
          const nextSpent = Math.round(Math.max(0, summary.total_spent + spentDelta) * 100) / 100;
          const nextNeedsBudget = incomeDelta !== 0 ? Math.round(nextIncome * 50) / 100 : summary.needs.budget;
          const nextWantsBudget = incomeDelta !== 0 ? Math.round(nextIncome * 30) / 100 : summary.wants.budget;
          const nextSavingsBudget = incomeDelta !== 0 ? Math.round(nextIncome * 20) / 100 : summary.savings.budget;
          const nextNeedsSpent = Math.round(Math.max(0, summary.needs.spent + needsDelta) * 100) / 100;
          const nextWantsSpent = Math.round(Math.max(0, summary.wants.spent + wantsDelta) * 100) / 100;
          const nextSavingsSpent = Math.round(Math.max(0, summary.savings.spent + savingsDelta) * 100) / 100;
          const calcPct = (s: number, b: number) => (b > 0 ? Math.round((s / b) * 1000) / 10 : s > 0 ? 100 : 0);

          const updatedSummary = {
            ...summary,
            total_income: nextIncome,
            total_spent: nextSpent,
            remaining_budget: Math.round((nextIncome - nextSpent) * 100) / 100,
            needs: {
              ...summary.needs,
              spent: nextNeedsSpent,
              budget: nextNeedsBudget,
              remaining: Math.round((nextNeedsBudget - nextNeedsSpent) * 100) / 100,
              progress_percentage: calcPct(nextNeedsSpent, nextNeedsBudget),
            },
            wants: {
              ...summary.wants,
              spent: nextWantsSpent,
              budget: nextWantsBudget,
              remaining: Math.round((nextWantsBudget - nextWantsSpent) * 100) / 100,
              progress_percentage: calcPct(nextWantsSpent, nextWantsBudget),
            },
            savings: {
              ...summary.savings,
              spent: nextSavingsSpent,
              budget: nextSavingsBudget,
              remaining: Math.round((nextSavingsBudget - nextSavingsSpent) * 100) / 100,
              progress_percentage: calcPct(nextSavingsSpent, nextSavingsBudget),
            },
            subcategories: (summary.subcategories || []).map((sc) => ({
              ...sc,
              spent: Math.round(Math.max(0, sc.spent + (subcatDelta[sc.subcategory_id] || 0)) * 100) / 100,
            })),
            transactions: filteredTxs,
          };

          nextMap[mKey] = updatedSummary;
          upsertStoredMonthlySummary(updatedSummary);
          if (mKey === activeCycleMonth) {
            saveStoredMonthlySummary(updatedSummary);
          }
        });

        return mapChanged ? nextMap : prevMap;
      });
    },
    [catalog.personal_subcategories, activeCycleMonth]
  );

  const handleDeleteTransaction = async (tx: MobileTransaction) => {
    // Buscar la versión actual en memoria (puede haber pasado a SYNCED antes de pulsar Deshacer)
    const liveTx = transactions.find((t) => t.event_id === tx.event_id) || tx;

    // Salvaguarda local (Opción A): bloquear borrado si tiene reembolsos vinculados
    const hasLocalReimb = transactions.some(
      (r) =>
        r.status !== "SYNC_ERROR" &&
        isLinkedMobileReimbursement(r) &&
        r.reimburses_mobile_event_id === liveTx.event_id
    );
    const cachedMatch = historyCache.find((h) => h.mobile_event_id === liveTx.event_id);
    if (hasLocalReimb || Number(cachedMatch?.reimbursed_amount || 0) > 0) {
      if (typeof window !== "undefined") {
        window.alert(
          "No se puede eliminar este gasto porque tiene reembolsos Bizum vinculados. Elimina primero los reembolsos asociados."
        );
      }
      return;
    }

    // 1. Si ya estaba sincronizado y estamos online, validar/ejecutar primero en servidor
    if (liveTx.status === "SYNCED" && isServerOnline && isPaired) {
      try {
        const delRes = await deleteMobileTransactionDetailed(liveTx.event_id);
        if (delRes.blocked) {
          if (typeof window !== "undefined") {
            window.alert(delRes.errorMessage || "No se puede eliminar este gasto porque tiene reembolsos vinculados.");
          }
          await refreshHeavyData(true);
          return;
        }
        if (!delRes.ok) {
          addPendingDelete(liveTx.event_id);
        }
      } catch {
        addPendingDelete(liveTx.event_id);
      }
    } else if (liveTx.status === "SYNCED") {
      addPendingDelete(liveTx.event_id);
    }

    // 2. Purgar inmediatamente de transactions, historyCache y rawSummariesMap (0 registros fantasma)
    setTransactions((prev) => {
      const updated = prev.filter((t) => t.event_id !== liveTx.event_id);
      saveStoredTransactions(updated);
      return updated;
    });
    purgeTransactionFromLocalCaches(liveTx);

    // 3. Reconciliar SSOT con el servidor si estamos online
    if (liveTx.status === "SYNCED" && isServerOnline && isPaired) {
      await refreshHeavyData(true);
    }
  };

  const handleToggleTransactionReimbursable = async (
    tx: MobileTransaction,
    nextValue: boolean
  ) => {
    const liveTx = transactions.find((t) => t.event_id === tx.event_id) || tx;

    if (liveTx.status === "PENDING_SYNC") {
      setTransactions((prev) => {
        const updated = prev.map((t) =>
          t.event_id === liveTx.event_id ? { ...t, is_reimbursable: nextValue } : t
        );
        saveStoredTransactions(updated);
        return updated;
      });
      return;
    }

    if (!isServerOnline || !isPaired) {
      if (typeof window !== "undefined") {
        window.alert("Necesitas conexión con el servidor para cambiar el estado compartido de un gasto ya sincronizado.");
      }
      return;
    }

    const res = await updateMobileTransactionReimbursable(liveTx.event_id, nextValue);
    if (!res.ok) {
      if (typeof window !== "undefined") {
        window.alert(res.errorMessage || "No se pudo actualizar el estado compartido del gasto.");
      }
      return;
    }

    // Actualizar optimistamente en transactions y historyCache y refrescar SSOT
    setTransactions((prev) => {
      const updated = prev.map((t) =>
        t.event_id === liveTx.event_id ? { ...t, is_reimbursable: nextValue } : t
      );
      saveStoredTransactions(updated);
      return updated;
    });
    setHistoryCache((prev) => {
      const updated = prev.map((h) =>
        h.mobile_event_id === liveTx.event_id ? { ...h, is_reimbursable: nextValue } : h
      );
      saveStoredHistoryCache(updated);
      return updated;
    });
    await refreshHeavyData(true);
  };

  const handleDeleteUnifiedTransaction = async (item: UnifiedTransactionItem) => {
    if (item.rawLocal) {
      await handleDeleteTransaction(item.rawLocal);
      return;
    }
    const synthetic: MobileTransaction = {
      event_id: item.identifier,
      scope: "PERSONAL",
      type: item.type,
      amount: item.amount,
      description: item.description,
      date: item.date,
      subcategory_id: item.subcategory_id,
      subcategory_name: item.subcategory_name,
      created_at_utc: new Date().toISOString(),
      status: item.status,
      is_reimbursable: item.is_reimbursable,
      reimburses_transaction_id: item.reimburses_transaction_id ?? null,
      reimburses_mobile_event_id: item.reimburses_mobile_event_id ?? null,
      tags: item.tags || [],
    };
    await handleDeleteTransaction(synthetic);
  };

  const handleToggleUnifiedReimbursable = async (
    item: UnifiedTransactionItem,
    nextValue: boolean
  ) => {
    if (item.rawLocal) {
      await handleToggleTransactionReimbursable(item.rawLocal, nextValue);
      return;
    }
    if (!isServerOnline || !isPaired) {
      if (typeof window !== "undefined") {
        window.alert("Necesitas conexión con el servidor para cambiar el estado compartido de este movimiento.");
      }
      return;
    }
    const res = await updateMobileTransactionReimbursable(item.identifier, nextValue);
    if (!res.ok) {
      if (typeof window !== "undefined") {
        window.alert(res.errorMessage || "No se pudo actualizar el estado compartido del gasto.");
      }
      return;
    }
    setHistoryCache((prev) => {
      const updated = prev.map((h) =>
        (item.serverId && h.id === item.serverId) || (item.mobileEventId && h.mobile_event_id === item.mobileEventId)
          ? { ...h, is_reimbursable: nextValue }
          : h
      );
      saveStoredHistoryCache(updated);
      return updated;
    });
    await refreshHeavyData(true);
  };

  const handleSaveEditTransaction = async (
    item: UnifiedTransactionItem,
    values: EditTransactionFormValues
  ): Promise<{ ok: boolean; errorMessage?: string }> => {
    // 1. Movimiento aún pendiente en cola local: mutar directamente en localStorage
    if (item.status === "PENDING_SYNC" && item.mobileEventId) {
      setTransactions((prev) => {
        const updated = prev.map((t) =>
          t.event_id === item.mobileEventId
            ? {
                ...t,
                date: values.date,
                amount: values.amount,
                description: values.description,
                subcategory_id: values.subcategory_id,
                subcategory_name: values.subcategory_name,
                type: values.type,
                is_reimbursable: values.is_reimbursable,
                tags: values.tags,
                receipt_base64: values.remove_receipt
                  ? null
                  : values.receipt_base64 !== undefined
                  ? values.receipt_base64
                  : t.receipt_base64,
              }
            : t
        );
        saveStoredTransactions(updated);
        return updated;
      });
      showToastMessage("✏️ Movimiento pendiente actualizado");
      return { ok: true };
    }

    const applyOptimisticSyncedEdit = (srvItem?: HistoricalTransactionItem) => {
      const nextDate = srvItem?.date ?? values.date;
      const nextAmount = srvItem?.amount ?? values.amount;
      const nextDesc = srvItem?.description ?? values.description;
      const nextSubId = srvItem?.subcategory_id ?? values.subcategory_id;
      const nextSubName = srvItem?.subcategory_name ?? values.subcategory_name;
      const nextType = srvItem?.type ?? values.type;
      const nextReimbFlag = srvItem?.is_reimbursable ?? values.is_reimbursable;
      const nextTags = srvItem?.tags ?? values.tags;
      const nextReceiptFn =
        srvItem !== undefined
          ? srvItem.receipt_filename
          : values.remove_receipt
          ? null
          : item.receipt_filename;

      setTransactions((prev) => {
        let changed = false;
        const updated = prev.map((t) => {
          if (item.mobileEventId && t.event_id === item.mobileEventId) {
            changed = true;
            return {
              ...t,
              date: nextDate,
              amount: nextAmount,
              description: nextDesc,
              subcategory_id: nextSubId,
              subcategory_name: nextSubName,
              type: nextType,
              is_reimbursable: nextReimbFlag,
              tags: nextTags,
              receipt_filename: nextReceiptFn ?? undefined,
              receipt_base64: values.remove_receipt
                ? null
                : values.receipt_base64 !== undefined
                ? values.receipt_base64
                : t.receipt_base64,
            };
          }
          return t;
        });
        if (changed) saveStoredTransactions(updated);
        return changed ? updated : prev;
      });

      setHistoryCache((prev) => {
        let changed = false;
        const updated = prev.map((h) => {
          const matches =
            (item.serverId && h.id === item.serverId) ||
            (item.mobileEventId && h.mobile_event_id === item.mobileEventId);
          if (!matches) return h;
          changed = true;
          const reimbAmt = Number(h.reimbursed_amount || 0);
          return {
            ...h,
            date: nextDate,
            amount: nextAmount,
            description: nextDesc,
            subcategory_id: nextSubId,
            subcategory_name: nextSubName,
            type: nextType,
            is_reimbursable: nextReimbFlag,
            tags: nextTags,
            receipt_filename: nextReceiptFn,
            receipt_url: values.remove_receipt ? null : srvItem?.receipt_url ?? h.receipt_url,
            net_amount:
              srvItem?.net_amount !== undefined
                ? srvItem.net_amount
                : Math.round(Math.max(0, nextAmount - reimbAmt) * 100) / 100,
          };
        });
        if (changed) saveStoredHistoryCache(updated);
        return changed ? updated : prev;
      });
    };

    // 2. Movimiento sincronizado: intentar PUT inmediato si estamos online
    if (isServerOnline && isPaired) {
      const res = await updateMobileTransaction(item.identifier, {
        date: values.date,
        amount: values.amount,
        description: values.description,
        subcategory_id: values.subcategory_id,
        subcategory_name: values.subcategory_name,
        type: values.type,
        is_reimbursable: values.is_reimbursable,
        tags: values.tags,
        receipt_base64: values.receipt_base64 ?? undefined,
        remove_receipt: values.remove_receipt,
      });

      if (res.ok) {
        const nextEdits = removePendingEdit(item.identifier);
        setPendingEdits(nextEdits);
        applyOptimisticSyncedEdit(res.item);
        await refreshHeavyData(true);
        showToastMessage("✏️ Movimiento actualizado");
        return { ok: true };
      }

      if (res.isUnauthorized) {
        setIsPaired(false);
        setShowServerConfigModal(true);
        return { ok: false, errorMessage: res.errorMessage };
      }

      if (res.isValidationError) {
        return { ok: false, errorMessage: res.errorMessage };
      }
      // Error de red: caer a cola offline PENDING_EDITS
    }

    // 3. Modo Offline: encolar en PENDING_EDITS (LWW) y proyectar optimistamente
    const queued: QueuedTransactionEdit = {
      identifier: item.identifier,
      server_id: item.serverId ?? null,
      mobile_event_id: item.mobileEventId ?? null,
      date: values.date,
      amount: values.amount,
      description: values.description,
      subcategory_id: values.subcategory_id,
      subcategory_name: values.subcategory_name,
      type: values.type,
      is_reimbursable: values.is_reimbursable,
      tags: values.tags,
      receipt_base64: values.receipt_base64 ?? undefined,
      remove_receipt: values.remove_receipt,
      updated_at_utc: new Date().toISOString(),
    };
    const nextEdits = upsertPendingEdit(queued);
    setPendingEdits(nextEdits);
    applyOptimisticSyncedEdit();
    showToastMessage("✏️ Edición guardada offline (se sincronizará al conectar)");
    return { ok: true };
  };

  const handleCreatePresetFromTransaction = (item: UnifiedTransactionItem) => {
    const emoji = getSubcategoryEmoji(item.subcategory_name);
    const res = addQuickPresetFromTransaction({
      name: item.description || item.subcategory_name,
      emoji,
      amount: item.amount,
      subcategory_id: item.subcategory_id,
      subcategory_name: item.subcategory_name,
      concept: item.description || item.subcategory_name,
    });
    setQuickPresets(res.presets);
    if (res.added) {
      showToastMessage(`⚡ "${res.preset.name}" añadido a tus Atajos 1-Tap`);
    } else {
      showToastMessage(`⚡ "${res.preset.name}" ya está en tus Atajos 1-Tap`);
    }
  };

  const handleUpdateQuickPresets = (updated: QuickPresetItem[]) => {
    setQuickPresets(updated);
    saveStoredQuickPresets(updated);
  };

  const handleExportJson = () => {
    exportTransactionsToJsonFile(transactions, fundMovementsQueue);
  };

  const handleQueueFundMovement = (
    payload: Omit<QueuedFundMovement, "event_id" | "created_at_utc" | "status">
  ) => {
    const newId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `pf_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;

    const queued: QueuedFundMovement = {
      ...payload,
      event_id: newId,
      created_at_utc: new Date().toISOString(),
      status: "PENDING_SYNC",
    };

    setFundMovementsQueue((prev) => {
      const updated = [...prev, queued];
      saveStoredFundMovementsQueue(updated);
      return updated;
    });

    if (isServerOnline && isPaired) {
      setTimeout(() => {
        handleTriggerSync();
      }, 250);
    }
  };

  const handleDismissFundQueueItem = (eventId: string) => {
    setFundMovementsQueue((prev) => {
      const updated = prev.filter((m) => m.event_id !== eventId);
      saveStoredFundMovementsQueue(updated);
      return updated;
    });
  };

  const handleCreatePersonalFund = async (payload: {
    name: string;
    block: "SAVINGS" | "WANTS" | "NEEDS";
    target_amount?: number | null;
  }): Promise<{ ok: boolean; errorMessage?: string }> => {
    const res = await createMobilePersonalFund(payload);
    if (!res.ok) {
      return { ok: false, errorMessage: res.errorMessage };
    }
    await refreshHeavyData(true);
    showToastMessage(`Hucha '${payload.name.trim()}' creada`);
    return { ok: true };
  };

  const handleDeletePersonalFund = async (
    subcategoryId: number
  ): Promise<{ ok: boolean; message?: string; errorMessage?: string }> => {
    if (pendingCount > 0 && syncErrorCount === 0) {
      await handleTriggerSync();
    }
    const res = await deleteMobilePersonalFund(subcategoryId);
    if (!res.ok) {
      return { ok: false, errorMessage: res.errorMessage };
    }
    await refreshHeavyData(true);
    showToastMessage(res.message || "Hucha eliminada");
    return { ok: true, message: res.message };
  };

  const handleDeleteServerFundMovement = async (mov: PersonalFundMovementItem) => {
    if (isServerOnline && isPaired) {
      const res = await deleteMobileFundMovement(mov.id);
      if (res.ok) {
        await refreshHeavyData(true);
      } else if (res.errorMessage && typeof window !== "undefined") {
        window.alert(res.errorMessage);
      }
      return;
    }

    addPendingFundDelete(mov.id);
    if (rawFundsOverview) {
      const updatedOverview: PersonalFundsOverviewData = {
        ...rawFundsOverview,
        movements: rawFundsOverview.movements.filter((m) => m.id !== mov.id),
      };
      setRawFundsOverview(updatedOverview);
      saveStoredPersonalFundsCache(updatedOverview);
    }
  };

  const handleSearchServer = useCallback(
    async (query: string): Promise<HistoricalTransactionItem[]> => {
      if (!isServerOnline || !isPaired) return [];
      const res = await searchMobileTransactions(query, 50);
      return res?.items || [];
    },
    [isServerOnline, isPaired]
  );

  const handleCreateSubcategory = async (
    name: string,
    categoryName: string
  ): Promise<SubcategoryItem | null> => {
    // Si estamos en línea y emparejados, crearla en el backend
    if (isServerOnline && isPaired) {
      const remote = await createSubcategoryOnTheFly(name, categoryName);
      if (remote) {
        const updatedCat = addSubcategoryToStoredCatalog(remote);
        setCatalog(updatedCat);
        return remote;
      }
    }

    // Si estamos offline o falló la conexión, crear con ID temporal negativo y tipo correcto
    const isIncome = isIncomeSubcategory({ category_name: categoryName });
    const tempSubcat: SubcategoryItem = {
      id: -Date.now(),
      name,
      category_id: isIncome ? 1 : categoryName.includes("50%") ? 2 : categoryName.includes("20%") ? 4 : 3,
      category_name: categoryName,
      category_type: isIncome ? "income" : "expense",
      is_frequent: true,
    };
    const updatedCat = addSubcategoryToStoredCatalog(tempSubcat);
    setCatalog(updatedCat);
    return tempSubcat;
  };

  const handleSaveServerConfig = (newServerUrl: string, newPairingToken: string) => {
    if (newServerUrl) {
      saveStoredServerUrl(newServerUrl);
    } else {
      clearStoredServerUrl();
    }
    if (newPairingToken) {
      saveStoredPairingToken(newPairingToken);
    } else {
      clearStoredPairingToken();
    }
    lastDataFetchRef.current = 0;
    checkConnectivity();
    refreshHeavyData(true);
  };

  const handleOpenOtaDownload = async () => {
    const url = getApkDownloadUrl();
    if (Capacitor.isNativePlatform()) {
      try {
        await Browser.open({ url });
        return;
      } catch (err) {
        console.warn("Fallo al abrir descarga OTA con Browser plugin, usando window.open:", err);
      }
    }
    window.open(url, "_blank");
  };

  return (
    <div className="h-full flex flex-col bg-[#070B12] text-slate-100 select-none overflow-hidden font-sans">
      {/* Barra superior de estado con soporte Safe-Area */}
      <header className="pt-[max(env(safe-area-inset-top,0px),10px)] pb-2.5 px-4 border-b border-white/[0.06] bg-[#070B12]/85 backdrop-blur-md flex items-center justify-between shrink-0 max-w-sm mx-auto w-full z-20">
        <div className="flex items-center gap-2">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
          <span className="font-black text-[13.5px] tracking-tight text-slate-100">
            Gestor Finanzas
          </span>
          <span className="text-[9px] font-extrabold px-1.5 py-0.5 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 tracking-wider">
            MÓVIL v{CURRENT_APP_VERSION.name}
          </span>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] font-medium">
          <button
            type="button"
            onClick={togglePrivacyMode}
            aria-label={isPrivacyMode ? "Mostrar importes" : "Ocultar importes (Modo Privacidad)"}
            title={isPrivacyMode ? "Modo Privacidad activo (pulsa para mostrar importes)" : "Ocultar importes en pantalla"}
            className={`p-1.5 rounded-full border active:scale-95 transition-all shadow-sm flex items-center justify-center ${
              isPrivacyMode
                ? "bg-amber-500/15 border-amber-500/40 text-amber-300 shadow-[0_0_8px_rgba(251,191,36,0.2)]"
                : "bg-slate-900/90 border-white/[0.08] hover:border-slate-700 text-slate-400 hover:text-slate-200"
            }`}
          >
            {isPrivacyMode ? (
              <EyeOff className="w-3.5 h-3.5" />
            ) : (
              <Eye className="w-3.5 h-3.5" />
            )}
          </button>

          <button
            type="button"
            onClick={() => setShowServerConfigModal(true)}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-900/90 border border-white/[0.08] hover:border-slate-700 active:scale-95 transition-all text-slate-300 shadow-sm"
            title="Configurar servidor y token de conexión"
          >
            <span
              className={`w-2 h-2 rounded-full ${
                isServerOnline
                  ? isPaired
                    ? "bg-emerald-400 shadow-[0_0_6px_#34d399]"
                    : "bg-amber-400 shadow-[0_0_6px_#fbbf24]"
                  : "bg-slate-600"
              }`}
            />
            <span className="text-[10.5px] font-bold">
              {isServerOnline ? (isPaired ? "En línea" : "Sin enlazar") : "Offline"}
            </span>
            <Settings className="w-3.5 h-3.5 text-slate-400 ml-0.5 transition-transform active:rotate-45" />
          </button>
        </div>
      </header>

      {/* Banner de Actualización OTA disponible (solo APK nativa) */}
      {availableUpdate && !otaBannerDismissed && (
        <div className="bg-emerald-500/20 border-b border-emerald-500/30 px-3.5 py-1.5 flex items-center justify-between text-xs text-emerald-300 shrink-0">
          <div className="flex items-center gap-1.5 font-medium">
            <span>🚀</span>
            <span>Nueva versión v{availableUpdate.version_name}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleOpenOtaDownload}
              className="px-2.5 py-0.5 rounded-lg bg-emerald-500 text-slate-950 font-extrabold text-[11px] active:scale-95 shadow-sm"
            >
              Actualizar
            </button>
            <button
              type="button"
              onClick={() => setOtaBannerDismissed(true)}
              className="px-1.5 py-0.5 rounded-lg text-emerald-300/70 hover:text-emerald-200 font-bold text-xs"
              title="Ocultar aviso"
            >
              ×
            </button>
          </div>
        </div>
      )}

      {/* Contenido principal según pestaña activa con scroll elástico y min-h-0 */}
      <main className="flex-1 min-h-0 flex flex-col overflow-y-auto overflow-x-hidden">
        {activeTab === "capture" ? (
          <QuickCaptureView
            subcategories={catalog.personal_subcategories}
            frequentConcepts={catalog.frequent_concepts}
            frequentTags={catalog.frequent_tags || []}
            presets={quickPresets}
            onUpdatePresets={handleUpdateQuickPresets}
            monthlySummary={monthlySummary}
            monthlySummariesMap={monthlySummariesMap}
            localTransactions={transactions}
            historyCache={historyCache}
            onSaveExpense={handleSaveExpense}
            onDeleteExpense={(eventId) => handleDeleteTransaction({ event_id: eventId } as MobileTransaction)}
            onCreateSubcategory={handleCreateSubcategory}
          />
        ) : activeTab === "search" ? (
          <SearchView
            isServerOnline={isServerOnline}
            frequentConcepts={catalog.frequent_concepts}
            frequentTags={catalog.frequent_tags || []}
            subcategories={catalog.personal_subcategories}
            localTransactions={transactions}
            historyCache={historyCache}
            pendingEdits={pendingEdits}
            onSearchServer={handleSearchServer}
            onEditTransaction={(it) => setEditingItem(it)}
            onDeleteTransaction={handleDeleteUnifiedTransaction}
            onCreatePreset={handleCreatePresetFromTransaction}
            onToggleReimbursable={handleToggleUnifiedReimbursable}
          />
        ) : activeTab === "funds" ? (
          <PersonalFundsView
            overview={projectedFundsOverview}
            queuedMovements={fundMovementsQueue}
            monthlySummary={monthlySummary}
            monthlySummariesMap={monthlySummariesMap}
            isServerOnline={isServerOnline}
            isSyncing={isSyncing}
            onRefresh={() => refreshHeavyData(true)}
            onTriggerSync={handleTriggerSync}
            onContributeFund={handleSaveExpense}
            onCreateFund={handleCreatePersonalFund}
            onDeleteFund={handleDeletePersonalFund}
            onQueueMovement={handleQueueFundMovement}
            onDismissQueueItem={handleDismissFundQueueItem}
            onDeleteServerMovement={handleDeleteServerFundMovement}
          />
        ) : activeTab === "history" ? (
          <HistoryView
            transactions={transactions}
            historyCache={historyCache}
            subcategories={catalog.personal_subcategories}
            cycleRules={catalog.cycle_rules}
            pendingEdits={pendingEdits}
            isSyncing={isSyncing}
            onTriggerSync={handleTriggerSync}
            onEditTransaction={(it) => setEditingItem(it)}
            onDeleteTransaction={handleDeleteUnifiedTransaction}
            onCreatePreset={handleCreatePresetFromTransaction}
            onToggleReimbursable={handleToggleUnifiedReimbursable}
            onExportJson={handleExportJson}
          />
        ) : (
          <MonthlySummaryView
            isServerOnline={isServerOnline}
            transactions={transactions}
            historyCache={historyCache}
            subcategories={catalog.personal_subcategories}
            cycleRules={catalog.cycle_rules}
            cachedSummariesMap={monthlySummariesMap}
            onSummaryLoaded={(loaded) => {
              const updatedMap = upsertStoredMonthlySummary(loaded);
              setMonthlySummariesMap(updatedMap);
            }}
            onRequestReconnect={checkConnectivity}
            onOpenFixedCommitments={(mStr, mLabel) => handleOpenFixedCommitments(mStr, mLabel, "cycle")}
            onOpenGuidelines={(mStr, mLabel) => handleOpenGuidelines(mStr, mLabel)}
          />
        )}
      </main>

      {/* Toast global para acciones rápidas (Edición, Atajo 1-Tap) */}
      {globalToast && (
        <div className="fixed top-[calc(12px+env(safe-area-inset-top,0px))] inset-x-3 z-50 flex justify-center pointer-events-none">
          <div className="pointer-events-auto max-w-full bg-emerald-500 text-slate-950 font-bold px-3.5 py-1.5 rounded-full shadow-lg flex items-center gap-2 text-xs animate-fade-in">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span className="leading-tight">{globalToast}</span>
          </div>
        </div>
      )}

      {/* Bottom Sheet de Edición Completa (compartido entre Historial y Buscar) */}
      <EditTransactionSheet
        item={editingItem}
        subcategories={catalog.personal_subcategories}
        frequentTags={catalog.frequent_tags || []}
        onClose={() => setEditingItem(null)}
        onSave={handleSaveEditTransaction}
      />

      {/* Barra de navegación inferior */}
      <NavigationBar
        activeTab={activeTab}
        onChangeTab={(tab) => setActiveTab(tab)}
        pendingCount={pendingCount}
        pendingFundsCount={pendingFundsCount}
      />

      {/* Modal de Configuración de Servidor Backend y Token */}
      <ServerConfigModal
        isOpen={showServerConfigModal}
        onClose={() => setShowServerConfigModal(false)}
        currentServerUrl={getStoredServerUrl() || getBaseApiUrl()}
        currentPairingToken={getStoredPairingToken() || ""}
        isOnline={isServerOnline}
        isPaired={isPaired}
        onSave={handleSaveServerConfig}
        latestApkInfo={latestApkInfo}
        onDownloadApk={handleOpenOtaDownload}
        onOpenFixedCommitments={() => handleOpenFixedCommitments(activeCycleMonth, undefined, "templates")}
        onOpenOnboardingWizard={() => setShowOnboardingWizard(true)}
      />

      {/* Modal de Nómina y Gastos Fijos (Este Ciclo | Plantilla Mensual) */}
      <FixedCommitmentsModal
        isOpen={showFixedModal}
        monthStr={fixedModalMonth || activeCycleMonth}
        monthLabel={fixedModalMonthLabel}
        isServerOnline={isServerOnline && isPaired}
        subcategories={catalog.personal_subcategories}
        cachedMonthlyItems={
          (monthlySummariesMap[fixedModalMonth || activeCycleMonth]?.fixed_commitments) || []
        }
        initialTab={fixedModalInitialTab}
        onClose={() => setShowFixedModal(false)}
        onOpenWizard={() => {
          setShowFixedModal(false);
          setShowOnboardingWizard(true);
        }}
        onDataChanged={(msg) => {
          handleRefreshAfterFixedOrOnboarding(msg, false);
        }}
      />

      {/* Modal de Pautas Deterministas y Barrido de Cierre (Spec 024) */}
      <GuidelinesModal
        isOpen={showGuidelinesModal}
        monthStr={guidelinesModalMonth || activeCycleMonth}
        monthLabel={guidelinesModalMonthLabel}
        isServerOnline={isServerOnline && isPaired}
        pendingSyncCount={pendingCount}
        syncErrorCount={syncErrorCount}
        onSyncPendingBeforeAction={async () => {
          await handleTriggerSync();
        }}
        onClose={() => setShowGuidelinesModal(false)}
        onDataChanged={(msg) => handleRefreshAfterGuidelines(msg)}
      />

      {/* Asistente de Configuración Inicial de 4 pasos (Spec 023) */}
      <OnboardingWizardModal
        isOpen={showOnboardingWizard}
        isServerOnline={isServerOnline && isPaired}
        subcategories={catalog.personal_subcategories}
        onClose={(dismissed) => {
          setShowOnboardingWizard(false);
          if (dismissed) setOnboardingDismissed(true);
        }}
        onCompleted={(msg) => {
          handleRefreshAfterFixedOrOnboarding(msg, true);
        }}
      />
    </div>
  );
}

export function App() {
  return (
    <PrivacyProvider>
      <AppContent />
    </PrivacyProvider>
  );
}

export default App;
