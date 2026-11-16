import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

/** Grey "Demo" pill shown on every screen whose content is simulated or fictional. */
export function DemoBadge({ label = 'Demo' }: { label?: string }) {
  const { colors } = useTheme();
  return (
    <View
      accessible
      accessibilityLabel={`${label}: gösterilen içerik simüle veya kurgusaldır`}
      style={[styles.badge, { backgroundColor: colors.bg.subtle }]}
      testID="demo-badge"
    >
      <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
        {label}
      </AppText>
    </View>
  );
}

/** Dashed container for demo-only scenario controls ("DEMO · SONUÇ SENARYOSU SEÇİN"). */
export function DemoBox({ title, children }: { title: string; children: ReactNode }) {
  const { colors } = useTheme();
  return (
    <View style={[styles.box, { borderColor: colors.border.strong }]} testID="demo-box">
      <AppText variant="overline" color={colors.text.secondary}>
        {title}
      </AppText>
      <View style={styles.boxContent}>{children}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    borderRadius: radius.full,
    paddingHorizontal: space.md,
    paddingVertical: space.xs + 2,
  },
  box: {
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderRadius: radius.lg,
    padding: space.md,
    gap: space.md,
  },
  boxContent: { flexDirection: 'row', gap: space.sm, flexWrap: 'wrap' },
});
