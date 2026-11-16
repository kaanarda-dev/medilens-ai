import type { ReactNode } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, View } from 'react-native';
import type { StyleProp, ViewStyle } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { Edge } from 'react-native-safe-area-context';

import { useTheme } from '@/theme/ThemeProvider';
import { layout } from '@/theme/tokens';

type ScreenProps = {
  children: ReactNode;
  /** Scrollable content (default). Use false for screens that manage their own layout. */
  scroll?: boolean;
  header?: ReactNode;
  footer?: ReactNode;
  background?: string;
  edges?: Edge[];
  padded?: boolean;
  keyboardAvoiding?: boolean;
  contentStyle?: StyleProp<ViewStyle>;
  testID?: string;
};

/** Safe-area aware screen container with optional scrolling and keyboard avoidance. */
export function Screen({
  children,
  scroll = true,
  header,
  footer,
  background,
  edges = ['top', 'bottom'],
  padded = true,
  keyboardAvoiding = false,
  contentStyle,
  testID,
}: ScreenProps) {
  const { colors } = useTheme();
  const padding = padded ? { paddingHorizontal: layout.screenPadding } : null;
  const body = scroll ? (
    <ScrollView
      contentContainerStyle={[styles.scrollContent, padding, contentStyle]}
      keyboardShouldPersistTaps="handled"
      showsVerticalScrollIndicator={false}
    >
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.fill, padding, contentStyle]}>{children}</View>
  );

  const content = (
    <>
      {header}
      {body}
      {footer ? <View style={padding}>{footer}</View> : null}
    </>
  );

  return (
    <SafeAreaView
      edges={edges}
      style={[styles.fill, { backgroundColor: background ?? colors.bg.base }]}
      testID={testID}
    >
      {keyboardAvoiding ? (
        <KeyboardAvoidingView
          style={styles.fill}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          {content}
        </KeyboardAvoidingView>
      ) : (
        content
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  scrollContent: { paddingBottom: 32, flexGrow: 1 },
});
