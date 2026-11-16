import type { LucideIcon } from 'lucide-react-native';
import { ActivityIndicator, Pressable, StyleSheet, View } from 'react-native';
import type { StyleProp, ViewStyle } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, hit, palette as paletteTokens, radius, space } from '@/theme/tokens';

export type ButtonVariant = 'primary' | 'secondary' | 'tonal' | 'text' | 'hero' | 'dark' | 'camera';

type AppButtonProps = {
  label: string;
  onPress?: () => void;
  variant?: ButtonVariant;
  size?: 'lg' | 'md' | 'sm';
  icon?: LucideIcon;
  iconPosition?: 'left' | 'right';
  loading?: boolean;
  disabled?: boolean;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

const HEIGHTS = { lg: hit.primary, md: hit.button, sm: hit.min } as const;

/**
 * Button (design: h 56/52/44, radius 14, pressed opacity 0.92 + scale 0.98).
 * - primary: teal 700 fill · secondary: surface + border · tonal: soft teal · text: link
 * - hero: teal 500 on dark hero cards · dark: navy fill (e.g. "Bu İlaç Hakkında Soru Sor")
 */
export function AppButton({
  label,
  onPress,
  variant = 'primary',
  size = 'lg',
  icon: Icon,
  iconPosition = 'left',
  loading = false,
  disabled = false,
  accessibilityHint,
  style,
  testID,
}: AppButtonProps) {
  const { colors } = useTheme();
  const inactive = disabled || loading;

  const palette: Record<ButtonVariant, { bg: string; fg: string; border?: string }> = {
    primary: { bg: colors.accent.fill, fg: colors.text.onAccent },
    secondary: { bg: colors.bg.surface, fg: colors.text.primary, border: colors.border.default },
    tonal: { bg: colors.accent.soft, fg: colors.accent.text },
    text: { bg: 'transparent', fg: colors.accent.text },
    hero: { bg: colors.accent.graphic, fg: paletteTokens.navy },
    dark: { bg: colors.hero.bg, fg: colors.hero.text },
    camera: { bg: colors.camera.control, fg: colors.camera.text },
  };
  const tone = inactive && variant !== 'text'
    ? { bg: colors.bg.subtle, fg: colors.text.muted, border: undefined }
    : palette[variant];

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: inactive, busy: loading }}
      disabled={inactive}
      onPress={onPress}
      testID={testID}
      style={({ pressed }) => [
        styles.base,
        {
          minHeight: HEIGHTS[size],
          backgroundColor: tone.bg,
          borderColor: tone.border ?? 'transparent',
          borderWidth: tone.border ? 1 : 0,
          opacity: pressed ? 0.92 : 1,
          transform: [{ scale: pressed ? 0.98 : 1 }],
        },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={tone.fg} />
      ) : (
        <View style={[styles.row, iconPosition === 'right' && styles.rowReverse]}>
          {Icon ? <Icon size={size === 'sm' ? 18 : 22} color={tone.fg} strokeWidth={2.2} /> : null}
          <AppText
            variant={size === 'lg' ? 'title' : 'bodySm'}
            weight={fontFamily.bold}
            color={tone.fg}
            align="center"
            style={size === 'lg' ? styles.largeLabel : undefined}
          >
            {label}
          </AppText>
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: space.lg,
    paddingVertical: space.sm,
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: space.sm, flexShrink: 1 },
  rowReverse: { flexDirection: 'row-reverse' },
  largeLabel: { fontSize: 18, lineHeight: 24 },
});
