import { router } from 'expo-router';
import { ChevronLeft, X } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { IconButton } from '@/components/IconButton';
import { layout, space } from '@/theme/tokens';

type AppHeaderProps = {
  title?: string;
  /** 'large' = big left-aligned title (İlaç Ara, Ayarlar); 'center' = centred title. */
  titleStyle?: 'center' | 'large';
  back?: 'back' | 'close' | 'none';
  onBack?: () => void;
  right?: ReactNode;
};

export function goBackOr(fallback: '/' | '/(tabs)' = '/(tabs)') {
  if (router.canGoBack()) router.back();
  else router.replace(fallback);
}

/** Screen header with a 44 px back/close button (design: "Geri: başlıktaki 44 px geri düğmesi"). */
export function AppHeader({ title, titleStyle = 'center', back = 'back', onBack, right }: AppHeaderProps) {
  const handleBack = onBack ?? (() => goBackOr());
  const backButton =
    back === 'none' ? (
      <View style={styles.side} />
    ) : (
      <IconButton
        icon={back === 'close' ? X : ChevronLeft}
        label={back === 'close' ? 'Kapat' : 'Geri'}
        onPress={handleBack}
        testID="header-back"
      />
    );

  if (titleStyle === 'large') {
    return (
      <View style={styles.largeRow}>
        {backButton}
        <AppText variant="display" accessibilityRole="header" style={styles.largeTitle}>
          {title}
        </AppText>
        {right}
      </View>
    );
  }
  return (
    <View style={styles.row}>
      <View style={styles.side}>{backButton}</View>
      <AppText variant="title" accessibilityRole="header" align="center" style={styles.title} numberOfLines={2}>
        {title}
      </AppText>
      <View style={[styles.side, styles.right]}>{right}</View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: layout.screenPadding,
    paddingVertical: space.md,
    gap: space.sm,
  },
  side: { minWidth: 72, flexDirection: 'row' },
  right: { justifyContent: 'flex-end' },
  title: { flex: 1 },
  largeRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.lg,
    paddingHorizontal: layout.screenPadding,
    paddingVertical: space.md,
  },
  largeTitle: { flex: 1 },
});
