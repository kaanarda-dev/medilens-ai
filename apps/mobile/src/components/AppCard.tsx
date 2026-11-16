import type { ReactNode } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import type { AccessibilityRole, StyleProp, ViewStyle } from 'react-native';

import { useTheme } from '@/theme/ThemeProvider';
import { layout, radius } from '@/theme/tokens';

type AppCardProps = {
  children: ReactNode;
  onPress?: () => void;
  accessibilityLabel?: string;
  accessibilityHint?: string;
  accessibilityRole?: AccessibilityRole;
  /** Selected cards get the 2 px teal border from the design. */
  selected?: boolean;
  padded?: boolean;
  radiusSize?: 'lg' | 'xl';
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Surface card (elevation e0: border only). Pressable when `onPress` is given. */
export function AppCard({
  children,
  onPress,
  accessibilityLabel,
  accessibilityHint,
  accessibilityRole,
  selected = false,
  padded = true,
  radiusSize = 'xl',
  style,
  testID,
}: AppCardProps) {
  const { colors } = useTheme();
  const cardStyle = [
    styles.base,
    {
      backgroundColor: colors.bg.surface,
      borderColor: selected ? colors.accent.fill : colors.border.default,
      borderWidth: selected ? 2 : 1,
      borderRadius: radius[radiusSize],
    },
    padded && styles.padded,
    style,
  ];
  if (!onPress) {
    return (
      <View style={cardStyle} testID={testID}>
        {children}
      </View>
    );
  }
  return (
    <Pressable
      accessibilityRole={accessibilityRole ?? 'button'}
      accessibilityLabel={accessibilityLabel}
      accessibilityHint={accessibilityHint}
      accessibilityState={selected ? { selected: true } : undefined}
      onPress={onPress}
      testID={testID}
      style={({ pressed }) => [cardStyle, { opacity: pressed ? 0.92 : 1 }]}
    >
      {children}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: { overflow: 'hidden' },
  padded: { padding: layout.cardPadding },
});
