import type { LucideIcon } from 'lucide-react-native';
import { ShieldCheck } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { useTheme } from '@/theme/ThemeProvider';
import { elevation, radius, space } from '@/theme/tokens';

type ConfirmDialogProps = {
  visible: boolean;
  title: string;
  children?: ReactNode;
  icon?: LucideIcon;
  primaryLabel: string;
  secondaryLabel?: string;
  onPrimary: () => void;
  onDismiss: () => void;
  /** Secondary button action; defaults to `onDismiss` (backdrop/back always dismiss). */
  onSecondary?: () => void;
  /** 'sheet' anchors to the bottom (r28 top, handle) — e.g. barcode result / manual entry. */
  variant?: 'dialog' | 'sheet';
  primaryDisabled?: boolean;
};

/** Confirmation dialog (r22) or bottom sheet (top r28 + handle) on a scrim. */
export function ConfirmDialog({
  visible,
  title,
  children,
  icon: Icon = ShieldCheck,
  primaryLabel,
  secondaryLabel = 'Vazgeç',
  onPrimary,
  onDismiss,
  onSecondary,
  variant = 'dialog',
  primaryDisabled = false,
}: ConfirmDialogProps) {
  const { colors } = useTheme();
  const sheet = variant === 'sheet';
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onDismiss} statusBarTranslucent>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={[styles.scrim, { backgroundColor: colors.scrim }, sheet && styles.scrimSheet]}
      >
        <Pressable style={StyleSheet.absoluteFill} onPress={onDismiss} accessibilityLabel="Kapat" />
        <View
          style={[
            sheet ? styles.sheet : styles.dialog,
            elevation.e1,
            { backgroundColor: colors.bg.surface },
          ]}
          accessibilityViewIsModal
        >
          {sheet ? <View style={[styles.handle, { backgroundColor: colors.border.strong }]} /> : null}
          {!sheet ? (
            <View style={[styles.iconBox, { backgroundColor: colors.accent.soft }]}>
              <Icon size={24} color={colors.accent.text} />
            </View>
          ) : null}
          <AppText variant="h2" accessibilityRole="header">
            {title}
          </AppText>
          {children}
          <View style={sheet ? styles.sheetActions : styles.dialogActions}>
            {sheet ? (
              <>
                <AppButton label={primaryLabel} onPress={onPrimary} disabled={primaryDisabled} />
                <AppButton label={secondaryLabel} onPress={onSecondary ?? onDismiss} variant="secondary" />
              </>
            ) : (
              <>
                <AppButton label={secondaryLabel} onPress={onSecondary ?? onDismiss} variant="secondary" size="md" style={styles.flex} />
                <AppButton label={primaryLabel} onPress={onPrimary} size="md" style={styles.flex} disabled={primaryDisabled} />
              </>
            )}
          </View>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  scrim: { flex: 1, justifyContent: 'center', padding: space.xl },
  scrimSheet: { justifyContent: 'flex-end', padding: 0 },
  dialog: { borderRadius: 22, padding: space.xxl, gap: space.md },
  sheet: {
    borderTopLeftRadius: radius.sheet,
    borderTopRightRadius: radius.sheet,
    padding: space.xxl,
    paddingTop: space.md,
    gap: space.md,
  },
  handle: { width: 40, height: 5, borderRadius: 3, alignSelf: 'center', marginBottom: space.sm },
  iconBox: { width: 44, height: 44, borderRadius: radius.md - 2, alignItems: 'center', justifyContent: 'center' },
  dialogActions: { flexDirection: 'row', gap: space.sm, marginTop: space.sm },
  sheetActions: { gap: space.sm, marginTop: space.sm },
  flex: { flex: 1 },
});
