import { ShieldCheck, ShieldAlert } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { PackageIllustration } from '@/components/illustrations';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

type Props = {
  title: string;
  ingredients: string[];
  form: string;
  strength: string;
  /** True when at least one verified, public KÜB/KT document exists. */
  hasOfficialSources: boolean;
};

/** Header card of the product detail screen (design 06 · İlaç Bilgisi). */
export function MedicationDetailHeader({ title, ingredients, form, strength, hasOfficialSources }: Props) {
  const { colors } = useTheme();
  return (
    <AppCard>
      <View style={styles.top}>
        <View style={[styles.thumb, { backgroundColor: colors.accent.soft }]}>
          <PackageIllustration width={60} />
        </View>
        <View style={styles.titleBlock}>
          <AppText variant="h2" accessibilityRole="header">
            {title}
          </AppText>
          {ingredients.length ? (
            <AppText variant="bodySm" color={colors.text.secondary}>
              Etken madde:{' '}
              <AppText variant="bodySm" weight={fontFamily.semibold}>
                {ingredients.join(', ')}
              </AppText>
            </AppText>
          ) : null}
        </View>
      </View>
      <View style={styles.chips}>
        <Chip label={form} tone="subtle" />
        <Chip label={strength} tone="strength" />
      </View>
      <View style={[styles.divider, { backgroundColor: colors.border.default }]} />
      <View style={styles.sourceRow}>
        {hasOfficialSources ? (
          <ShieldCheck size={18} color={colors.status.success.fg} />
        ) : (
          <ShieldAlert size={18} color={colors.text.secondary} />
        )}
        <AppText
          variant="bodySm"
          weight={fontFamily.semibold}
          color={hasOfficialSources ? colors.status.success.fg : colors.text.secondary}
          style={styles.flex}
        >
          {hasOfficialSources
            ? 'Kaynak: Resmi ürün belgeleri (KÜB, KT)'
            : 'Yayımlanmış resmi belge bulunmuyor'}
        </AppText>
      </View>
    </AppCard>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row', gap: space.lg, alignItems: 'flex-start' },
  thumb: {
    width: 84,
    height: 84,
    borderRadius: radius.lg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  titleBlock: { flex: 1, gap: space.xs },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm, marginTop: space.lg },
  divider: { height: 1, marginVertical: space.lg },
  sourceRow: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  flex: { flex: 1 },
});
