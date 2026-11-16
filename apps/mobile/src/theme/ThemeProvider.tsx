import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { AccessibilityInfo, useColorScheme } from 'react-native';

import { useSettings } from '@/settings/SettingsProvider';
import { dark, light, withHighContrast } from '@/theme/tokens';
import type { ColorTokens } from '@/theme/tokens';

export type Theme = {
  scheme: 'light' | 'dark';
  colors: ColorTokens;
  /** True when animations must stop (user setting or operating system setting). */
  reduceMotion: boolean;
  highContrast: boolean;
};

const ThemeContext = createContext<Theme | null>(null);

function useSystemReduceMotion(): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    let active = true;
    AccessibilityInfo.isReduceMotionEnabled?.()
      .then((value) => active && setEnabled(value))
      .catch(() => undefined);
    const subscription = AccessibilityInfo.addEventListener?.('reduceMotionChanged', setEnabled);
    return () => {
      active = false;
      subscription?.remove();
    };
  }, []);
  return enabled;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { settings } = useSettings();
  const systemScheme = useColorScheme();
  const systemReduceMotion = useSystemReduceMotion();

  const theme = useMemo<Theme>(() => {
    const scheme =
      settings.themePreference === 'system'
        ? systemScheme === 'dark'
          ? 'dark'
          : 'light'
        : settings.themePreference;
    const base = scheme === 'dark' ? dark : light;
    return {
      scheme,
      colors: settings.highContrast ? withHighContrast(base) : base,
      reduceMotion: settings.reduceMotion ?? systemReduceMotion,
      highContrast: settings.highContrast,
    };
  }, [settings.themePreference, settings.highContrast, settings.reduceMotion, systemScheme, systemReduceMotion]);

  return <ThemeContext.Provider value={theme}>{children}</ThemeContext.Provider>;
}

export function useTheme(): Theme {
  const theme = useContext(ThemeContext);
  if (!theme) throw new Error('useTheme must be used inside ThemeProvider');
  return theme;
}
