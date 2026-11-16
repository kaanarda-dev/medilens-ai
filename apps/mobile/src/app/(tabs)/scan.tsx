import * as ImagePicker from 'expo-image-picker';
import { router } from 'expo-router';
import type { LucideIcon } from 'lucide-react-native';
import { Focus, Image as ImageIcon, ScanBarcode, Sun, Type, X, Zap } from 'lucide-react-native';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from '@/components/AppText';
import { CameraOverlay } from '@/components/CameraOverlay';
import { IconButton } from '@/components/IconButton';
import { PackageIllustration } from '@/components/illustrations';
import { Screen } from '@/components/Screen';
import { Segmented } from '@/components/Segmented';
import { goBackOr } from '@/components/AppHeader';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, palette, radius, space } from '@/theme/tokens';

const TIPS: { icon: LucideIcon; text: string }[] = [
  { icon: Type, text: 'İlaç adı okunabilir olsun' },
  { icon: Sun, text: 'Işık yansımasından ve parlamadan kaçının' },
  { icon: Focus, text: 'Ambalajı sabit ve net tutun' },
];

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

/** 03 · Kamera Tarayıcı (demo: the camera image is simulated; nothing is analysed). */
export default function ScanScreen() {
  const { colors } = useTheme();
  const [pickerError, setPickerError] = useState<string | null>(null);

  const pickFromGallery = async () => {
    setPickerError(null);
    try {
      const result = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.6 });
      if (result.canceled || !result.assets?.length) return;
      // The image stays on the device; it is only previewed, never uploaded or stored.
      router.push({ pathname: '/scan/analyzing', params: { imageUri: result.assets[0].uri } });
    } catch {
      setPickerError('Galeri açılamadı. Kamera düğmesiyle demo taramayı kullanabilirsiniz.');
    }
  };

  return (
    <Screen scroll={false} background={colors.camera.bg} padded={false}>
      <View style={styles.header}>
        <IconButton icon={X} label="Kapat" tone="overlay" onPress={() => goBackOr('/')} testID="scan-close" />
        <View style={styles.headerTitle}>
          <AppText variant="h2" color={colors.camera.text} align="center" accessibilityRole="header">
            İlacı Tara
          </AppText>
          <AppText variant="bodySm" color={colors.camera.textSecondary} align="center">
            Demo · kamera görüntüsü simüle
          </AppText>
        </View>
        <IconButton
          icon={Zap}
          label="Flaş"
          tone="overlay"
          disabled
          accessibilityHint="Demo modunda gerçek kamera kullanılmadığı için flaş kapalıdır"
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
        <CameraOverlay mode="package">
          <View style={[styles.preview, { backgroundColor: colors.camera.control }]}>
            <PackageIllustration width={250} tilt={-3} lines={3} />
          </View>
        </CameraOverlay>
      </View>

      <View style={styles.tips}>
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
        {pickerError ? (
          <AppText variant="bodySm" color={colors.status.warning.border} align="center" accessibilityRole="alert">
            {pickerError}
          </AppText>
        ) : null}
      </View>

      <View style={styles.bottom}>
        <RoundControl icon={ImageIcon} label="Galeri" hint="Galeriden bir fotoğraf seçer (yalnızca önizleme, analiz yapılmaz)" onPress={pickFromGallery} testID="scan-gallery" />
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Fotoğraf çek (demo)"
          accessibilityHint="Simüle edilmiş tanıma ekranını açar"
          onPress={() => router.push('/scan/analyzing')}
          style={({ pressed }) => [styles.shutter, { transform: [{ scale: pressed ? 0.96 : 1 }] }]}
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
  preview: { flex: 1, margin: 4, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  tips: { paddingHorizontal: space.xl, gap: space.sm, marginTop: space.xl },
  tip: { flexDirection: 'row', alignItems: 'center', gap: space.md, borderRadius: radius.md, paddingHorizontal: space.lg, minHeight: 44, paddingVertical: space.sm },
  bottom: { marginTop: 'auto', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', paddingBottom: space.xl },
  control: { alignItems: 'center', gap: space.sm, width: 80 },
  controlButton: { width: 52, height: 52, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center' },
  shutter: { width: 80, height: 80, borderRadius: 40, borderWidth: 4, borderColor: palette.white, alignItems: 'center', justifyContent: 'center' },
  shutterInner: { width: 62, height: 62, borderRadius: 31, backgroundColor: palette.white },
  flex: { flex: 1 },
});
