/**
 * Design tokens — transcribed from the Claude Design handoff specification
 * ("React Native Teslim Spesifikasyonu", theme.ts) and the "Tasarım Sistemi" sheet in
 * design/reference/. Components must use these tokens only; no hard-coded hex values.
 */

export const palette = {
  navy: '#14283F',
  teal500: '#12A89D',
  teal700: '#0B7F77',
  tealSoft: '#E6F7F4',
  success: '#20A578',
  warning: '#F2A93B',
  error: '#E65B62',
  white: '#FFFFFF',
  /** Package illustration (paper, border, text bars) — sampled from the design PNGs. */
  paper: '#F4F6F9',
  paperBorder: '#DCE3EA',
  barMid: '#B7C2D0',
  barLight: '#C9D3DE',
} as const;

type StatusTone = { fg: string; bg: string; border: string };

export type ColorTokens = {
  bg: { base: string; surface: string; subtle: string };
  text: { primary: string; secondary: string; muted: string; heading: string; onAccent: string };
  border: { default: string; strong: string };
  accent: { fill: string; text: string; soft: string; graphic: string };
  status: { success: StatusTone; warning: StatusTone; error: StatusTone };
  /** Dark "hero" surfaces (home scan card, assistant icon box, strength chip). */
  hero: { bg: string; circle: string; text: string; textSecondary: string; chip: string };
  /** Full-screen camera / scanner surfaces. */
  camera: { bg: string; control: string; text: string; textSecondary: string };
  scrim: string;
};

export const light: ColorTokens = {
  bg: { base: '#F7F9FC', surface: '#FFFFFF', subtle: '#EEF2F6' },
  text: {
    primary: '#172B40',
    secondary: '#5F6E83',
    muted: '#78869A',
    heading: '#14283F',
    onAccent: '#FFFFFF',
  },
  border: { default: '#E7EDF2', strong: '#C9D3DE' },
  accent: { fill: '#0B7F77', text: '#0B7F77', soft: '#E6F7F4', graphic: '#12A89D' },
  status: {
    success: { fg: '#137A57', bg: '#E8F6F0', border: '#BFE6D5' },
    warning: { fg: '#8A5A00', bg: '#FDF4E3', border: '#F5D9A6' },
    error: { fg: '#B9383F', bg: '#FDECEC', border: '#F3C7C9' },
  },
  hero: {
    bg: '#14283F',
    circle: '#1E3A57',
    text: '#FFFFFF',
    textSecondary: '#D6DEE8',
    chip: '#1E3A57',
  },
  camera: { bg: '#141E2B', control: '#2B3644', text: '#FFFFFF', textSecondary: '#C9D3DE' },
  scrim: 'rgba(8,16,26,0.66)',
};

export const dark: ColorTokens = {
  bg: { base: '#0E1A27', surface: '#152435', subtle: '#1C2E42' },
  text: {
    primary: '#E8EEF5',
    secondary: '#9AA8BA',
    muted: '#78869A',
    heading: '#F2F6FA',
    onAccent: '#0E1A27',
  },
  border: { default: '#253A50', strong: '#34495F' },
  accent: { fill: '#3CC4B7', text: '#3CC4B7', soft: '#123A3A', graphic: '#12A89D' },
  status: {
    success: { fg: '#4FD1A0', bg: '#11352B', border: '#1E5443' },
    warning: { fg: '#F4B860', bg: '#3A2E14', border: '#5A4720' },
    error: { fg: '#F07A80', bg: '#3A1E22', border: '#5C2D33' },
  },
  hero: {
    bg: '#1C2E42',
    circle: '#22384F',
    text: '#F2F6FA',
    textSecondary: '#C9D3DE',
    chip: '#253A50',
  },
  camera: { bg: '#141E2B', control: '#2B3644', text: '#FFFFFF', textSecondary: '#C9D3DE' },
  scrim: 'rgba(4,10,18,0.72)',
};

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, x3: 32, x4: 48 } as const;
export const radius = { sm: 10, md: 14, lg: 18, xl: 24, sheet: 28, full: 999 } as const;
/** Minimum touch target and button heights. */
export const hit = { min: 44, button: 52, primary: 56 } as const;
export const iconSize = { sm: 16, md: 20, lg: 24, xl: 32 } as const;

/** Screen edge padding 20, card inner padding 16, section gap 16–24. */
export const layout = { screenPadding: 20, cardPadding: 16, sectionGap: 20 } as const;

export const fontFamily = {
  regular: 'Inter_400Regular',
  medium: 'Inter_500Medium',
  semibold: 'Inter_600SemiBold',
  bold: 'Inter_700Bold',
} as const;

export const type = {
  display: { fontFamily: fontFamily.bold, fontSize: 30, lineHeight: 36, letterSpacing: -0.75 },
  h1: { fontFamily: fontFamily.bold, fontSize: 26, lineHeight: 32, letterSpacing: -0.5 },
  h2: { fontFamily: fontFamily.bold, fontSize: 20, lineHeight: 26 },
  title: { fontFamily: fontFamily.semibold, fontSize: 17, lineHeight: 22 },
  body: { fontFamily: fontFamily.regular, fontSize: 16, lineHeight: 24 },
  bodySm: { fontFamily: fontFamily.regular, fontSize: 15, lineHeight: 22 },
  caption: { fontFamily: fontFamily.regular, fontSize: 13, lineHeight: 18 },
  /** Rendered upper-case by AppText with Turkish rules (not textTransform). */
  overline: {
    fontFamily: fontFamily.bold,
    fontSize: 12,
    lineHeight: 16,
    letterSpacing: 0.7,
  },
} as const;

export type TypeVariant = keyof typeof type;

/** Scaling cap for dynamic type (design: allowFontScaling, maxFontSizeMultiplier 1.6). */
export const MAX_FONT_SCALE = 1.6;

/** Motion durations (ms). With reduced motion, loops stop and transitions become fades. */
export const motion = { fast: 150, base: 220, scanLoop: 2800, reducedFade: 120 } as const;

/** Elevation: e0 = border only, e1 = sheets and dialogs. */
export const elevation = {
  e1: {
    shadowColor: '#08101A',
    shadowOpacity: 0.12,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
} as const;

/**
 * High-contrast variant (Settings → Yüksek kontrast): secondary text uses the primary text
 * colour and borders use the strong border colour. Only existing tokens are reused.
 */
export function withHighContrast(colors: ColorTokens): ColorTokens {
  return {
    ...colors,
    text: { ...colors.text, secondary: colors.text.primary, muted: colors.text.secondary },
    border: { default: colors.border.strong, strong: colors.text.secondary },
  };
}
