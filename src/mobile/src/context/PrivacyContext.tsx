import { createContext, useContext, useState, useCallback, ReactNode } from "react";
import {
  getStoredPrivacyMode,
  setStoredPrivacyMode,
  formatEuroPrivacy,
  triggerHaptic,
} from "../utils/formatters";

interface PrivacyContextValue {
  isPrivacyMode: boolean;
  togglePrivacyMode: () => void;
  setPrivacyMode: (hidden: boolean) => void;
  formatPrivateEuro: (val: number) => string;
}

const PrivacyContext = createContext<PrivacyContextValue>({
  isPrivacyMode: false,
  togglePrivacyMode: () => {},
  setPrivacyMode: () => {},
  formatPrivateEuro: (val: number) => formatEuroPrivacy(val, false),
});

export const PrivacyProvider = ({ children }: { children: ReactNode }) => {
  const [isPrivacyMode, setIsPrivacyModeState] = useState<boolean>(() => getStoredPrivacyMode());

  // Sincronización inmediata en el ciclo de render para que formatEuro() lea siempre el valor vigente
  setStoredPrivacyMode(isPrivacyMode);

  const setPrivacyMode = useCallback((hidden: boolean) => {
    setStoredPrivacyMode(hidden);
    setIsPrivacyModeState(hidden);
  }, []);

  const togglePrivacyMode = useCallback(() => {
    triggerHaptic(15);
    setIsPrivacyModeState((prev) => {
      const next = !prev;
      setStoredPrivacyMode(next);
      return next;
    });
  }, []);

  const formatPrivateEuro = useCallback(
    (val: number) => formatEuroPrivacy(val, isPrivacyMode),
    [isPrivacyMode]
  );

  return (
    <PrivacyContext.Provider
      value={{
        isPrivacyMode,
        togglePrivacyMode,
        setPrivacyMode,
        formatPrivateEuro,
      }}
    >
      {children}
    </PrivacyContext.Provider>
  );
};

export const usePrivacyMode = () => useContext(PrivacyContext);
