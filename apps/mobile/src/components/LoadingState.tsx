import { useEffect, useState } from 'react';
import { ActivityIndicator, Animated, StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { radius, space } from '@/theme/tokens';

/** Skeleton block (1.2 s pulse; static with reduced motion). */
export function Skeleton({ width, height, rounded = radius.sm }: { width: number | `${number}%`; height: number; rounded?: number }) {
  const { colors, reduceMotion } = useTheme();
  const [opacity] = useState(() => new Animated.Value(1));
  useEffect(() => {
    if (reduceMotion) return;
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(opacity, { toValue: 0.45, duration: 600, useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 1, duration: 600, useNativeDriver: true }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [opacity, reduceMotion]);
  return <Animated.View style={{ width, height, borderRadius: rounded, backgroundColor: colors.bg.subtle, opacity }} />;
}

/** Indeterminate progress bar (no percentage is shown). */
export function ProgressBar() {
  const { colors, reduceMotion } = useTheme();
  const [position] = useState(() => new Animated.Value(0));
  useEffect(() => {
    if (reduceMotion) return;
    const loop = Animated.loop(Animated.timing(position, { toValue: 1, duration: 1400, useNativeDriver: true }));
    loop.start();
    return () => loop.stop();
  }, [position, reduceMotion]);
  return (
    <View
      style={[styles.track, { backgroundColor: colors.border.default }]}
      accessibilityRole="progressbar"
      accessibilityLabel="İşlem sürüyor"
    >
      <Animated.View
        style={[
          styles.indicator,
          { backgroundColor: colors.accent.graphic },
          reduceMotion
            ? { left: '35%' }
            : { transform: [{ translateX: position.interpolate({ inputRange: [0, 1], outputRange: [-60, 180] }) }] },
        ]}
      />
    </View>
  );
}

/** Skeleton list + spinner with a message (design "YÜKLENİYOR" state). */
export function LoadingState({ message = 'Yükleniyor...', rows = 3 }: { message?: string; rows?: number }) {
  const { colors } = useTheme();
  return (
    <View style={styles.container} accessibilityLiveRegion="polite" accessibilityLabel={message} testID="loading-state">
      <AppCard>
        <View style={styles.firstRow}>
          <Skeleton width={64} height={64} rounded={radius.md} />
          <View style={styles.lines}>
            <Skeleton width="85%" height={14} />
            <Skeleton width="55%" height={12} />
            <Skeleton width="35%" height={10} />
          </View>
        </View>
      </AppCard>
      {Array.from({ length: rows }, (_, index) => (
        <AppCard key={index}>
          <Skeleton width="60%" height={14} />
        </AppCard>
      ))}
      <View style={styles.spinnerRow}>
        <ActivityIndicator color={colors.accent.graphic} />
        <AppText variant="bodySm" color={colors.text.secondary}>
          {message}
        </AppText>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  track: { height: 6, width: 180, borderRadius: radius.full, overflow: 'hidden', alignSelf: 'center' },
  indicator: { position: 'absolute', top: 0, bottom: 0, width: 62, borderRadius: radius.full },
  container: { gap: space.md },
  firstRow: { flexDirection: 'row', gap: space.lg, alignItems: 'center' },
  lines: { flex: 1, gap: space.sm },
  spinnerRow: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: space.sm, marginTop: space.lg },
});
