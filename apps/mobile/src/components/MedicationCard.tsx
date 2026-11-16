import { ChevronRight, Circle, CircleCheck } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { useTheme } from '@/theme/ThemeProvider';
import { space } from '@/theme/tokens';

type MedicationCardProps = {
  name: string;
  /** e.g. "Etken madde: Fiktivol" or the manufacturer for search results. */
  subtitle?: string | null;
  form?: string;
  strength?: string;
  note?: string;
  onPress?: () => void;
  /** Radio mode (recognition candidates). */
  selectable?: boolean;
  selected?: boolean;
  testID?: string;
};

/** Medication / product card (design: r18 · p16 · strength chip navy, form chip subtle). */
export function MedicationCard({
  name,
  subtitle,
  form,
  strength,
  note,
  onPress,
  selectable = false,
  selected = false,
  testID,
}: MedicationCardProps) {
  const { colors } = useTheme();
  const label = [name, subtitle, form, strength, note].filter(Boolean).join(', ');
  return (
    <AppCard
      onPress={onPress}
      selected={selected}
      radiusSize="lg"
      accessibilityRole={selectable ? 'radio' : 'button'}
      accessibilityLabel={label}
      testID={testID}
    >
      <View style={[styles.row, selectable && styles.rowTop]}>
        {selectable ? (
          selected ? (
            <CircleCheck size={28} color={colors.accent.fill} strokeWidth={2} />
          ) : (
            <Circle size={28} color={colors.border.strong} strokeWidth={2} />
          )
        ) : null}
        <View style={styles.body}>
          <AppText variant="title" style={styles.name}>
            {name}
          </AppText>
          {subtitle ? (
            <AppText variant="bodySm" color={colors.text.secondary}>
              {subtitle}
            </AppText>
          ) : null}
          {form || strength ? (
            <View style={styles.chips}>
              {form ? <Chip label={form} tone="subtle" /> : null}
              {strength ? <Chip label={strength} tone="strength" /> : null}
            </View>
          ) : null}
          {note ? (
            <AppText variant="caption" color={colors.text.muted}>
              {note}
            </AppText>
          ) : null}
        </View>
        {onPress && !selectable ? <ChevronRight size={22} color={colors.text.secondary} /> : null}
      </View>
    </AppCard>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  rowTop: { alignItems: 'flex-start' },
  body: { flex: 1, gap: space.xs + 2 },
  name: { fontSize: 18, lineHeight: 24 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm, marginTop: space.xs },
});
