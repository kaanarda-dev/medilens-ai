import { router } from 'expo-router';
import { Keyboard as KeyboardIcon, ScanBarcode, X, Zap } from 'lucide-react-native';
import { useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';

import type { ProductDetailResponse } from '@/api/types';
import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { CameraOverlay } from '@/components/CameraOverlay';
import { Chip } from '@/components/Chip';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { IconButton } from '@/components/IconButton';
import { DataMatrixIllustration } from '@/components/illustrations';
import { Screen } from '@/components/Screen';
import { Segmented } from '@/components/Segmented';
import { WarningCard } from '@/components/WarningCard';
import { goBackOr } from '@/components/AppHeader';
import { useCatalog } from '@/data/catalog';
import { DEMO_GTIN } from '@/data/demo/demoData';
import { normalizeGtin } from '@/data/gtin';
import { ApiError } from '@/lib/http';
import { useSettings } from '@/settings/SettingsProvider';
import type { DataMode } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, fontFamily, palette, radius, space, type } from '@/theme/tokens';

type Found = { product: ProductDetailResponse; mode: DataMode; gtin: string };

const AUTHENTICITY_NOTE =
  'Barkod okuma, ürünün orijinal olduğunu doğrulamaz ve İlaç Takip Sistemi (İTS) sorgusu değildir.';

/** 07 · Barkod Tarayıcı. Camera decoding is not implemented: "Demo" read + real manual lookup. */
export default function BarcodeScreen() {
  const { colors } = useTheme();
  const { settings } = useSettings();
  const demoCatalog = useCatalog('demo');
  const activeCatalog = useCatalog(settings.dataMode);

  const [found, setFound] = useState<Found | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [gtinInput, setGtinInput] = useState('');
  const [manualMessage, setManualMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const demoRead = async () => {
    setBusy(true);
    try {
      const product = await demoCatalog.getProductByGtin(DEMO_GTIN);
      setFound({ product, mode: 'demo', gtin: DEMO_GTIN });
    } finally {
      setBusy(false);
    }
  };

  const lookupManual = async () => {
    const result = normalizeGtin(gtinInput);
    if (!result.ok) {
      setManualMessage(result.message);
      return;
    }
    setBusy(true);
    setManualMessage(null);
    try {
      const product = await activeCatalog.getProductByGtin(result.value);
      setManualOpen(false);
      setFound({ product, mode: activeCatalog.mode, gtin: result.value });
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setManualMessage('Bu GTIN ile kayıtlı bir ürün bulunamadı.');
      } else if (error instanceof ApiError && error.status === 422) {
        setManualMessage('GTIN geçersiz.');
      } else {
        setManualMessage('Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.');
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <Screen scroll={false} background={colors.camera.bg} padded={false}>
      <View style={styles.header}>
        <IconButton icon={X} label="Kapat" tone="overlay" onPress={() => goBackOr('/')} testID="barcode-close" />
        <View style={styles.headerTitle}>
          <AppText variant="h2" color={colors.camera.text} align="center" accessibilityRole="header">
            Barkod Tara
          </AppText>
          <AppText variant="bodySm" color={colors.camera.textSecondary} align="center">
            Demo · kamera görüntüsü simüle
          </AppText>
        </View>
        <IconButton icon={Zap} label="Flaş" tone="overlay" disabled accessibilityHint="Gerçek kamera kullanılmadığı için flaş kapalıdır" />
      </View>

      <View style={styles.segment}>
        <Segmented
          appearance="dark"
          accessibilityLabel="Tarama türü"
          value="barcode"
          onChange={(value) => value === 'package' && router.replace('/scan')}
          options={[
            { value: 'package', label: 'Kutu' },
            { value: 'barcode', label: 'Barkod' },
          ]}
        />
      </View>

      <View style={styles.viewfinder}>
        <CameraOverlay mode="barcode">
          <View style={[styles.code, { backgroundColor: palette.paper }]}>
            <DataMatrixIllustration size={140} />
          </View>
        </CameraOverlay>
        <View style={styles.chips}>
          <Chip label="GS1 DataMatrix (Karekod)" tone="accent" />
          <Chip label="EAN-13" tone="subtle" />
        </View>
        <AppText variant="title" weight={fontFamily.bold} color={colors.camera.text} align="center" style={styles.instruction}>
          Karekodu çerçevenin ortasına getirin.
        </AppText>
        <AppText variant="bodySm" color={colors.camera.textSecondary} align="center">
          Karekod genellikle kutunun yan yüzündedir. Telefonu 10–20 cm uzakta sabit tutun.
        </AppText>
      </View>

      <View style={styles.bottom}>
        <AppButton label="Demo: Kodu okut" variant="hero" loading={busy && !manualOpen} onPress={demoRead} testID="barcode-demo-read" />
        <AppButton
          label="Barkodu elle gir"
          icon={KeyboardIcon}
          variant="camera"
          onPress={() => {
            setManualMessage(null);
            setManualOpen(true);
          }}
          testID="barcode-manual"
        />
      </View>

      <ConfirmDialog
        visible={manualOpen}
        variant="sheet"
        title="Barkodu elle girin"
        primaryLabel="Ürünü bul"
        secondaryLabel="Vazgeç"
        primaryDisabled={busy || gtinInput.trim().length === 0}
        onPrimary={lookupManual}
        onDismiss={() => setManualOpen(false)}
      >
        <AppText variant="bodySm" color={colors.text.secondary}>
          Kutudaki 8, 12, 13 veya 14 haneli numarayı girin.{' '}
          {settings.dataMode === 'api'
            ? 'MediLens veri tabanında aranır.'
            : `Demo kataloğunda aranır (örnek: ${DEMO_GTIN.slice(1)}).`}
        </AppText>
        <TextInput
          value={gtinInput}
          onChangeText={(text) => setGtinInput(text.replace(/[^0-9]/g, ''))}
          keyboardType="number-pad"
          maxLength={14}
          placeholder="GTIN (8–14 hane)"
          placeholderTextColor={colors.text.muted}
          accessibilityLabel="GTIN numarası"
          maxFontSizeMultiplier={MAX_FONT_SCALE}
          style={[type.body, styles.input, { borderColor: colors.border.strong, color: colors.text.primary, backgroundColor: colors.bg.base }]}
          testID="gtin-input"
        />
        {manualMessage ? (
          <AppText variant="bodySm" color={colors.status.error.fg} accessibilityRole="alert" testID="gtin-message">
            {manualMessage}
          </AppText>
        ) : null}
        <AppText variant="caption" color={colors.text.secondary}>
          {AUTHENTICITY_NOTE}
        </AppText>
      </ConfirmDialog>

      <ConfirmDialog
        visible={found !== null}
        variant="sheet"
        title={found?.mode === 'demo' ? 'Barkod okundu (demo)' : 'Ürün bulundu'}
        primaryLabel="Ürün bilgisini aç"
        secondaryLabel="Kapat"
        onPrimary={() => {
          if (!found) return;
          setFound(null);
          router.push({ pathname: '/product/[id]', params: { id: found.product.id, source: found.mode } });
        }}
        onDismiss={() => setFound(null)}
      >
        {found ? (
          <View style={styles.foundBody}>
            <View style={styles.foundRow}>
              <ScanBarcode size={20} color={colors.accent.text} />
              <AppText variant="body" weight={fontFamily.semibold} style={styles.flex}>
                {found.product.brand_name} {found.product.strength} · {found.product.pharmaceutical_form}
              </AppText>
            </View>
            <AppText variant="caption" color={colors.text.secondary}>
              GTIN {found.gtin} {found.mode === 'demo' ? '· kurgusal demo kaydı' : '· MediLens veri tabanı kaydı'}
            </AppText>
            <WarningCard tone="info" inline title="Not:">
              {AUTHENTICITY_NOTE}
            </WarningCard>
          </View>
        ) : null}
      </ConfirmDialog>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.lg, paddingTop: space.lg, gap: space.sm },
  headerTitle: { flex: 1 },
  segment: { alignSelf: 'center', width: 170, marginTop: space.xl },
  viewfinder: { alignItems: 'center', marginTop: space.x3, paddingHorizontal: space.xl, gap: space.sm },
  code: { flex: 1, margin: 10, borderRadius: radius.xl, alignItems: 'center', justifyContent: 'center' },
  chips: { flexDirection: 'row', gap: space.sm, marginTop: space.lg },
  instruction: { marginTop: space.md },
  bottom: { marginTop: 'auto', paddingHorizontal: space.xl, paddingBottom: space.xl, gap: space.md },
  input: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: space.lg, minHeight: 52 },
  foundBody: { gap: space.sm },
  foundRow: { flexDirection: 'row', gap: space.sm, alignItems: 'center' },
  flex: { flex: 1 },
});
