import { router, useLocalSearchParams } from 'expo-router';
import { Box, Check, FileText, Info, RotateCw, ScanBarcode, Search, Sparkles, Unlink } from 'lucide-react-native';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppHeader, goBackOr } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { DemoBadge } from '@/components/DemoBadge';
import { NotRecognizedIllustration, PackageIllustration } from '@/components/illustrations';
import { MedicationCard } from '@/components/MedicationCard';
import { RecognitionStatus } from '@/components/RecognitionStatus';
import { Screen } from '@/components/Screen';
import { StateView } from '@/components/StateView';
import {
  DEMO_CANDIDATES,
  DEMO_MATCH,
  NOT_FOUND_REASONS,
  RECOGNITION_STATUSES,
} from '@/features/recognition/demoRecognition';
import type { DemoCandidate } from '@/features/recognition/demoRecognition';
import { parseEnum } from '@/lib/params';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

function openDemoProduct(candidate: DemoCandidate) {
  router.replace({ pathname: '/product/[id]', params: { id: candidate.productId, source: 'demo' } });
}

function DetailRow({ label, value, last = false }: { label: string; value: string; last?: boolean }) {
  const { colors } = useTheme();
  return (
    <View style={[styles.detailRow, !last && { borderBottomColor: colors.border.default, borderBottomWidth: 1 }]}>
      <AppText variant="body" color={colors.text.secondary}>
        {label}
      </AppText>
      <AppText variant="body" weight={fontFamily.semibold} style={styles.detailValue} align="right">
        {value}
      </AppText>
    </View>
  );
}

function ConfirmProduct({ candidate, onClose }: { candidate: DemoCandidate | null; onClose: () => void }) {
  const { colors } = useTheme();
  return (
    <ConfirmDialog
      visible={candidate !== null}
      title="Bu ilacı onaylıyor musunuz?"
      primaryLabel="Onayla"
      onPrimary={() => candidate && openDemoProduct(candidate)}
      onDismiss={onClose}
    >
      <AppText variant="bodySm" color={colors.text.secondary}>
        <AppText variant="bodySm" weight={fontFamily.semibold}>
          {candidate?.name}
        </AppText>{' '}
        için (kurgusal) demo bilgileri gösterilecek. Kutunuzdaki güç ve formla aynı olduğundan emin olun.
      </AppText>
    </ConfirmDialog>
  );
}

function Matched() {
  const { colors } = useTheme();
  const [confirming, setConfirming] = useState<DemoCandidate | null>(null);
  return (
    <>
      <RecognitionStatus
        status="matched"
        title="Eşleşme bulundu (demo)"
        description="Demo senaryosu: ambalajdaki ad, form ve güç tek bir kurgusal ürünle eşleşmiş gibi gösteriliyor. Gerçek tanıma yapılmadı."
      />
      <AppCard style={styles.section}>
        <View style={styles.overlineRow}>
          <Sparkles size={18} color={colors.accent.text} />
          <AppText variant="overline" color={colors.accent.text}>
            Demo · simüle tanıma
          </AppText>
        </View>
        <AppText variant="h1" style={styles.productTitle}>
          {DEMO_MATCH.name}
        </AppText>
        <View style={styles.images}>
          <View style={styles.imageCol}>
            <View style={[styles.imageBox, { backgroundColor: colors.camera.control }]}>
              <PackageIllustration width={120} tilt={-3} lines={1} />
            </View>
            <AppText variant="bodySm" color={colors.text.secondary}>
              Sizin fotoğrafınız (simüle)
            </AppText>
          </View>
          <View style={styles.imageCol}>
            <View style={[styles.imageBox, { backgroundColor: colors.bg.subtle, borderColor: colors.border.default, borderWidth: 1 }]}>
              <Box size={28} color={colors.text.secondary} />
              <AppText variant="bodySm" color={colors.text.secondary}>
                [Ambalaj görseli]
              </AppText>
            </View>
            <AppText variant="bodySm" color={colors.text.secondary}>
              Kayıtlı ambalaj
            </AppText>
          </View>
        </View>
        <DetailRow label="Etken madde" value={DEMO_MATCH.ingredient} />
        <DetailRow label="Farmasötik form" value={DEMO_MATCH.form} />
        <DetailRow label="Güç" value={DEMO_MATCH.strength} last />
      </AppCard>
      <AppCard style={styles.section}>
        <View style={styles.officialRow}>
          <View style={[styles.officialIcon, { backgroundColor: colors.bg.subtle }]}>
            <FileText size={24} color={colors.text.heading} />
          </View>
          <View style={styles.flex}>
            <AppText variant="overline">Resmi bilgi</AppText>
            <AppText variant="body" color={colors.text.secondary}>
              Onayladığınızda bilgiler KÜB ve Kullanma Talimatı belgelerinden gösterilir (demo: kurgusal belgeler).
            </AppText>
          </View>
        </View>
      </AppCard>
      <View style={styles.actions}>
        <AppButton label="Evet, bu benim ilacım" icon={Check} onPress={() => setConfirming(DEMO_MATCH)} testID="confirm-match" />
        <AppButton
          label="Hayır, farklı bir ilaç"
          variant="secondary"
          onPress={() => router.setParams({ status: 'needsConfirmation' })}
        />
      </View>
      <ConfirmProduct candidate={confirming} onClose={() => setConfirming(null)} />
    </>
  );
}

function NeedsConfirmation() {
  const { colors } = useTheme();
  const [selected, setSelected] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<DemoCandidate | null>(null);
  const chosen = DEMO_CANDIDATES.find((candidate) => candidate.productId === selected) ?? null;
  return (
    <>
      <RecognitionStatus
        status="needsConfirmation"
        title="Onayınız gerekiyor"
        description="Birden fazla olası ürün bulundu (demo). Bu sonuç doğrulanmış değildir; kutunuzdaki ürünü seçin."
      />
      <View style={[styles.overlineRow, styles.section]}>
        <Sparkles size={18} color={colors.accent.text} />
        <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
          Demo · olası ürünler (kurgusal)
        </AppText>
      </View>
      <View accessibilityRole="radiogroup" accessibilityLabel="Olası ürünler" style={styles.candidates}>
        {DEMO_CANDIDATES.map((candidate) => (
          <MedicationCard
            key={candidate.productId}
            name={candidate.name}
            subtitle={`Etken madde: ${candidate.ingredient}`}
            form={candidate.form}
            strength={candidate.strength}
            selectable
            selected={selected === candidate.productId}
            onPress={() => setSelected(candidate.productId)}
            testID={`candidate-${candidate.strength}`}
          />
        ))}
      </View>
      <View style={styles.tip}>
        <Info size={20} color={colors.text.secondary} />
        <AppText variant="bodySm" color={colors.text.secondary} style={styles.flex}>
          İpucu: Kutunun ön yüzündeki güç (mg) ve farmasötik form bilgisini karşılaştırın.
        </AppText>
      </View>
      <View style={styles.actions}>
        <AppButton
          label={chosen ? 'Seçimi onayla' : 'Bir ürün seçin'}
          disabled={!chosen}
          onPress={() => setConfirming(chosen)}
          testID="confirm-candidate"
        />
        <AppButton label="Hiçbiri değil" variant="secondary" onPress={() => router.setParams({ status: 'notFound' })} />
      </View>
      <ConfirmProduct candidate={confirming} onClose={() => setConfirming(null)} />
    </>
  );
}

function NotFound() {
  const { colors } = useTheme();
  return (
    <>
      <View style={styles.notFoundTop}>
        <NotRecognizedIllustration />
        <AppText variant="h1" align="center" accessibilityRole="header">
          İlaç tanınamadı
        </AppText>
        <AppText variant="body" color={colors.text.secondary} align="center" accessibilityLiveRegion="polite">
          Fotoğraftaki ürünü güvenle eşleştiremedik. Emin olmadığımız bir sonucu göstermiyoruz. (Demo senaryosu)
        </AppText>
      </View>
      <AppCard style={styles.section}>
        <AppText variant="title" weight={fontFamily.bold}>
          Olası nedenler
        </AppText>
        <View style={styles.reasons}>
          {NOT_FOUND_REASONS.map((reason) => (
            <View key={reason} style={styles.reason}>
              <View style={[styles.bullet, { backgroundColor: colors.text.secondary }]} />
              <AppText variant="body" style={styles.flex}>
                {reason}
              </AppText>
            </View>
          ))}
        </View>
      </AppCard>
      <View style={[styles.actions, styles.notFoundActions]}>
        <AppButton label="Tekrar Tara" icon={RotateCw} onPress={() => router.replace('/scan')} testID="rescan" />
        <View style={styles.twoButtons}>
          <AppButton label="Barkod Tara" icon={ScanBarcode} variant="secondary" size="md" style={styles.flex} onPress={() => router.push('/barcode')} />
          <AppButton label="Adıyla Ara" icon={Search} variant="secondary" size="md" style={styles.flex} onPress={() => router.push('/search')} />
        </View>
      </View>
    </>
  );
}

/** 05a/05b/05c · Tanıma Sonucu (always demo; status from the route parameter). */
export default function ResultScreen() {
  const params = useLocalSearchParams<{ status?: string }>();
  const status = parseEnum(params.status, RECOGNITION_STATUSES);

  return (
    <Screen
      header={
        <AppHeader
          title="Tanıma Sonucu"
          back={status === 'notFound' ? 'close' : 'back'}
          onBack={() => goBackOr('/')}
          right={<DemoBadge />}
        />
      }
    >
      {status === 'matched' ? <Matched /> : null}
      {status === 'needsConfirmation' ? <NeedsConfirmation /> : null}
      {status === 'notFound' ? <NotFound /> : null}
      {status === null ? (
        <StateView
          icon={Unlink}
          title="Geçersiz bağlantı"
          description="Bu tanıma sonucu bağlantısı tanınmadı."
          primaryAction={{ label: 'Tekrar Tara', onPress: () => router.replace('/scan') }}
        />
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  section: { marginTop: space.lg },
  overlineRow: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  productTitle: { marginTop: space.md },
  images: { flexDirection: 'row', gap: space.md, marginVertical: space.lg },
  imageCol: { flex: 1, gap: space.sm },
  imageBox: { height: 92, borderRadius: radius.lg, alignItems: 'center', justifyContent: 'center', gap: space.xs, overflow: 'hidden' },
  detailRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: space.md, gap: space.md },
  detailValue: { flex: 1 },
  officialRow: { flexDirection: 'row', gap: space.lg, alignItems: 'center' },
  officialIcon: { width: 44, height: 44, borderRadius: radius.md - 2, alignItems: 'center', justifyContent: 'center' },
  actions: { gap: space.md, marginTop: space.xl },
  candidates: { gap: space.md, marginTop: space.md },
  tip: { flexDirection: 'row', gap: space.sm, marginTop: space.lg },
  notFoundTop: { alignItems: 'center', gap: space.md, marginTop: space.xxl },
  reasons: { gap: space.sm, marginTop: space.md },
  reason: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  bullet: { width: 6, height: 6, borderRadius: 3 },
  notFoundActions: { marginTop: space.x3 },
  twoButtons: { flexDirection: 'row', gap: space.md },
  flex: { flex: 1 },
});
