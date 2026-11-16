import { Redirect, router } from 'expo-router';
import { Camera, ScanBarcode, Search, Settings, Sparkles } from 'lucide-react-native';
import type { LucideIcon } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppText } from '@/components/AppText';
import { BrandMark } from '@/components/BrandMark';
import { DemoBadge } from '@/components/DemoBadge';
import { IconButton } from '@/components/IconButton';
import { PackageIllustration } from '@/components/illustrations';
import { Screen } from '@/components/Screen';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, palette, radius, space } from '@/theme/tokens';

function ShortcutTile({ icon: Icon, title, subtitle, onPress, testID }: { icon: LucideIcon; title: string; subtitle: string; onPress: () => void; testID: string }) {
  const { colors } = useTheme();
  return (
    <AppCard onPress={onPress} accessibilityLabel={`${title}: ${subtitle}`} style={styles.tile} testID={testID}>
      <View style={[styles.tileIcon, { backgroundColor: colors.accent.soft }]}>
        <Icon size={24} color={colors.accent.text} strokeWidth={2} />
      </View>
      <AppText variant="title" weight={fontFamily.semibold} style={styles.tileTitle}>
        {title}
      </AppText>
      <AppText variant="bodySm" color={colors.text.secondary}>
        {subtitle}
      </AppText>
    </AppCard>
  );
}

/** 02 · Ana Sayfa. Shows onboarding on first launch. */
export default function HomeScreen() {
  const { colors } = useTheme();
  const { settings, loaded } = useSettings();

  if (!loaded) return null;
  if (!settings.onboardingComplete) return <Redirect href="/onboarding" />;

  return (
    <Screen edges={['top']}>
      <View style={styles.header}>
        <BrandMark />
        <IconButton icon={Settings} label="Ayarlar" onPress={() => router.push('/settings')} testID="open-settings" />
      </View>

      {settings.dataMode === 'demo' ? (
        <View style={styles.demoRow}>
          <DemoBadge label="Demo modu" />
          <AppText variant="caption" color={colors.text.secondary} style={styles.flex}>
            Kurgusal örnek veriler gösteriliyor. Ayarlar’dan değiştirebilirsiniz.
          </AppText>
        </View>
      ) : null}

      <AppText variant="body" color={colors.text.secondary} style={styles.greeting}>
        Merhaba!
      </AppText>
      <AppText variant="display" accessibilityRole="header" style={styles.question}>
        Bugün hangi ilacı öğrenmek istersiniz?
      </AppText>

      <View style={[styles.hero, { backgroundColor: colors.hero.bg }]}>
        <View style={[styles.heroCircle, { backgroundColor: colors.hero.circle }]} />
        <View style={styles.heroGraphic} importantForAccessibility="no-hide-descendants">
          {(['tl', 'tr', 'bl', 'br'] as const).map((corner) => (
            <View key={corner} style={[styles.corner, styles[corner]]} />
          ))}
          <PackageIllustration width={70} lines={1} />
        </View>
        <View style={[styles.heroChip, { backgroundColor: colors.hero.chip }]}>
          <AppText variant="bodySm" weight={fontFamily.semibold} color={palette.teal500}>
            AI ile tanıma
          </AppText>
        </View>
        <AppText variant="display" color={colors.hero.text} style={styles.heroTitle}>
          İlacını Tara
        </AppText>
        <AppText variant="body" color={colors.hero.textSecondary} style={styles.heroText}>
          İlaç kutusunun fotoğrafını çekerek bilgi edinin.
        </AppText>
        <AppButton
          label="Kamerayı Aç"
          icon={Camera}
          variant="hero"
          onPress={() => router.navigate('/scan')}
          accessibilityHint="Demo kamera ekranını açar"
          testID="home-open-camera"
        />
      </View>

      <View style={styles.tiles}>
        <ShortcutTile icon={ScanBarcode} title="Barkod Tara" subtitle="Karekod veya EAN" onPress={() => router.push('/barcode')} testID="home-barcode" />
        <ShortcutTile icon={Search} title="İlaç Ara" subtitle="Ad veya etken madde" onPress={() => router.push('/search')} testID="home-search" />
      </View>

      <AppCard onPress={() => router.navigate('/assistant')} accessibilityLabel="Soru Sor: MediLens AI Asistan, ilaçlar hakkında merak ettiklerini sor" testID="home-assistant">
        <View style={styles.assistantRow}>
          <View style={[styles.assistantIcon, { backgroundColor: colors.hero.bg }]}>
            <Sparkles size={24} color={palette.teal500} />
          </View>
          <View style={styles.flex}>
            <AppText variant="title" weight={fontFamily.semibold}>
              MediLens AI Asistan
            </AppText>
            <AppText variant="bodySm" color={colors.text.secondary}>
              İlaçlar hakkında merak ettiklerini sor.
            </AppText>
          </View>
          {/* Visual part of the card (the whole card is the single button). */}
          <View style={[styles.askPill, { backgroundColor: colors.accent.soft }]} importantForAccessibility="no-hide-descendants">
            <AppText variant="title" weight={fontFamily.semibold} color={colors.accent.text}>
              Soru Sor
            </AppText>
          </View>
        </View>
      </AppCard>
    </Screen>
  );
}

const styles = StyleSheet.create({
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: space.x3 },
  demoRow: { flexDirection: 'row', alignItems: 'center', gap: space.sm, marginTop: space.lg },
  greeting: { marginTop: space.xxl },
  question: { marginTop: space.xs },
  hero: { borderRadius: radius.xl + 4, padding: space.xl, marginTop: space.xxl, overflow: 'hidden', gap: space.sm },
  heroCircle: { position: 'absolute', width: 230, height: 230, borderRadius: 115, right: -40, top: -40 },
  heroGraphic: { position: 'absolute', right: 22, top: 22, width: 96, height: 96, alignItems: 'center', justifyContent: 'center' },
  corner: { position: 'absolute', width: 24, height: 24, borderColor: palette.teal500 },
  tl: { top: 0, left: 0, borderTopWidth: 3, borderLeftWidth: 3, borderTopLeftRadius: 8 },
  tr: { top: 0, right: 0, borderTopWidth: 3, borderRightWidth: 3, borderTopRightRadius: 8 },
  bl: { bottom: 0, left: 0, borderBottomWidth: 3, borderLeftWidth: 3, borderBottomLeftRadius: 8 },
  br: { bottom: 0, right: 0, borderBottomWidth: 3, borderRightWidth: 3, borderBottomRightRadius: 8 },
  heroChip: { alignSelf: 'flex-start', borderRadius: radius.full, paddingHorizontal: space.md, paddingVertical: space.xs + 2 },
  heroTitle: { marginTop: space.xs, maxWidth: '62%' },
  heroText: { maxWidth: '62%', marginBottom: space.md },
  tiles: { flexDirection: 'row', gap: space.md, marginVertical: space.lg },
  tile: { flex: 1, gap: space.xs },
  tileIcon: { width: 44, height: 44, borderRadius: radius.md - 2, alignItems: 'center', justifyContent: 'center', marginBottom: space.md },
  tileTitle: { fontSize: 18, lineHeight: 24 },
  assistantRow: { flexDirection: 'row', alignItems: 'center', gap: space.lg },
  assistantIcon: { width: 48, height: 48, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center' },
  askPill: { borderRadius: radius.md, paddingHorizontal: space.lg, minHeight: 44, justifyContent: 'center' },
  flex: { flex: 1 },
});
