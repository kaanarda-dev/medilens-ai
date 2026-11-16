import { ExternalLink } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

type SourceReferenceProps = {
  index: number;
  title: string;
  /** Second line, e.g. "Sürüm 2 · Yayım 01.03.2025 · example.invalid". */
  meta?: string;
  onPress?: () => void;
  /** Compact chip version used inside chat (h32). */
  compact?: boolean;
  accessibilityHint?: string;
  testID?: string;
};

/** Numbered source citation (design: full r12 p12; compact chip h32). */
export function SourceReference({
  index,
  title,
  meta,
  onPress,
  compact = false,
  accessibilityHint,
  testID,
}: SourceReferenceProps) {
  const { colors, scheme } = useTheme();
  const numberBox = (
    <View style={[styles.number, { backgroundColor: scheme === 'dark' ? colors.hero.chip : colors.hero.bg }]}>
      <AppText variant="caption" weight={fontFamily.bold} color={colors.hero.text}>
        {index}
      </AppText>
    </View>
  );
  const label = `Kaynak ${index}: ${title}${meta ? `, ${meta}` : ''}`;
  const containerStyle = compact ? styles.compact : styles.full;

  const content = compact ? (
    <>
      {numberBox}
      <AppText variant="caption" weight={fontFamily.semibold}>
        {title}
      </AppText>
    </>
  ) : (
    <>
      {numberBox}
      <View style={styles.text}>
        <AppText variant="bodySm" weight={fontFamily.semibold}>
          {title}
        </AppText>
        {meta ? (
          <AppText variant="caption" color={colors.text.secondary}>
            {meta}
          </AppText>
        ) : null}
      </View>
      {onPress ? <ExternalLink size={20} color={colors.accent.text} /> : null}
    </>
  );

  const style = [containerStyle, { borderColor: colors.border.default, backgroundColor: colors.bg.surface }];
  if (!onPress) {
    return (
      <View style={style} accessible accessibilityLabel={label} testID={testID}>
        {content}
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      onPress={onPress}
      style={({ pressed }) => [style, { opacity: pressed ? 0.85 : 1 }]}
      testID={testID}
    >
      {content}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  full: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    borderWidth: 1,
    borderRadius: radius.md - 2,
    padding: space.md,
    minHeight: 56,
  },
  compact: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.sm,
    borderWidth: 1,
    borderRadius: radius.sm,
    paddingHorizontal: space.sm,
    minHeight: 36,
    alignSelf: 'flex-start',
  },
  number: {
    minWidth: 24,
    height: 24,
    borderRadius: 6,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  text: { flex: 1, gap: 2 },
});
