import type { LucideIcon } from 'lucide-react-native';
import { ChevronDown } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { useEffect, useState } from 'react';
import { Animated, Pressable, StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, motion, radius, space } from '@/theme/tokens';

type InfoAccordionProps = {
  title: string;
  icon: LucideIcon;
  tone?: 'default' | 'warning';
  defaultOpen?: boolean;
  children: ReactNode;
  testID?: string;
};

/** Collapsible section (design: header ≥ 60 px, chevron rotates 180° in 220 ms). */
export function InfoAccordion({ title, icon: Icon, tone = 'default', defaultOpen = false, children, testID }: InfoAccordionProps) {
  const { colors, reduceMotion } = useTheme();
  const [open, setOpen] = useState(defaultOpen);
  const [rotation] = useState(() => new Animated.Value(defaultOpen ? 1 : 0));

  useEffect(() => {
    const target = open ? 1 : 0;
    if (reduceMotion) rotation.setValue(target);
    else Animated.timing(rotation, { toValue: target, duration: motion.base, useNativeDriver: true }).start();
  }, [open, reduceMotion, rotation]);

  const iconColors =
    tone === 'warning'
      ? { bg: colors.status.warning.bg, fg: colors.status.warning.fg }
      : { bg: colors.accent.soft, fg: colors.accent.text };

  return (
    <AppCard padded={false} testID={testID}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={title}
        accessibilityState={{ expanded: open }}
        onPress={() => setOpen((value) => !value)}
        style={styles.header}
      >
        <View style={[styles.iconBox, { backgroundColor: iconColors.bg }]}>
          <Icon size={22} color={iconColors.fg} strokeWidth={2} />
        </View>
        <AppText variant="title" weight={fontFamily.semibold} style={styles.title}>
          {title}
        </AppText>
        <Animated.View
          style={{
            transform: [{ rotate: rotation.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '180deg'] }) }],
          }}
        >
          <ChevronDown size={22} color={colors.text.secondary} />
        </Animated.View>
      </Pressable>
      {open ? <View style={styles.content}>{children}</View> : null}
    </AppCard>
  );
}

const styles = StyleSheet.create({
  header: {
    minHeight: 60,
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.md,
    paddingHorizontal: space.lg,
    paddingVertical: space.md,
  },
  iconBox: { width: 44, height: 44, borderRadius: radius.md - 2, alignItems: 'center', justifyContent: 'center' },
  title: { flex: 1, fontSize: 18, lineHeight: 24 },
  content: { paddingHorizontal: space.lg, paddingBottom: space.lg, gap: space.md },
});
