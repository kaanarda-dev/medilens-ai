import type { LucideIcon } from 'lucide-react-native';
import { Pressable, StyleSheet } from 'react-native';
import type { StyleProp, ViewStyle } from 'react-native';

import { useTheme } from '@/theme/ThemeProvider';
import { hit, radius } from '@/theme/tokens';

type IconButtonProps = {
  icon: LucideIcon;
  /** Required: announced by screen readers (Turkish). */
  label: string;
  onPress?: () => void;
  tone?: 'surface' | 'overlay';
  disabled?: boolean;
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/** 44×44 icon button (surface: r12 with border · overlay: circular on camera screens). */
export function IconButton({
  icon: Icon,
  label,
  onPress,
  tone = 'surface',
  disabled = false,
  accessibilityHint,
  style,
  testID,
}: IconButtonProps) {
  const { colors } = useTheme();
  const overlay = tone === 'overlay';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      hitSlop={4}
      testID={testID}
      style={({ pressed }) => [
        styles.base,
        overlay
          ? { backgroundColor: colors.camera.control, borderRadius: radius.full }
          : {
              backgroundColor: colors.bg.surface,
              borderColor: colors.border.default,
              borderWidth: 1,
              borderRadius: 12,
            },
        { opacity: disabled ? 0.45 : pressed ? 0.8 : 1 },
        style,
      ]}
    >
      <Icon size={22} color={overlay ? colors.camera.text : colors.text.heading} strokeWidth={2} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    width: hit.min,
    height: hit.min,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
