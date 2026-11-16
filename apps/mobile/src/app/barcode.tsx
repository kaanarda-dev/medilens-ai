import { CameraView } from 'expo-camera';
import { router, useFocusEffect } from 'expo-router';
import { CameraOff, Keyboard as KeyboardIcon, X, Zap, ZapOff } from 'lucide-react-native';
import { useCallback, useState } from 'react';
import { ActivityIndicator, StyleSheet, TextInput, View } from 'react-native';

import { goBackOr } from '@/components/AppHeader';
import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { CameraOverlay } from '@/components/CameraOverlay';
import { Chip } from '@/components/Chip';
import { ConfirmDialog } from '@/components/ConfirmDialog';
import { IconButton } from '@/components/IconButton';
import { DataMatrixIllustration } from '@/components/illustrations';
import { AUTHENTICITY_NOTE, ScanResultSheet } from '@/components/ScanResultSheet';
import { Screen } from '@/components/Screen';
import { Segmented } from '@/components/Segmented';
import { DEMO_GTIN } from '@/data/demo/demoData';
import { SUPPORTED_BARCODE_TYPES } from '@/features/barcode/gs1';
import { NOT_FOUND_TITLE } from '@/features/barcode/lookup';
import { useBarcodeScanner } from '@/features/barcode/useBarcodeScanner';
import type { ScannerStatus } from '@/features/barcode/scannerMachine';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { MAX_FONT_SCALE, fontFamily, palette, radius, space, type } from '@/theme/tokens';

const BARCODE_SETTINGS = { barcodeTypes: [...SUPPORTED_BARCODE_TYPES] };

const INSTRUCTIONS: Partial<Record<ScannerStatus, { title: string; body: string }>> = {
  idle: { title: 'Kamera hazırlanıyor…', body: 'Karekodu okumak için kamera erişimi gerekir. Görüntü kaydedilmez.' },
  requesting_permission: {
    title: 'Kamera izni bekleniyor',
    body: 'Karekodu okumak için kamera erişimi gerekir. Görüntü kaydedilmez veya gönderilmez.',
  },
  camera_unavailable: {
    title: 'Kamera başlatılamadı',
    body: 'Kamera şu anda kullanılamıyor. Yeniden başlatmayı deneyebilir veya barkodu elle girebilirsiniz.',
  },
  processing: { title: 'Ürün aranıyor…', body: 'Kod çözüldü. Ürün numarası (GTIN) katalogda aranıyor.' },
};

const SCANNING_INSTRUCTION = {
  title: 'Karekodu çerçevenin ortasına getirin.',
  body: 'Karekod genellikle kutunun yan yüzündedir. Telefonu 10–20 cm uzakta sabit tutun.',
};

/**
 * 07 · Barkod Tarayıcı — real camera (expo-camera CameraView) reading GS1 DataMatrix and EAN-13.
 * The preview lives inside the design's scan frame; everything else keeps the Claude Design
 * layout. Lookups go through the shared GTIN service (camera, manual entry and demo action).
 */
export default function BarcodeScreen() {
  const { colors } = useTheme();
  const { settings } = useSettings();
  const scanner = useBarcodeScanner(settings.dataMode);
  const { status, state, permission } = scanner;
  const flow = state.flow;

  const [manualOpen, setManualOpen] = useState(false);
  const [gtinInput, setGtinInput] = useState('');
  const [validationMessage, setValidationMessage] = useState<string | null>(null);
  const [torch, setTorch] = useState(false);
  const [cameraKey, setCameraKey] = useState(0);

  // Never leave the torch on when the screen loses focus.
  useFocusEffect(useCallback(() => () => setTorch(false), []));

  const cameraMounted = scanner.cameraAllowed && status !== 'camera_unavailable';
  const cameraLive = cameraMounted && state.camera === 'ready';
  const scanning = status === 'scanning';
  const processing = flow.status === 'processing';

  const manualFlow = flow.status !== 'ready' && flow.origin === 'manual' ? flow : null;
  const manualVisible = manualOpen && flow.status !== 'product_found';
  const resultFlow =
    flow.status === 'ready' || flow.status === 'processing' || (manualFlow && flow.status !== 'product_found')
      ? null
      : flow;

  let manualMessage = validationMessage;
  if (!manualMessage && manualFlow) {
    if (manualFlow.status === 'product_not_found') manualMessage = NOT_FOUND_TITLE;
    else if (manualFlow.status === 'network_error' || manualFlow.status === 'invalid_code') manualMessage = manualFlow.message;
  }

  const openManual = () => {
    scanner.rescan();
    setValidationMessage(null);
    setManualOpen(true);
  };

  const closeManual = () => {
    setManualOpen(false);
    scanner.rescan();
  };

  const submitManual = () => {
    setValidationMessage(scanner.submitManual(gtinInput));
  };

  const openProduct = () => {
    if (flow.status !== 'product_found') return;
    const { product, mode } = flow;
    setManualOpen(false);
    scanner.rescan();
    router.push({ pathname: '/product/[id]', params: { id: product.id, source: mode } });
  };

  const goSearch = () => {
    setManualOpen(false);
    scanner.rescan();
    router.push('/search');
  };

  const restartCamera = () => {
    scanner.restartCamera();
    setCameraKey((key) => key + 1);
  };

  const instruction =
    status === 'permission_denied'
      ? {
          title: 'Kamera izni verilmedi',
          body: permission?.canAskAgain
            ? 'Barkodu taramak için kamera iznine ihtiyaç var. Dilerseniz barkodu elle de girebilirsiniz.'
            : 'İzin daha önce reddedildi. Ayarlar’dan MediLens AI için kamerayı açabilir veya barkodu elle girebilirsiniz.',
        }
      : (INSTRUCTIONS[status] ?? SCANNING_INSTRUCTION);

  const modeLabel = settings.dataMode === 'api' ? 'MediLens veri tabanında aranır' : 'Demo kataloğunda aranır';

  return (
    <Screen scroll={false} background={colors.camera.bg} padded={false}>
      <View style={styles.header}>
        <IconButton icon={X} label="Kapat" tone="overlay" onPress={() => goBackOr('/')} testID="barcode-close" />
        <View style={styles.headerTitle}>
          <AppText variant="h2" color={colors.camera.text} align="center" accessibilityRole="header">
            Barkod Tara
          </AppText>
          <AppText variant="bodySm" color={colors.camera.textSecondary} align="center" testID="barcode-mode">
            {settings.dataMode === 'demo' ? 'Demo modu · ' : ''}
            {modeLabel}
          </AppText>
        </View>
        <IconButton
          icon={torch ? ZapOff : Zap}
          label={torch ? 'Flaşı kapat' : 'Flaşı aç'}
          tone="overlay"
          disabled={!cameraLive}
          accessibilityHint={cameraLive ? undefined : 'Kamera açık olmadığında flaş kullanılamaz'}
          onPress={() => setTorch((on) => !on)}
          testID="barcode-torch"
        />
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
        <CameraOverlay mode="barcode" animating={scanning && cameraLive}>
          <View style={[styles.preview, { backgroundColor: cameraMounted ? colors.camera.bg : palette.paper }]}>
            {cameraMounted ? (
              <CameraView
                key={cameraKey}
                style={StyleSheet.absoluteFill}
                facing="back"
                enableTorch={torch && cameraLive}
                barcodeScannerSettings={BARCODE_SETTINGS}
                onBarcodeScanned={scanning && !manualOpen ? scanner.onBarcodeScanned : undefined}
                onCameraReady={scanner.onCameraReady}
                onMountError={scanner.onCameraError}
                accessibilityLabel="Kamera önizlemesi"
                testID="barcode-camera"
              />
            ) : status === 'permission_denied' || status === 'camera_unavailable' ? (
              <View style={styles.centered} testID="barcode-camera-off">
                <CameraOff size={44} color={colors.text.muted} />
              </View>
            ) : (
              <View style={styles.centered}>
                <DataMatrixIllustration size={140} />
              </View>
            )}
            {(cameraMounted && !cameraLive) || processing || status === 'idle' || status === 'requesting_permission' ? (
              <View style={[styles.centered, { backgroundColor: colors.scrim }]}>
                <ActivityIndicator
                  color={palette.teal500}
                  size="large"
                  accessibilityLabel={processing ? 'Ürün aranıyor' : 'Kamera hazırlanıyor'}
                  testID={processing ? 'barcode-processing' : 'barcode-camera-starting'}
                />
              </View>
            ) : null}
          </View>
        </CameraOverlay>
        <View style={styles.chips}>
          <Chip label="GS1 DataMatrix (Karekod)" tone="accent" />
          <Chip label="EAN-13" tone="subtle" />
        </View>
        <AppText
          variant="title"
          weight={fontFamily.bold}
          color={colors.camera.text}
          align="center"
          style={styles.instruction}
          accessibilityLiveRegion="polite"
          testID="barcode-instruction"
        >
          {instruction.title}
        </AppText>
        <AppText variant="bodySm" color={colors.camera.textSecondary} align="center">
          {instruction.body}
        </AppText>
      </View>

      <View style={styles.bottom}>
        {status === 'permission_denied' ? (
          <AppButton
            label={permission?.canAskAgain ? 'Kamera izni ver' : 'Ayarları aç'}
            variant="hero"
            onPress={() => void scanner.askPermission()}
            testID="barcode-permission"
          />
        ) : null}
        {status === 'camera_unavailable' ? (
          <AppButton label="Kamerayı yeniden başlat" variant="hero" onPress={restartCamera} testID="barcode-camera-restart" />
        ) : null}
        {processing && !manualOpen ? (
          <AppButton label="İptal" variant="camera" onPress={scanner.cancel} testID="barcode-cancel" />
        ) : (
          <>
            <AppButton label="Barkodu elle gir" icon={KeyboardIcon} variant="camera" onPress={openManual} testID="barcode-manual" />
            <AppButton
              label="Demo: kurgusal ürün kodunu okut"
              variant="camera"
              size="md"
              onPress={() => scanner.demoRead(DEMO_GTIN)}
              accessibilityHint="Kamera kullanılmaz; demo kataloğundaki kurgusal ürün açılır"
              testID="barcode-demo-read"
            />
          </>
        )}
      </View>

      <ConfirmDialog
        visible={manualVisible}
        variant="sheet"
        title="Barkodu elle girin"
        primaryLabel="Ürünü bul"
        secondaryLabel="Vazgeç"
        primaryDisabled={processing || gtinInput.trim().length === 0}
        onPrimary={submitManual}
        onDismiss={closeManual}
      >
        <AppText variant="bodySm" color={colors.text.secondary}>
          Kutudaki 8, 12, 13 veya 14 haneli numarayı girin.{' '}
          {settings.dataMode === 'api'
            ? 'MediLens veri tabanında aranır.'
            : `Demo kataloğunda aranır (örnek: ${DEMO_GTIN.slice(1)}).`}
        </AppText>
        <TextInput
          value={gtinInput}
          onChangeText={(text) => {
            setGtinInput(text.replace(/[^0-9]/g, ''));
            setValidationMessage(null);
          }}
          keyboardType="number-pad"
          maxLength={14}
          editable={!processing}
          placeholder="GTIN (8–14 hane)"
          placeholderTextColor={colors.text.muted}
          accessibilityLabel="GTIN numarası"
          maxFontSizeMultiplier={MAX_FONT_SCALE}
          style={[type.body, styles.input, { borderColor: colors.border.strong, color: colors.text.primary, backgroundColor: colors.bg.base }]}
          testID="gtin-input"
        />
        {processing ? <ActivityIndicator color={colors.accent.text} accessibilityLabel="Ürün aranıyor" testID="gtin-processing" /> : null}
        {manualMessage ? (
          <AppText variant="bodySm" color={colors.status.error.fg} accessibilityRole="alert" testID="gtin-message">
            {manualMessage}
          </AppText>
        ) : null}
        {manualFlow?.status === 'product_not_found' ? (
          <AppText variant="caption" color={colors.text.secondary}>
            Bu, ürünün sahte veya güvensiz olduğu anlamına gelmez; kayıt henüz veri tabanımızda yok.
          </AppText>
        ) : null}
        {manualFlow?.status === 'product_not_found' ? (
          <AppButton label="İlaç adıyla ara" variant="text" size="sm" onPress={goSearch} testID="gtin-search" />
        ) : null}
        <AppText variant="caption" color={colors.text.secondary}>
          {AUTHENTICITY_NOTE}
        </AppText>
      </ConfirmDialog>

      <ScanResultSheet
        flow={resultFlow}
        onOpenProduct={openProduct}
        onRescan={() => {
          setManualOpen(false);
          scanner.rescan();
        }}
        onRetry={scanner.retry}
        onManual={openManual}
        onSearch={goSearch}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.lg, paddingTop: space.lg, gap: space.sm },
  headerTitle: { flex: 1 },
  segment: { alignSelf: 'center', width: 170, marginTop: space.xl },
  viewfinder: { alignItems: 'center', marginTop: space.x3, paddingHorizontal: space.xl, gap: space.sm },
  preview: { flex: 1, margin: 10, borderRadius: radius.xl, overflow: 'hidden' },
  centered: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0, alignItems: 'center', justifyContent: 'center' },
  chips: { flexDirection: 'row', gap: space.sm, marginTop: space.lg },
  instruction: { marginTop: space.md },
  bottom: { marginTop: 'auto', paddingHorizontal: space.xl, paddingBottom: space.xl, gap: space.md },
  input: { borderWidth: 1, borderRadius: radius.md, paddingHorizontal: space.lg, minHeight: 52 },
});
