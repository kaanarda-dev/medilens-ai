import type { LucideIcon } from 'lucide-react-native';
import { FileWarning, SearchX, WifiOff } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { radius, space } from '@/theme/tokens';
import { ApiError } from '@/lib/http';

type Action = { label: string; onPress: () => void };

type StateViewProps = {
  icon: LucideIcon;
  tone?: 'neutral' | 'warning' | 'error';
  overline?: string;
  title: string;
  description?: string;
  primaryAction?: Action;
  secondaryAction?: Action;
  testID?: string;
};

/**
 * Empty / error state (design: icon box 80–88 r24–26, title, description, and always at least
 * one next action — no dead ends).
 */
export function StateView({ icon: Icon, tone = 'neutral', overline, title, description, primaryAction, secondaryAction, testID }: StateViewProps) {
  const { colors } = useTheme();
  const iconColors = {
    neutral: { bg: colors.bg.subtle, fg: colors.text.secondary },
    warning: { bg: colors.status.warning.bg, fg: colors.status.warning.fg },
    error: { bg: colors.status.error.bg, fg: colors.status.error.fg },
  }[tone];
  return (
    <View style={styles.container} accessibilityLiveRegion="polite" testID={testID}>
      {overline ? (
        <AppText variant="overline" color={colors.text.secondary} align="center">
          {overline}
        </AppText>
      ) : null}
      <View style={[styles.iconBox, { backgroundColor: iconColors.bg }]}>
        <Icon size={34} color={iconColors.fg} strokeWidth={1.8} />
      </View>
      <AppText variant="h2" align="center" accessibilityRole="header">
        {title}
      </AppText>
      {description ? (
        <AppText variant="bodySm" color={colors.text.secondary} align="center">
          {description}
        </AppText>
      ) : null}
      <View style={styles.actions}>
        {primaryAction ? <AppButton label={primaryAction.label} onPress={primaryAction.onPress} size="md" /> : null}
        {secondaryAction ? (
          <AppButton label={secondaryAction.label} onPress={secondaryAction.onPress} variant="secondary" size="md" />
        ) : null}
      </View>
    </View>
  );
}

export function EmptyState(props: Omit<StateViewProps, 'icon'> & { icon?: LucideIcon }) {
  return <StateView icon={props.icon ?? SearchX} testID={props.testID ?? 'empty-state'} {...props} />;
}

/** Maps request failures to the design's error states (offline vs. server/source issue). */
export function ErrorState({
  error,
  onRetry,
  secondaryAction,
}: {
  error: unknown;
  onRetry: () => void;
  secondaryAction?: Action;
}) {
  const network = error instanceof ApiError && (error.code === 'network_error' || error.code === 'timeout');
  if (network) {
    return (
      <StateView
        icon={WifiOff}
        tone="error"
        title="İnternet bağlantısı yok"
        description="Sunucuya ulaşılamadı. Wi-Fi veya mobil veriyi ve sunucu adresini kontrol edin."
        primaryAction={{ label: 'Tekrar Dene', onPress: onRetry }}
        secondaryAction={secondaryAction}
        testID="error-state"
      />
    );
  }
  return (
    <StateView
      icon={FileWarning}
      tone="warning"
      title="Bilgilere ulaşılamıyor"
      description="Sunucu isteği tamamlayamadı. Doğrulanmamış bilgi göstermiyoruz."
      primaryAction={{ label: 'Tekrar Dene', onPress: onRetry }}
      secondaryAction={secondaryAction}
      testID="error-state"
    />
  );
}

const styles = StyleSheet.create({
  container: { alignItems: 'center', gap: space.md, paddingVertical: space.xxl },
  iconBox: { width: 84, height: 84, borderRadius: radius.xl + 1, alignItems: 'center', justifyContent: 'center' },
  actions: { alignSelf: 'stretch', gap: space.sm, marginTop: space.md },
});
