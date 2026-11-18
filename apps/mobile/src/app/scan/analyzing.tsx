import { Image } from 'expo-image';
import { router, useLocalSearchParams } from 'expo-router';
import { CircleAlert, RotateCw, Search } from 'lucide-react-native';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { recognizeImage } from '@/api/recognition';
import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppHeader, goBackOr } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { DemoBadge, DemoBox } from '@/components/DemoBadge';
import { InvalidLink } from '@/components/InvalidLink';
import { PackageIllustration } from '@/components/illustrations';
import { ProgressBar } from '@/components/LoadingState';
import { Screen } from '@/components/Screen';
import { StateView } from '@/components/StateView';
import type { DemoRecognitionStatus } from '@/features/recognition/demoRecognition';
import { recognitionErrorText } from '@/features/recognition/presentation';
import { discardSession, getSession, releaseImage, setResult } from '@/features/recognition/session';
import { ApiError } from '@/lib/http';
import { firstParam } from '@/lib/params';
import { useTheme } from '@/theme/ThemeProvider';
import { palette, radius, space } from '@/theme/tokens';

const DEMO_STEPS = ['Ambalajdaki metin okunuyor', 'Olası ürünlerle karşılaştırılıyor', 'Resmi ürün belgeleri aranıyor'];
const REAL_STEPS = ['Fotoğraf MediLens sunucusuna gönderiliyor', 'Ambalajdaki metin okunuyor (OCR)', 'Katalogdaki ürünlerle karşılaştırılıyor'];
const SCENARIOS: { status: DemoRecognitionStatus; label: string }[] = [
  { status: 'matched', label: 'Eşleşme' },
  { status: 'needsConfirmation', label: 'Onay gerekli' },
  { status: 'notFound', label: 'Tanınamadı' },
];

function Preview({ uri }: { uri: string | null }) {
  const { colors } = useTheme();
  return (
    <View style={styles.preview}>
      {uri ? (
        <Image source={{ uri }} style={styles.image} contentFit="cover" accessibilityLabel="Fotoğrafınızın önizlemesi" />
      ) : (
        <View style={[styles.illustration, { backgroundColor: colors.camera.control }]}>
          <PackageIllustration width={170} tilt={-3} />
          <View style={[styles.scanLine, { backgroundColor: palette.teal500 }]} />
        </View>
      )}
    </View>
  );
}

function Steps({ steps, cycling }: { steps: string[]; cycling: boolean }) {
  const { colors, reduceMotion } = useTheme();
  const [activeStep, setActiveStep] = useState(0);
  useEffect(() => {
    if (reduceMotion || !cycling) return;
    const timer = setInterval(() => setActiveStep((step) => (step + 1) % steps.length), 1200);
    return () => clearInterval(timer);
  }, [reduceMotion, cycling, steps.length]);
  return (
    <AppCard style={styles.steps}>
      {steps.map((step, index) => {
        const active = !cycling || index === activeStep || reduceMotion;
        return (
          <View key={step} style={styles.step}>
            <View style={[styles.dot, active ? { backgroundColor: colors.accent.graphic } : { borderColor: colors.border.strong, borderWidth: 2 }]} />
            <AppText variant="body" color={active ? colors.text.primary : colors.text.secondary}>
              {step}
            </AppText>
          </View>
        );
      })}
    </AppCard>
  );
}

/** 04 · Tanıma Sürüyor — demo: the user picks the simulated outcome. */
function DemoAnalyzing({ sessionId, imageUri }: { sessionId: string | null; imageUri: string | null }) {
  const { colors } = useTheme();
  const pick = (status: DemoRecognitionStatus) => {
    discardSession(sessionId); // the demo never analyses or uploads the photo
    router.replace({ pathname: '/scan/result', params: { status } });
  };
  return (
    <Screen header={<AppHeader title="Tanıma" right={<DemoBadge />} />}>
      <Preview uri={imageUri} />
      <View style={styles.progress}>
        <ProgressBar />
      </View>
      <AppText variant="h1" align="center" accessibilityRole="header" style={styles.title}>
        İlacınız inceleniyor...
      </AppText>
      <AppText variant="body" color={colors.text.secondary} align="center">
        Demo · gerçek görüntü analizi yapılmıyor.
      </AppText>
      <Steps steps={DEMO_STEPS} cycling />
      <View style={styles.demo}>
        <DemoBox title="Demo · sonuç senaryosu seçin">
          {SCENARIOS.map(({ status, label }) => (
            <AppButton key={status} label={label} variant="secondary" size="sm" style={styles.scenario} onPress={() => pick(status)} testID={`scenario-${status}`} />
          ))}
        </DemoBox>
      </View>
      <AppButton
        label="İptal"
        variant="secondary"
        onPress={() => {
          discardSession(sessionId);
          goBackOr('/');
        }}
        style={styles.cancel}
      />
    </Screen>
  );
}

type RealState = { phase: 'running' } | { phase: 'error'; error: unknown };

/** 04 · Tanıma Sürüyor — real: uploads the photo, OCR + catalogue matching on the backend. */
function RealAnalyzing({ sessionId }: { sessionId: string }) {
  const { colors } = useTheme();
  const [state, setState] = useState<RealState>({ phase: 'running' });
  const [attempt, setAttempt] = useState(0);
  const completedRef = useRef(false);
  const [imageUri] = useState(() => getSession(sessionId)?.image?.uri ?? null);

  useEffect(() => {
    const image = getSession(sessionId)?.image;
    if (!image) return;
    const controller = new AbortController();
    recognizeImage(image, { signal: controller.signal })
      .then((result) => {
        if (controller.signal.aborted) return;
        completedRef.current = true;
        setResult(sessionId, result);
        releaseImage(sessionId); // the temporary photo is no longer needed
        router.replace({ pathname: '/scan/result', params: { session: sessionId } });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || (error instanceof ApiError && error.code === 'aborted')) return;
        setState({ phase: 'error', error });
      });
    return () => controller.abort();
  }, [sessionId, attempt]);

  // Leaving the screen before a result: cancel (above) and drop the photo.
  useEffect(
    () => () => {
      if (!completedRef.current) discardSession(sessionId);
    },
    [sessionId],
  );

  if (state.phase === 'error') {
    const text = recognitionErrorText(state.error);
    return (
      <Screen header={<AppHeader title="Tanıma" />}>
        <StateView
          icon={CircleAlert}
          tone="error"
          title={text.title}
          description={text.description}
          primaryAction={
            text.retryable
              ? {
                  label: 'Tekrar dene',
                  onPress: () => {
                    setState({ phase: 'running' });
                    setAttempt((value) => value + 1);
                  },
                }
              : { label: 'Yeni fotoğraf çek', onPress: () => router.replace('/scan') }
          }
          secondaryAction={{ label: 'Adıyla ara', onPress: () => router.replace('/search') }}
          testID="recognition-error"
        />
        {text.retryable ? (
          <AppButton label="Yeni fotoğraf çek" icon={RotateCw} variant="text" onPress={() => router.replace('/scan')} />
        ) : (
          <AppButton label="Barkod tara" icon={Search} variant="text" onPress={() => router.replace('/barcode')} />
        )}
      </Screen>
    );
  }

  return (
    <Screen header={<AppHeader title="Tanıma" />}>
      <Preview uri={imageUri} />
      <View style={styles.progress}>
        <ProgressBar />
      </View>
      <AppText variant="h1" align="center" accessibilityRole="header" style={styles.title} testID="recognition-running">
        İlacınız inceleniyor...
      </AppText>
      <AppText variant="body" color={colors.text.secondary} align="center">
        Ambalajdaki metin okunuyor ve katalogla karşılaştırılıyor. Fotoğraf saklanmaz.
      </AppText>
      <Steps steps={REAL_STEPS} cycling={false} />
      <AppButton label="İptal" variant="secondary" onPress={() => router.replace('/scan')} style={styles.cancel} testID="recognition-cancel" />
    </Screen>
  );
}

export default function AnalyzingScreen() {
  const params = useLocalSearchParams<{ session?: string }>();
  const sessionId = firstParam(params.session) ?? null;
  if (sessionId === null) return <DemoAnalyzing sessionId={null} imageUri={null} />;
  const session = getSession(sessionId);
  if (!session) {
    return (
      <Screen header={<AppHeader title="Tanıma" />}>
        <InvalidLink />
      </Screen>
    );
  }
  if (session.mode === 'demo') return <DemoAnalyzing sessionId={sessionId} imageUri={session.image?.uri ?? null} />;
  return <RealAnalyzing sessionId={sessionId} />;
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
