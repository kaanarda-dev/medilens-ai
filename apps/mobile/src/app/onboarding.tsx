import { router } from 'expo-router';
import { ArrowRight, ShieldAlert } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { BrandMark } from '@/components/BrandMark';
import { PackageIllustration } from '@/components/illustrations';
import { Screen } from '@/components/Screen';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, palette, radius, space } from '@/theme/tokens';

const STEPS = [
  { title: 'Tarayın', text: 'kutuyu ya da barkodu kameraya gösterin.' },
  { title: 'Onaylayın', text: 'eşleşen ürünün doğru olduğunu kontrol edin.' },
  { title: 'Öğrenin', text: 'resmi belgelere dayalı bilgileri okuyun, soru sorun.' },
];

/** 01 · Karşılama (first launch). */
export default function OnboardingScreen() {
  const { colors } = useTheme();
  const { update } = useSettings();

  const start = () => {
    update({ onboardingComplete: true });
    router.replace('/');
  };

  return (
    <Screen
      footer={
        <View style={styles.footer}>
          <AppButton label="Hemen Başla" icon={ArrowRight} iconPosition="right" onPress={start} testID="onboarding-start" />
          <View style={styles.disclaimer}>
            <ShieldAlert size={20} color={colors.text.secondary} />
            <AppText variant="caption" color={colors.text.secondary} style={styles.flex}>
              MediLens AI bilgilendirme amaçlıdır; doktor veya eczacı önerisinin yerine geçmez.
            </AppText>
          </View>
        </View>
      }
    >
      <View style={styles.header}>
        <BrandMark size="lg" />
      </View>

      <View style={[styles.hero, { backgroundColor: colors.accent.soft }]}>
        <View style={styles.frame}>
          {(['tl', 'tr', 'bl', 'br'] as const).map((corner) => (
            <View key={corner} style={[styles.corner, styles[corner], { borderColor: palette.teal700 }]} />
          ))}
          <PackageIllustration width={156} barcode />
          <View style={[styles.scanLine, { backgroundColor: palette.teal500 }]} />
        </View>
      </View>

      <AppText variant="display" style={styles.title} accessibilityRole="header">
        İlacınızı Tanıyın, Bilgiye Güvenle Ulaşın.
      </AppText>
      <AppText variant="body" color={colors.text.secondary} style={styles.subtitle}>
        İlaç kutusunu tarayın, güvenilir kaynaklardan anlaşılır bilgiler edinin.
      </AppText>

      <View style={styles.steps}>
        {STEPS.map((step, index) => (
          <View key={step.title} style={styles.step}>
            <View style={[styles.stepNumber, { backgroundColor: colors.accent.soft }]}>
              <AppText variant="title" weight={fontFamily.bold} color={colors.accent.text}>
                {index + 1}
              </AppText>
            </View>
            <AppText variant="body" style={styles.flex}>
              <AppText variant="body" weight={fontFamily.bold}>
                {step.title}
              </AppText>{' '}
              — {step.text}
            </AppText>
          </View>
        ))}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { paddingTop: space.x3, paddingBottom: space.xxl },
  hero: { borderRadius: radius.xl + 8, height: 212, alignItems: 'center', justifyContent: 'center' },
  frame: { width: 204, height: 156, alignItems: 'center', justifyContent: 'center' },
  corner: { position: 'absolute', width: 28, height: 28, borderColor: palette.teal700 },
  tl: { top: 0, left: 0, borderTopWidth: 3, borderLeftWidth: 3, borderTopLeftRadius: 10 },
  tr: { top: 0, right: 0, borderTopWidth: 3, borderRightWidth: 3, borderTopRightRadius: 10 },
  bl: { bottom: 0, left: 0, borderBottomWidth: 3, borderLeftWidth: 3, borderBottomLeftRadius: 10 },
  br: { bottom: 0, right: 0, borderBottomWidth: 3, borderRightWidth: 3, borderBottomRightRadius: 10 },
  scanLine: { position: 'absolute', left: 14, right: 14, top: 102, height: 2 },
  title: { marginTop: space.x3, fontSize: 30, lineHeight: 36 },
  subtitle: { marginTop: space.md },
  steps: { marginTop: space.xxl, gap: space.lg },
  step: { flexDirection: 'row', alignItems: 'center', gap: space.lg },
  stepNumber: { width: 32, height: 32, borderRadius: radius.sm, alignItems: 'center', justifyContent: 'center' },
  footer: { gap: space.md, paddingBottom: space.sm, paddingTop: space.sm },
  disclaimer: { flexDirection: 'row', gap: space.sm, alignItems: 'flex-start' },
  flex: { flex: 1 },
});
