import { CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

export type AlertTone = 'info' | 'success' | 'warning' | 'danger';

type WarningCardProps = {
  tone?: AlertTone;
  title?: string;
  children?: ReactNode;
  /** Inline title ("Bilgi · Örnek içerik...") instead of a stacked title. */
  inline?: boolean;
  testID?: string;
};

/**
 * Alert / warning card (design: r14 p12–14; tone always carried by icon + text, never colour
 * alone). "danger" is reserved for emergency texts from official sources.
 */
export function WarningCard({ tone = 'info', title, children, inline = false, testID }: WarningCardProps) {
  const { colors } = useTheme();
  const palette = {
    info: { bg: colors.bg.subtle, fg: colors.text.primary, border: colors.bg.subtle, icon: Info },
    success: { ...colors.status.success, icon: CircleCheck },
    warning: { ...colors.status.warning, icon: TriangleAlert },
    danger: { ...colors.status.error, icon: CircleAlert },
  }[tone];
  const Icon = palette.icon;
  const textColor = tone === 'info' ? colors.text.primary : colors.text.primary;

  return (
    <View
      style={[styles.card, { backgroundColor: palette.bg, borderColor: palette.border }]}
      accessibilityRole={tone === 'danger' || tone === 'warning' ? 'alert' : undefined}
      testID={testID}
    >
      <Icon size={20} color={tone === 'info' ? colors.text.secondary : palette.fg} strokeWidth={2.2} />
      <View style={styles.body}>
        {inline ? (
          <AppText variant="bodySm" color={textColor}>
            {title ? (
              <AppText variant="bodySm" weight={fontFamily.bold} color={tone === 'info' ? colors.text.primary : palette.fg}>
                {title}{' '}
              </AppText>
            ) : null}
            {children}
          </AppText>
        ) : (
          <>
            {title ? (
              <AppText variant="title" weight={fontFamily.bold} color={tone === 'info' ? colors.text.primary : palette.fg}>
                {title}
              </AppText>
            ) : null}
            {typeof children === 'string' ? (
              <AppText variant="bodySm" color={textColor}>
                {children}
              </AppText>
            ) : (
              children
            )}
          </>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    gap: space.md,
    borderRadius: radius.md,
    borderWidth: 1,
    padding: space.md + 2,
    alignItems: 'flex-start',
  },
  body: { flex: 1, gap: space.xs },
});
