import { CircleCheck, CircleHelp, CircleX, LoaderCircle } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

export type RecognitionState = 'matched' | 'needsConfirmation' | 'notFound' | 'analyzing';

type Props = {
  status: RecognitionState;
  title: string;
  description?: string;
  /** Badge (pill) instead of a full banner. */
  compact?: boolean;
};

/**
 * Recognition status banner / badge (design: always icon + text; banner r16 p14;
 * announced as a polite live region).
 */
export function RecognitionStatus({ status, title, description, compact = false }: Props) {
  const { colors } = useTheme();
  const palette = {
    matched: { ...colors.status.success, icon: CircleCheck },
    needsConfirmation: { ...colors.status.warning, icon: CircleHelp },
    notFound: { ...colors.status.error, icon: CircleX },
    analyzing: { fg: colors.text.secondary, bg: colors.bg.subtle, border: colors.border.default, icon: LoaderCircle },
  }[status];
  const Icon = palette.icon;

  if (compact) {
    return (
      <View style={[styles.badge, { backgroundColor: palette.bg }]} accessibilityLiveRegion="polite">
        <Icon size={16} color={palette.fg} />
        <AppText variant="caption" weight={fontFamily.semibold} color={palette.fg}>
          {title}
        </AppText>
      </View>
    );
  }
  return (
    <View
      style={[styles.banner, { backgroundColor: palette.bg, borderColor: palette.border }]}
      accessibilityLiveRegion="polite"
      accessible
      accessibilityLabel={`${title}. ${description ?? ''}`}
      testID={`recognition-status-${status}`}
    >
      <Icon size={30} color={palette.fg} strokeWidth={2} />
      <View style={styles.body}>
        <AppText variant="title" weight={fontFamily.bold} color={palette.fg} style={styles.title}>
          {title}
        </AppText>
        {description ? <AppText variant="body">{description}</AppText> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    gap: space.md,
    borderRadius: radius.lg - 2,
    borderWidth: 1,
    padding: space.lg,
    alignItems: 'flex-start',
  },
  body: { flex: 1, gap: space.xs },
  title: { fontSize: 18, lineHeight: 24 },
  badge: {
    flexDirection: 'row',
    gap: space.xs + 2,
    alignItems: 'center',
    borderRadius: radius.full,
    paddingHorizontal: space.md,
    paddingVertical: space.xs + 2,
    alignSelf: 'flex-start',
  },
});
