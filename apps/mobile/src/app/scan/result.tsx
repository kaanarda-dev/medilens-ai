import { router, useLocalSearchParams } from 'expo-router';
import { Box, Check, FileText, Info, RotateCw, ScanBarcode, ScanText, Search, Sparkles, Unlink } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import type { RecognitionCandidate, RecognitionResponse } from '@/api/types';
import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppHeader, goBackOr } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { DemoBadge } from '@/components/DemoBadge';
import { InfoAccordion } from '@/components/InfoAccordion';
import { NotRecognizedIllustration, PackageIllustration } from '@/components/illustrations';
import { InvalidLink } from '@/components/InvalidLink';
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
import { MATCH_LEVEL_LABELS, NOT_RECOGNIZED_TITLE, evidenceLabels, reasonTexts } from '@/features/recognition/presentation';
import { discardSession, getSession } from '@/features/recognition/session';
import { firstParam, parseEnum } from '@/lib/params';
import type { DataMode } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

/** A product the user can confirm (demo or real). */
type Choice = { productId: string; name: string; ingredient: string; form: string; strength: string; source: DataMode };

function openProduct(choice: Choice) {
  router.replace({ pathname: '/product/[id]', params: { id: choice.productId, source: choice.source } });
}

function fromCandidate(candidate: RecognitionCandidate): Choice {
  return {
    productId: candidate.product_id,
    name: `${candidate.brand_name} ${candidate.strength} ${candidate.pharmaceutical_form}`,
    ingredient: candidate.active_ingredients.join(', ') || '—',
    form: candidate.pharmaceutical_form,
    strength: candidate.strength,
    source: 'api',
  };
}

const DEMO_CHOICES: Choice[] = DEMO_CANDIDATES.map((candidate) => ({ ...candidate, source: 'demo' }));
const DEMO_MATCH_CHOICE: Choice = { ...DEMO_MATCH, source: 'demo' };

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

function ConfirmProduct({ choice, onClose }: { choice: Choice | null; onClose: () => void }) {
  const { colors } = useTheme();
  return (
    <ConfirmDialog
      visible={choice !== null}
      title="Bu ilacı onaylıyor musunuz?"
      primaryLabel="Onayla"
      onPrimary={() => choice && openProduct(choice)}
      onDismiss={onClose}
    >
      <AppText variant="bodySm" color={colors.text.secondary}>
        <AppText variant="bodySm" weight={fontFamily.semibold}>
          {choice?.name}
        </AppText>{' '}
        {choice?.source === 'demo'
          ? 'için (kurgusal) demo bilgileri gösterilecek.'
          : 'için katalogdaki bilgiler ve doğrulanmış resmi belgeler gösterilecek.'}{' '}
        Kutunuzdaki güç ve formla aynı olduğundan emin olun.
      </AppText>
    </ConfirmDialog>
  );
}

function EvidenceChips({ candidate }: { candidate: RecognitionCandidate }) {
  return (
    <View style={styles.chips} testID={`evidence-${candidate.product_id}`}>
      {evidenceLabels(candidate.evidence).map(({ label, seen }) => (
        <Chip key={label} label={`${label}: ${seen ? 'okundu' : 'okunmadı'}`} tone={seen ? 'accent' : 'subtle'} />
      ))}
    </View>
  );
}

function OcrText({ result }: { result: RecognitionResponse }) {
  const { colors } = useTheme();
  const lines = result.ocr.lines.map((line) => line.text).filter(Boolean);
  return (
    <View style={styles.section}>
      <InfoAccordion title="Okunan metin" icon={ScanText} testID="ocr-text">
        {lines.length ? (
          lines.map((line, index) => (
            <AppText key={`${index}-${line}`} variant="body">
              {line}
            </AppText>
          ))
        ) : (
          <AppText variant="body" color={colors.text.secondary}>
            Okunabilir metin bulunamadı.
          </AppText>
        )}
        <AppText variant="caption" color={colors.text.secondary}>
          Metin, sunucuda açık kaynak Tesseract OCR ile okundu; fotoğraf ve metin saklanmaz.
        </AppText>
      </InfoAccordion>
    </View>
  );
}

function OfficialInfoCard({ demo }: { demo: boolean }) {
  const { colors } = useTheme();
  return (
    <AppCard style={styles.section}>
      <View style={styles.officialRow}>
        <View style={[styles.officialIcon, { backgroundColor: colors.bg.subtle }]}>
          <FileText size={24} color={colors.text.heading} />
        </View>
        <View style={styles.flex}>
          <AppText variant="overline">Resmi bilgi</AppText>
          <AppText variant="body" color={colors.text.secondary}>
            {demo
              ? 'Onayladığınızda bilgiler KÜB ve Kullanma Talimatı belgelerinden gösterilir (demo: kurgusal belgeler).'
              : 'Onayladığınızda yalnızca doğrulanmış KÜB ve Kullanma Talimatı belgeleri gösterilir.'}
          </AppText>
        </View>
      </View>
    </AppCard>
  );
}

// --- Shared views ------------------------------------------------------------------------------

function MatchedView({ choice, demo, candidate, onOther }: { choice: Choice; demo: boolean; candidate?: RecognitionCandidate; onOther: () => void }) {
  const { colors } = useTheme();
  const [confirming, setConfirming] = useState<Choice | null>(null);
  return (
    <>
      <RecognitionStatus
        status="matched"
        title={demo ? 'Eşleşme bulundu (demo)' : 'Olası eşleşme bulundu'}
        description={
          demo
            ? 'Demo senaryosu: ambalajdaki ad, form ve güç tek bir kurgusal ürünle eşleşmiş gibi gösteriliyor. Gerçek tanıma yapılmadı.'
            : 'Ambalajda okunan ad, güç ve form katalogdaki tek bir ürünle eşleşti. Bu bir tıbbi doğrulama değildir; kutunuzla karşılaştırıp onaylayın.'
        }
      />
      <AppCard style={styles.section}>
        <View style={styles.overlineRow}>
          <Sparkles size={18} color={colors.accent.text} />
          <AppText variant="overline" color={colors.accent.text}>
            {demo ? 'Demo · simüle tanıma' : 'Metin okuma · katalog eşleşmesi'}
          </AppText>
        </View>
        <AppText variant="h1" style={styles.productTitle} testID="matched-name">
          {choice.name}
        </AppText>
        {demo ? (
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
        ) : candidate ? (
          <View style={styles.evidenceBlock}>
            <AppText variant="bodySm" color={colors.text.secondary}>
              {MATCH_LEVEL_LABELS[candidate.match_level]}
            </AppText>
            <EvidenceChips candidate={candidate} />
          </View>
        ) : null}
        <DetailRow label="Etken madde" value={choice.ingredient} />
        <DetailRow label="Farmasötik form" value={choice.form} />
        <DetailRow label="Güç" value={choice.strength} last />
      </AppCard>
      <OfficialInfoCard demo={demo} />
      <View style={styles.actions}>
        <AppButton label="Evet, bu benim ilacım" icon={Check} onPress={() => setConfirming(choice)} testID="confirm-match" />
        <AppButton label="Hayır, farklı bir ilaç" variant="secondary" onPress={onOther} testID="reject-match" />
      </View>
      <ConfirmProduct choice={confirming} onClose={() => setConfirming(null)} />
    </>
  );
}

function CandidatesView({
  choices,
  candidates,
  demo,
  truncated,
  onNone,
}: {
  choices: Choice[];
  candidates?: RecognitionCandidate[];
  demo: boolean;
  truncated?: boolean;
  onNone: () => void;
}) {
  const { colors } = useTheme();
  const [selected, setSelected] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<Choice | null>(null);
  const chosen = choices.find((choice) => choice.productId === selected) ?? null;
  return (
    <>
      <RecognitionStatus
        status="needsConfirmation"
        title="Onayınız gerekiyor"
        description={
          demo
            ? 'Birden fazla olası ürün bulundu (demo). Bu sonuç doğrulanmış değildir; kutunuzdaki ürünü seçin.'
            : 'Birden fazla olası ürün bulundu veya ambalajdaki bilgiler eksik okundu. Hiçbir ürün otomatik seçilmedi; kutunuzdaki ürünü seçin.'
        }
      />
      <View style={[styles.overlineRow, styles.section]}>
        <Sparkles size={18} color={colors.accent.text} />
        <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
          {demo ? 'Demo · olası ürünler (kurgusal)' : 'Olası ürünler (güç ve formu karşılaştırın)'}
        </AppText>
      </View>
      <View accessibilityRole="radiogroup" accessibilityLabel="Olası ürünler" style={styles.candidates}>
        {choices.map((choice, index) => {
          const candidate = candidates?.[index];
          return (
            <View key={choice.productId} style={styles.candidate}>
              <MedicationCard
                name={choice.name}
                subtitle={`Etken madde: ${choice.ingredient}`}
                form={choice.form}
                strength={choice.strength}
                note={candidate ? MATCH_LEVEL_LABELS[candidate.match_level] : undefined}
                selectable
                selected={selected === choice.productId}
                onPress={() => setSelected(choice.productId)}
                testID={demo ? `candidate-${choice.strength}` : `candidate-${index}`}
              />
              {candidate ? <EvidenceChips candidate={candidate} /> : null}
            </View>
          );
        })}
      </View>
      {truncated ? (
        <AppText variant="caption" color={colors.text.secondary} style={styles.section}>
          Yalnızca ilk {choices.length} olası ürün gösteriliyor. Ürününüz listede yoksa adıyla arayın.
        </AppText>
      ) : null}
      <View style={styles.tip}>
        <Info size={20} color={colors.text.secondary} />
        <AppText variant="bodySm" color={colors.text.secondary} style={styles.flex}>
          İpucu: Kutunun ön yüzündeki güç (mg) ve farmasötik form bilgisini karşılaştırın.
        </AppText>
      </View>
      <View style={styles.actions}>
        <AppButton label={chosen ? 'Seçimi onayla' : 'Bir ürün seçin'} disabled={!chosen} onPress={() => setConfirming(chosen)} testID="confirm-candidate" />
        <AppButton label="Hiçbiri değil" variant="secondary" onPress={onNone} testID="none-of-these" />
      </View>
      <ConfirmProduct choice={confirming} onClose={() => setConfirming(null)} />
    </>
  );
}

function NotRecognizedView({ reasons, demo }: { reasons: string[]; demo: boolean }) {
  const { colors } = useTheme();
  return (
    <>
      <View style={styles.notFoundTop}>
        <NotRecognizedIllustration />
        <AppText variant="h1" align="center" accessibilityRole="header" testID="not-recognized-title">
          {NOT_RECOGNIZED_TITLE}
        </AppText>
        <AppText variant="body" color={colors.text.secondary} align="center" accessibilityLiveRegion="polite">
          Fotoğraftaki ürünü güvenle eşleştiremedik. Emin olmadığımız bir sonucu göstermiyoruz.
          {demo ? ' (Demo senaryosu)' : ''}
        </AppText>
      </View>
      <AppCard style={styles.section}>
        <AppText variant="title" weight={fontFamily.bold}>
          Olası nedenler
        </AppText>
        <View style={styles.reasons}>
          {reasons.map((reason) => (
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
          <AppButton label="Barkod Tara" icon={ScanBarcode} variant="secondary" size="md" style={styles.flex} onPress={() => router.push('/barcode')} testID="scan-barcode-instead" />
          <AppButton label="Adıyla Ara" icon={Search} variant="secondary" size="md" style={styles.flex} onPress={() => router.push('/search')} testID="search-instead" />
        </View>
      </View>
    </>
  );
}

// --- Real result -------------------------------------------------------------------------------

function RealResult({ sessionId, result }: { sessionId: string; result: RecognitionResponse }) {
  const { colors } = useTheme();
  const initial = result.status === 'matched' ? 'matched' : result.status === 'needs_confirmation' ? 'list' : 'none';
  const [view, setView] = useState<'matched' | 'list' | 'none'>(initial);
  const choices = result.candidates.map(fromCandidate);

  // The result lives only in memory and is dropped when the user leaves this screen.
  useEffect(() => () => discardSession(sessionId), [sessionId]);

  return (
    <>
      {view === 'matched' && choices[0] ? (
        <MatchedView
          choice={choices[0]}
          candidate={result.candidates[0]}
          demo={false}
          onOther={() => setView(choices.length > 1 ? 'list' : 'none')}
        />
      ) : null}
      {view === 'list' && choices.length ? (
        <CandidatesView choices={choices} candidates={result.candidates} demo={false} truncated={result.candidates_truncated} onNone={() => setView('none')} />
      ) : null}
      {view === 'none' || !choices.length ? (
        <NotRecognizedView reasons={reasonTexts(result.candidates.length ? 'no_catalog_match' : result.reason)} demo={false} />
      ) : null}
      <OcrText result={result} />
      <AppText variant="caption" color={colors.text.secondary} style={styles.section} testID="recognition-disclaimer">
        {result.disclaimer}
      </AppText>
    </>
  );
}

/** 05a/05b/05c · Tanıma Sonucu — real (session) or demo (status parameter). */
export default function ResultScreen() {
  const params = useLocalSearchParams<{ status?: string; session?: string }>();
  const sessionId = firstParam(params.session) ?? null;

  if (sessionId !== null) {
    const result = getSession(sessionId)?.result ?? null;
    return (
      <Screen header={<AppHeader title="Tanıma Sonucu" onBack={() => router.replace('/scan')} />}>
        {result ? <RealResult sessionId={sessionId} result={result} /> : <InvalidLink />}
      </Screen>
    );
  }
  return <DemoResult status={params.status} />;
}

function DemoResult({ status: raw }: { status?: string }) {
  const status = parseEnum(raw, RECOGNITION_STATUSES);
  return (
    <Screen
      header={
        <AppHeader title="Tanıma Sonucu" back={status === 'notFound' ? 'close' : 'back'} onBack={() => goBackOr('/')} right={<DemoBadge />} />
      }
    >
      {status === 'matched' ? (
        <MatchedView choice={DEMO_MATCH_CHOICE} demo onOther={() => router.setParams({ status: 'needsConfirmation' })} />
      ) : null}
      {status === 'needsConfirmation' ? (
        <CandidatesView choices={DEMO_CHOICES} demo onNone={() => router.setParams({ status: 'notFound' })} />
      ) : null}
      {status === 'notFound' ? <NotRecognizedView reasons={NOT_FOUND_REASONS} demo /> : null}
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
  evidenceBlock: { gap: space.sm, marginVertical: space.lg },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.xs },
  detailRow: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: space.md, gap: space.md },
  detailValue: { flex: 1 },
  officialRow: { flexDirection: 'row', gap: space.lg, alignItems: 'center' },
  officialIcon: { width: 44, height: 44, borderRadius: radius.md - 2, alignItems: 'center', justifyContent: 'center' },
  actions: { gap: space.md, marginTop: space.xl },
  candidates: { gap: space.md, marginTop: space.md },
  candidate: { gap: space.xs },
  tip: { flexDirection: 'row', gap: space.sm, marginTop: space.lg },
  notFoundTop: { alignItems: 'center', gap: space.md, marginTop: space.xxl },
  reasons: { gap: space.sm, marginTop: space.md },
  reason: { flexDirection: 'row', alignItems: 'center', gap: space.md },
  bullet: { width: 6, height: 6, borderRadius: 3 },
  notFoundActions: { marginTop: space.x3 },
  twoButtons: { flexDirection: 'row', gap: space.md },
  flex: { flex: 1 },
});
