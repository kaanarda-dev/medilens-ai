import type { LucideIcon } from 'lucide-react-native';
import { ChevronRight } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Switch, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { space } from '@/theme/tokens';

type SettingsRowProps = {
  label: string;
  description?: string;
  icon?: LucideIcon;
  value?: string;
  onPress?: () => void;
  /** Toggle row. */
  switchValue?: boolean;
  onSwitchChange?: (value: boolean) => void;
  children?: ReactNode;
  divider?: boolean;
  testID?: string;
};

/** Row inside a settings group card: navigation (chevron), static value, or toggle. */
export function SettingsRow({
  label,
  description,
  icon: Icon,
  value,
  onPress,
  switchValue,
  onSwitchChange,
  children,
  divider = true,
  testID,
}: SettingsRowProps) {
  const { colors } = useTheme();
  const isSwitch = onSwitchChange !== undefined;
  const row = (
    <View style={styles.row}>
      {Icon ? <Icon size={24} color={colors.accent.text} strokeWidth={1.8} /> : null}
      <View style={styles.text}>
        <AppText variant="body" style={styles.label}>
          {label}
        </AppText>
        {description ? (
          <AppText variant="caption" color={colors.text.secondary}>
            {description}
          </AppText>
        ) : null}
      </View>
      {value ? (
        <AppText variant="body" color={colors.text.secondary}>
          {value}
        </AppText>
      ) : null}
      {isSwitch ? (
        <Switch
          value={switchValue}
          onValueChange={onSwitchChange}
          accessibilityLabel={label}
          trackColor={{ false: colors.border.strong, true: colors.accent.fill }}
          thumbColor={colors.bg.surface}
          testID={testID}
        />
      ) : null}
      {onPress ? <ChevronRight size={22} color={colors.text.secondary} /> : null}
    </View>
  );
  return (
    <View style={divider ? [styles.divider, { borderBottomColor: colors.border.default }] : null}>
      {onPress ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={value ? `${label}: ${value}` : label}
          onPress={onPress}
          style={({ pressed }) => ({ opacity: pressed ? 0.7 : 1 })}
          testID={testID}
        >
          {row}
        </Pressable>
      ) : (
        <View accessible={!isSwitch} accessibilityLabel={value ? `${label}: ${value}` : undefined}>
          {row}
        </View>
      )}
      {children ? <View style={styles.children}>{children}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { minHeight: 60, flexDirection: 'row', alignItems: 'center', gap: space.lg, paddingHorizontal: space.lg, paddingVertical: space.md },
  text: { flex: 1, gap: 2 },
  label: { fontSize: 17 },
  divider: { borderBottomWidth: 1 },
  children: { paddingHorizontal: space.lg, paddingBottom: space.lg },
});
