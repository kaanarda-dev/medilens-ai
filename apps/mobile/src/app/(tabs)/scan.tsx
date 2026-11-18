import { CameraView, useCameraPermissions } from 'expo-camera';
import * as ImagePicker from 'expo-image-picker';
import { router, useFocusEffect, useIsFocused } from 'expo-router';
import type { LucideIcon } from 'lucide-react-native';
import { CameraOff, Focus, Image as ImageIcon, ScanBarcode, Sun, Type, X, Zap, ZapOff } from 'lucide-react-native';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, StyleSheet, View } from 'react-native';

import { goBackOr } from '@/components/AppHeader';
import { AppButton } from '@/components/AppButton';
import { AppText } from '@/components/AppText';
import { CameraOverlay } from '@/components/CameraOverlay';
import { IconButton } from '@/components/IconButton';
import { PackageIllustration } from '@/components/illustrations';
import { Screen } from '@/components/Screen';
import { Segmented } from '@/components/Segmented';
import { useAppActive } from '@/features/barcode/useBarcodeScanner';
import { createSession } from '@/features/recognition/session';
import type { CapturedImage } from '@/features/recognition/session';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, palette, radius, space } from '@/theme/tokens';

const TIPS: { icon: LucideIcon; text: string }[] = [
  { icon: Type, text: 'İlaç adı okunabilir olsun' },
  { icon: Sun, text: 'Işık yansımasından ve parlamadan kaçının' },
  { icon: Focus, text: 'Ambalajı sabit ve net tutun' },
];

const SUPPORTED_TYPES = new Set(['image/jpeg', 'image/png']);

function RoundControl({ icon: Icon, label, hint, onPress, testID }: { icon: LucideIcon; label: string; hint?: string; onPress: () => void; testID: string }) {
  const { colors } = useTheme();
  return (
    <View style={styles.control}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityHint={hint}
        onPress={onPress}
        style={({ pressed }) => [styles.controlButton, { backgroundColor: colors.camera.control, opacity: pressed ? 0.8 : 1 }]}
        testID={testID}
      >
        <Icon size={26} color={colors.camera.text} />
      </Pressable>
      <AppText variant="bodySm" color={colors.camera.text}>
        {label}
      </AppText>
    </View>
  );
}

function imageType(mimeType: string | null | undefined, uri: string): CapturedImage['mimeType'] | null {
  const type = (mimeType ?? '').toLowerCase();
  if (SUPPORTED_TYPES.has(type)) return type as CapturedImage['mimeType'];
  if (!type) {
    if (/\.png$/i.test(uri)) return 'image/png';
    if (/\.jpe?g$/i.test(uri)) return 'image/jpeg';
  }
  return null;
}

/**
 * 03 · Kamera Tarayıcı — real camera (expo-camera) and gallery (expo-image-picker).
 * The photo is only previewed here; recognition starts after the user confirms it.
 */
export default function ScanScreen() {
  const { colors } = useTheme();
  const { settings } = useSettings();
  const [permission, requestPermission] = useCameraPermissions();
  const focused = useIsFocused();
  const appActive = useAppActive();
  const cameraRef = useRef<CameraView>(null);
  const askedRef = useRef(false);

  const [cameraReady, setCameraReady] = useState(false);
  const [cameraError, setCameraError] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const [torch, setTorch] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const granted = permission?.granted === true;
  const cameraMounted = focused && appActive && granted && !cameraError;
  const cameraLive = cameraMounted && cameraReady;

  // Ask once for camera access when the screen is shown and the user has not decided yet.
  useEffect(() => {
    if (!focused || askedRef.current || !permission) return;
    if (!permission.granted && permission.status === 'undetermined' && permission.canAskAgain) {
      askedRef.current = true;
      void requestPermission();
    }
  }, [focused, permission, requestPermission]);

  // Camera resources and the torch are released whenever the screen loses focus.
  useFocusEffect(
    useCallback(
      () => () => {
        setTorch(false);
        setCameraReady(false);
      },
      [],
    ),
  );

  const startPreview = (image: CapturedImage) => {
    const id = createSession(image, settings.dataMode);
    router.push({ pathname: '/scan/preview', params: { session: id } });
  };

  const takePhoto = async () => {
    if (!cameraLive || capturing || !cameraRef.current) return;
    setCapturing(true);
    setMessage(null);
    try {
      const photo = await cameraRef.current.takePictureAsync({ quality: 0.8, exif: false, shutterSound: false });
      if (!photo?.uri) throw new Error('no photo');
      startPreview({ uri: photo.uri, mimeType: 'image/jpeg', width: photo.width, height: photo.height, source: 'camera' });
    } catch {
      setMessage('Fotoğraf çekilemedi. Tekrar deneyin veya galeriden seçin.');
    } finally {
      setCapturing(false);
    }
  };

  const pickFromGallery = async () => {
    setMessage(null);
    try {
      // The system photo picker needs no media-library permission.
      const result = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.8, exif: false });
      if (result.canceled || !result.assets?.length) return;
      const asset = result.assets[0];
      const type = imageType(asset.mimeType, asset.uri);
      if (!type) {
        setMessage('Bu görüntü biçimi desteklenmiyor. JPEG veya PNG bir fotoğraf seçin.');
        return;
      }
      startPreview({ uri: asset.uri, mimeType: type, width: asset.width, height: asset.height, source: 'gallery' });
    } catch {
      setMessage('Galeri açılamadı. Kamerayla fotoğraf çekebilirsiniz.');
    }
  };

  const permissionAction = async () => {
    if (permission && !permission.canAskAgain) await Linking.openSettings();
    else await requestPermission();
  };

  const denied = permission !== null && !granted && !(permission.status === 'undetermined' && permission.canAskAgain);
  const subtitle = settings.dataMode === 'demo' ? 'Demo modu · sonuç kurgusal' : 'Fotoğraf okunur, saklanmaz';

  return (
    <Screen scroll={false} background={colors.camera.bg} padded={false}>
      <View style={styles.header}>
        <IconButton icon={X} label="Kapat" tone="overlay" onPress={() => goBackOr('/')} testID="scan-close" />
        <View style={styles.headerTitle}>
          <AppText variant="h2" color={colors.camera.text} align="center" accessibilityRole="header">
            İlacı Tara
          </AppText>
          <AppText variant="bodySm" color={colors.camera.textSecondary} align="center" testID="scan-mode">
            {subtitle}
          </AppText>
        </View>
        <IconButton
          icon={torch ? ZapOff : Zap}
          label={torch ? 'Flaşı kapat' : 'Flaşı aç'}
          tone="overlay"
          disabled={!cameraLive}
          accessibilityHint={cameraLive ? undefined : 'Kamera açık olmadığında flaş kullanılamaz'}
          onPress={() => setTorch((on) => !on)}
          testID="scan-torch"
        />
      </View>

      <View style={styles.segment}>
        <Segmented
          appearance="dark"
          accessibilityLabel="Tarama türü"
          value="package"
          onChange={(value) => value === 'barcode' && router.push('/barcode')}
          options={[
            { value: 'package', label: 'Kutu' },
            { value: 'barcode', label: 'Barkod' },
          ]}
        />
      </View>

      <View style={styles.viewfinder}>
        <CameraOverlay mode="package" animating={cameraLive}>
          <View style={[styles.preview, { backgroundColor: colors.camera.control }]}>
            {cameraMounted ? (
              <CameraView
                ref={cameraRef}
                style={StyleSheet.absoluteFill}
                facing="back"
                enableTorch={torch && cameraLive}
                onCameraReady={() => setCameraReady(true)}
                onMountError={() => setCameraError(true)}
                accessibilityLabel="Kamera önizlemesi"
                testID="scan-camera"
              />
            ) : denied || cameraError ? (
              <View style={styles.centered} testID="scan-camera-off">
                <CameraOff size={44} color={colors.camera.textSecondary} />
              </View>
            ) : (
              <PackageIllustration width={250} tilt={-3} lines={3} />
            )}
            {(cameraMounted && !cameraReady) || capturing ? (
              <View style={[styles.centered, { backgroundColor: colors.scrim }]}>
                <ActivityIndicator color={palette.teal500} size="large" accessibilityLabel="Kamera hazırlanıyor" />
              </View>
            ) : null}
          </View>
        </CameraOverlay>
      </View>

      <View style={styles.tips}>
        {denied ? (
          <>
            <AppText variant="title" weight={fontFamily.bold} color={colors.camera.text} align="center" testID="scan-permission-title">
              Kamera izni verilmedi
            </AppText>
            <AppText variant="bodySm" color={colors.camera.textSecondary} align="center">
              {permission?.canAskAgain
                ? 'Ambalajın fotoğrafını çekmek için kamera izni gerekir. Galeriden de seçebilirsiniz.'
                : 'İzin daha önce reddedildi. Ayarlar’dan kamerayı açabilir veya galeriden seçebilirsiniz.'}
            </AppText>
            <AppButton
              label={permission?.canAskAgain ? 'Kamera izni ver' : 'Ayarları aç'}
              variant="hero"
              size="md"
              onPress={() => void permissionAction()}
              testID="scan-permission"
            />
          </>
        ) : cameraError ? (
          <>
            <AppText variant="title" weight={fontFamily.bold} color={colors.camera.text} align="center">
              Kamera başlatılamadı
            </AppText>
            <AppButton label="Kamerayı yeniden başlat" variant="hero" size="md" onPress={() => setCameraError(false)} testID="scan-camera-restart" />
          </>
        ) : (
          <>
            <AppText variant="title" weight={fontFamily.bold} color={colors.camera.text} align="center">
              İlaç kutusunu çerçeve içine yerleştirin.
            </AppText>
            {TIPS.map(({ icon: Icon, text }) => (
              <View key={text} style={[styles.tip, { backgroundColor: colors.camera.control }]}>
                <Icon size={22} color={palette.teal500} />
                <AppText variant="body" color={colors.camera.text} style={styles.flex}>
                  {text}
                </AppText>
              </View>
            ))}
          </>
        )}
        {message ? (
          <AppText variant="bodySm" color={colors.status.warning.border} align="center" accessibilityRole="alert" testID="scan-message">
            {message}
          </AppText>
        ) : null}
      </View>

      <View style={styles.bottom}>
        <RoundControl icon={ImageIcon} label="Galeri" hint="Galeriden bir ambalaj fotoğrafı seçer" onPress={pickFromGallery} testID="scan-gallery" />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Fotoğraf çek"
          accessibilityHint="Ambalajın fotoğrafını çeker; önizlemeden sonra tanıma başlar"
          accessibilityState={{ disabled: !cameraLive || capturing }}
          disabled={!cameraLive || capturing}
          onPress={takePhoto}
          style={({ pressed }) => [styles.shutter, { opacity: cameraLive ? 1 : 0.4, transform: [{ scale: pressed ? 0.96 : 1 }] }]}
          testID="scan-shutter"
        >
          <View style={styles.shutterInner} />
        </Pressable>
        <RoundControl icon={ScanBarcode} label="Barkod" onPress={() => router.push('/barcode')} testID="scan-barcode" />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: space.lg, paddingTop: space.lg, gap: space.sm },
  headerTitle: { flex: 1 },
  segment: { alignSelf: 'center', width: 170, marginTop: space.xl },
  viewfinder: { alignItems: 'center', marginTop: space.x3 },
  preview: { flex: 1, margin: 4, borderRadius: 22, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  centered: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0, alignItems: 'center', justifyContent: 'center' },
  tips: { paddingHorizontal: space.xl, gap: space.sm, marginTop: space.xl },
  tip: { flexDirection: 'row', alignItems: 'center', gap: space.md, borderRadius: radius.md, paddingHorizontal: space.lg, minHeight: 44, paddingVertical: space.sm },
  bottom: { marginTop: 'auto', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', paddingBottom: space.xl },
  control: { alignItems: 'center', gap: space.sm, width: 80 },
  controlButton: { width: 52, height: 52, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center' },
  shutter: { width: 80, height: 80, borderRadius: 40, borderWidth: 4, borderColor: palette.white, alignItems: 'center', justifyContent: 'center' },
  shutterInner: { width: 62, height: 62, borderRadius: 31, backgroundColor: palette.white },
  flex: { flex: 1 },
});
