import { Search } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, palette, radius, space } from '@/theme/tokens';

/** "MediLens AI" logo: navy rounded square with a teal magnifier, word mark beside it. */
export function BrandMark({ size = 'md' }: { size?: 'md' | 'lg' }) {
  const { colors, scheme } = useTheme();
  const box = size === 'lg' ? 36 : 32;
  return (
    <View
      style={styles.row}
      accessible
      accessibilityRole="header"
      accessibilityLabel="MediLens AI"
    >
      <View
        style={[
          styles.mark,
          {
            width: box,
            height: box,
            backgroundColor: scheme === 'dark' ? colors.hero.chip : palette.navy,
          },
        ]}
      >
        <Search size={box * 0.5} color={palette.teal500} strokeWidth={3} />
      </View>
      <AppText variant="h2" weight={fontFamily.bold} style={size === 'lg' ? styles.lg : undefined}>
        MediLens <AppText variant="h2" weight={fontFamily.bold} color={colors.accent.text} style={size === 'lg' ? styles.lg : undefined}>AI</AppText>
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  mark: { borderRadius: radius.md - 4, alignItems: 'center', justifyContent: 'center' },
  lg: { fontSize: 20, lineHeight: 26 },
});
