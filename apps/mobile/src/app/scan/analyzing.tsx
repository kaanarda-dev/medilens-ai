import { Image } from 'expo-image';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppHeader, goBackOr } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { DemoBadge, DemoBox } from '@/components/DemoBadge';
import { PackageIllustration } from '@/components/illustrations';
import { ProgressBar } from '@/components/LoadingState';
import { Screen } from '@/components/Screen';
import type { DemoRecognitionStatus } from '@/features/recognition/demoRecognition';
import { firstParam } from '@/lib/params';
import { useTheme } from '@/theme/ThemeProvider';
import { palette, radius, space } from '@/theme/tokens';

const STEPS = ['Ambalajdaki metin okunuyor', 'Olası ürünlerle karşılaştırılıyor', 'Resmi ürün belgeleri aranıyor'];
const SCENARIOS: { status: DemoRecognitionStatus; label: string }[] = [
  { status: 'matched', label: 'Eşleşme' },
  { status: 'needsConfirmation', label: 'Onay gerekli' },
  { status: 'notFound', label: 'Tanınamadı' },
];

/** Only local image URIs from the picker / camera are previewed (never remote URLs). */
function safeImageUri(value: string | undefined): string | null {
  if (!value) return null;
  return /^(file:|content:|ph:|assets-library:|blob:|data:image\/)/.test(value) ? value : null;
}

/** 04 · Tanıma Sürüyor — simulated: the user chooses the demo outcome. */
export default function AnalyzingScreen() {
  const { colors, reduceMotion } = useTheme();
  const params = useLocalSearchParams<{ imageUri?: string }>();
  const imageUri = safeImageUri(firstParam(params.imageUri));
  const [activeStep, setActiveStep] = useState(0);

  useEffect(() => {
    if (reduceMotion) return;
    const timer = setInterval(() => setActiveStep((step) => (step + 1) % STEPS.length), 1200);
    return () => clearInterval(timer);
  }, [reduceMotion]);

  return (
    <Screen header={<AppHeader title="Tanıma" right={<DemoBadge />} />}>
      <View style={styles.preview}>
        {imageUri ? (
          <Image source={{ uri: imageUri }} style={styles.image} contentFit="cover" accessibilityLabel="Seçtiğiniz fotoğrafın önizlemesi" />
        ) : (
          <View style={[styles.illustration, { backgroundColor: colors.camera.control }]}>
            <PackageIllustration width={170} tilt={-3} />
            <View style={[styles.scanLine, { backgroundColor: palette.teal500 }]} />
          </View>
        )}
      </View>
      <View style={styles.progress}>
        <ProgressBar />
      </View>

      <AppText variant="h1" align="center" accessibilityRole="header" style={styles.title}>
        İlacınız inceleniyor...
      </AppText>
      <AppText variant="body" color={colors.text.secondary} align="center">
        Demo · gerçek görüntü analizi yapılmıyor.
      </AppText>

      <AppCard style={styles.steps}>
        {STEPS.map((step, index) => {
          const active = index === activeStep || reduceMotion;
          return (
            <View key={step} style={styles.step}>
              <View
                style={[
                  styles.dot,
                  active ? { backgroundColor: colors.accent.graphic } : { borderColor: colors.border.strong, borderWidth: 2 },
                ]}
              />
              <AppText variant="body" color={active ? colors.text.primary : colors.text.secondary}>
                {step}
              </AppText>
            </View>
          );
        })}
      </AppCard>

      <View style={styles.demo}>
        <DemoBox title="Demo · sonuç senaryosu seçin">
          {SCENARIOS.map(({ status, label }) => (
            <AppButton
              key={status}
              label={label}
              variant="secondary"
              size="sm"
              style={styles.scenario}
              onPress={() => router.replace({ pathname: '/scan/result', params: { status } })}
              testID={`scenario-${status}`}
            />
          ))}
        </DemoBox>
      </View>
      <AppButton label="İptal" variant="secondary" onPress={() => goBackOr('/')} style={styles.cancel} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  preview: { alignItems: 'center', marginTop: space.xxl },
  image: { width: 220, height: 164, borderRadius: radius.xl },
  illustration: { width: 220, height: 164, borderRadius: radius.xl, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  scanLine: { position: 'absolute', left: 0, right: 0, top: 112, height: 2 },
  progress: { marginTop: space.xxl },
  title: { marginTop: space.xxl, marginBottom: space.sm },
  steps: { marginTop: space.xxl, gap: space.lg },
  step: { flexDirection: 'row', alignItems: 'center', gap: space.lg },
  dot: { width: 16, height: 16, borderRadius: 8 },
  demo: { marginTop: space.xxl },
  scenario: { flex: 1, minWidth: 96 },
  cancel: { marginTop: space.md },
});
