import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

/**
 * Small label. Design rule: strength = dark (navy) chip, pharmaceutical form = subtle grey
 * chip, so similar products can be told apart at a glance.
 */
export function Chip({ label, tone = 'subtle' }: { label: string; tone?: 'strength' | 'subtle' | 'accent' }) {
  const { colors, scheme } = useTheme();
  const palette = {
    strength: {
      bg: scheme === 'dark' ? colors.hero.chip : colors.hero.bg,
      fg: colors.hero.text,
    },
    subtle: { bg: colors.bg.subtle, fg: colors.text.primary },
    accent: { bg: colors.accent.soft, fg: colors.accent.text },
  }[tone];
  return (
    <View style={[styles.chip, { backgroundColor: palette.bg }]}>
      <AppText variant="caption" weight={fontFamily.semibold} color={palette.fg}>
        {label}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  chip: {
    borderRadius: radius.sm,
    paddingHorizontal: space.sm + 2,
    paddingVertical: space.xs + 1,
    alignSelf: 'flex-start',
    maxWidth: '100%',
  },
});
