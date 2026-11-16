/**
 * Persisted user preferences (AsyncStorage). No personal or health data is stored here.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';

export type ThemePreference = 'light' | 'dark' | 'system';
export type DataMode = 'api' | 'demo';

export type Settings = {
  themePreference: ThemePreference;
  /** 'api' uses the real backend; 'demo' uses the fictional, clearly labelled catalogue. */
  dataMode: DataMode;
  onboardingComplete: boolean;
  /** null = follow the operating system setting. */
  reduceMotion: boolean | null;
  highContrast: boolean;
};

export const DEFAULT_SETTINGS: Settings = {
  themePreference: 'system',
  dataMode: 'api',
  onboardingComplete: false,
  reduceMotion: null,
  highContrast: false,
};

export const SETTINGS_STORAGE_KEY = 'medilens.settings.v1';

type SettingsContextValue = {
  settings: Settings;
  loaded: boolean;
  update: (changes: Partial<Settings>) => void;
};

const SettingsContext = createContext<SettingsContextValue | null>(null);

function sanitize(raw: unknown): Settings {
  const value = (typeof raw === 'object' && raw !== null ? raw : {}) as Partial<Settings>;
  return {
    themePreference: ['light', 'dark', 'system'].includes(value.themePreference as string)
      ? (value.themePreference as ThemePreference)
      : DEFAULT_SETTINGS.themePreference,
    dataMode: value.dataMode === 'demo' ? 'demo' : 'api',
    onboardingComplete: value.onboardingComplete === true,
    reduceMotion: typeof value.reduceMotion === 'boolean' ? value.reduceMotion : null,
    highContrast: value.highContrast === true,
  };
}

export function SettingsProvider({
  children,
  initialSettings,
}: {
  children: ReactNode;
  /** Tests can start from known settings without touching storage. */
  initialSettings?: Partial<Settings>;
}) {
  const [settings, setSettings] = useState<Settings>({ ...DEFAULT_SETTINGS, ...initialSettings });
  const [loaded, setLoaded] = useState(initialSettings !== undefined);

  useEffect(() => {
    if (initialSettings !== undefined) return;
    let active = true;
    AsyncStorage.getItem(SETTINGS_STORAGE_KEY)
      .then((stored) => {
        if (active && stored) setSettings(sanitize(JSON.parse(stored)));
      })
      .catch(() => undefined) // corrupted or unavailable storage: keep defaults
      .finally(() => active && setLoaded(true));
    return () => {
      active = false;
    };
  }, [initialSettings]);

  const update = useCallback((changes: Partial<Settings>) => {
    setSettings((current) => {
      const next = sanitize({ ...current, ...changes });
      AsyncStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(next)).catch(() => undefined);
      return next;
    });
  }, []);

  const value = useMemo(() => ({ settings, loaded, update }), [settings, loaded, update]);
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): SettingsContextValue {
  const context = useContext(SettingsContext);
  if (!context) throw new Error('useSettings must be used inside SettingsProvider');
  return context;
}
