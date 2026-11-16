import type { BottomTabBarProps } from 'expo-router/tabs';
import { House, MessageCircle, ScanLine } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, space } from '@/theme/tokens';

const TABS = {
  index: { label: 'Ana Sayfa', icon: House },
  scan: { label: 'Tara', icon: ScanLine },
  assistant: { label: 'Asistan', icon: MessageCircle },
} as const;

/** Bottom navigation from the design: Ana Sayfa · Tara · Asistan. */
export function BottomTabBar({ state, descriptors, emitter, navigateToTab }: BottomTabBarProps) {
  const { colors } = useTheme();
  const insets = useSafeAreaInsets();
  const focusedOptions = descriptors[state.routes[state.index].key]?.options;
  if ((focusedOptions?.tabBarStyle as { display?: string } | undefined)?.display === 'none') return null;

  return (
    <View
      style={[
        styles.bar,
        { backgroundColor: colors.bg.surface, borderTopColor: colors.border.default, paddingBottom: Math.max(insets.bottom, space.sm) },
      ]}
      accessibilityRole="tablist"
    >
      {state.routes.map((route, index) => {
        const tab = TABS[route.name as keyof typeof TABS];
        if (!tab) return null;
        const focused = state.index === index;
        const color = focused ? colors.accent.text : colors.text.secondary;
        const Icon = tab.icon;
        return (
          <Pressable
            key={route.key}
            accessibilityRole="tab"
            accessibilityState={{ selected: focused }}
            accessibilityLabel={tab.label}
            onPress={() => {
              const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
              if (!focused && !event.defaultPrevented) navigateToTab(route.key);
            }}
            style={styles.tab}
            testID={`tab-${route.name}`}
          >
            <Icon size={26} color={color} strokeWidth={focused ? 2.4 : 2} />
            <AppText variant="bodySm" weight={focused ? fontFamily.bold : fontFamily.medium} color={color}>
              {tab.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: 'row', borderTopWidth: 1, paddingTop: space.md },
  tab: { flex: 1, alignItems: 'center', gap: space.xs, minHeight: 52, justifyContent: 'center' },
});
