import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, hit, palette, radius, space } from '@/theme/tokens';

type Option<T extends string> = { value: T; label: string };

type SegmentedProps<T extends string> = {
  options: Option<T>[];
  value: T;
  onChange: (value: T) => void;
  accessibilityLabel: string;
  /** 'dark' renders the camera-screen variant (Kutu / Barkod). */
  appearance?: 'light' | 'dark';
};

/** Segmented control (Tema: Açık / Koyu / Sistem; camera: Kutu / Barkod). */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  accessibilityLabel,
  appearance = 'light',
}: SegmentedProps<T>) {
  const { colors } = useTheme();
  const isDark = appearance === 'dark';
  return (
    <View
      accessibilityRole="radiogroup"
      accessibilityLabel={accessibilityLabel}
      style={[
        styles.track,
        { backgroundColor: isDark ? colors.camera.control : colors.bg.subtle },
      ]}
    >
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <Pressable
            key={option.value}
            accessibilityRole="radio"
            accessibilityState={{ selected, checked: selected }}
            accessibilityLabel={option.label}
            onPress={() => onChange(option.value)}
            style={[
              styles.segment,
              selected && { backgroundColor: isDark ? palette.white : colors.bg.surface },
            ]}
          >
            <AppText
              variant="bodySm"
              weight={selected ? fontFamily.semibold : fontFamily.medium}
              color={
                isDark
                  ? selected
                    ? palette.navy
                    : colors.camera.text
                  : selected
                    ? colors.text.heading
                    : colors.text.secondary
              }
              align="center"
            >
              {option.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  track: { flexDirection: 'row', borderRadius: radius.md, padding: space.xs },
  segment: {
    flex: 1,
    minHeight: hit.min,
    borderRadius: radius.sm,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: space.md,
  },
});
