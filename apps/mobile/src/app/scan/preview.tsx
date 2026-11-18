import { Image } from 'expo-image';
import { router, useLocalSearchParams } from 'expo-router';
import { Check, RotateCw, ShieldCheck } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppButton } from '@/components/AppButton';
import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { DemoBadge } from '@/components/DemoBadge';
import { InvalidLink } from '@/components/InvalidLink';
import { Screen } from '@/components/Screen';
import { WarningCard } from '@/components/WarningCard';
import { discardSession, getSession } from '@/features/recognition/session';
import { firstParam } from '@/lib/params';
import { useTheme } from '@/theme/ThemeProvider';
import { radius, space } from '@/theme/tokens';

/** Preview of the captured / selected photo before recognition (retake or confirm). */
export default function PreviewScreen() {
  const { colors } = useTheme();
  const params = useLocalSearchParams<{ session?: string }>();
  const sessionId = firstParam(params.session) ?? null;
  const session = getSession(sessionId);

  if (!session?.image) {
    return (
      <Screen header={<AppHeader title="Önizleme" />}>
        <InvalidLink />
      </Screen>
    );
  }
  const { image, mode } = session;

  const retake = () => {
    discardSession(sessionId);
    router.replace('/scan');
  };

  return (
    <Screen header={<AppHeader title="Önizleme" onBack={retake} right={mode === 'demo' ? <DemoBadge /> : undefined} />}>
      <View style={styles.preview}>
        <Image
          source={{ uri: image.uri }}
          style={[styles.image, { backgroundColor: colors.bg.subtle }]}
          contentFit="contain"
          accessibilityLabel={image.source === 'camera' ? 'Çektiğiniz fotoğrafın önizlemesi' : 'Seçtiğiniz fotoğrafın önizlemesi'}
          testID="preview-image"
        />
      </View>
      <AppText variant="h2" align="center" style={styles.title} accessibilityRole="header">
        Ambalajın ön yüzü net görünüyor mu?
      </AppText>
      <AppText variant="body" color={colors.text.secondary} align="center">
        İlaç adı, güç (ör. 500 mg) ve farmasötik form okunabilir olmalı.
      </AppText>
      <View style={styles.privacy}>
        <WarningCard tone="info" inline title="Gizlilik:">
          {mode === 'demo'
            ? 'Demo modunda fotoğraf hiçbir yere gönderilmez; sonuç kurgusal bir senaryodur.'
            : 'Fotoğraf yalnızca metin okuma için MediLens sunucusuna gönderilir; saklanmaz ve işlemden sonra cihazdaki geçici kopyası silinir.'}
        </WarningCard>
      </View>
      <View style={styles.actions}>
        <AppButton
          label="Bu fotoğrafı kullan"
          icon={Check}
          onPress={() => router.replace({ pathname: '/scan/analyzing', params: { session: session.id } })}
          testID="preview-confirm"
        />
        <AppButton label="Yeniden çek" icon={RotateCw} variant="secondary" onPress={retake} testID="preview-retake" />
      </View>
      <View style={styles.note}>
        <ShieldCheck size={18} color={colors.text.secondary} />
        <AppText variant="caption" color={colors.text.secondary} style={styles.flex}>
          Tanıma sonucu tıbbi doğrulama değildir; sonucu siz onaylarsınız.
        </AppText>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  preview: { alignItems: 'center', marginTop: space.xl },
  image: { width: '100%', height: 320, borderRadius: radius.xl },
  title: { marginTop: space.xl, marginBottom: space.sm },
  privacy: { marginTop: space.lg },
  actions: { gap: space.md, marginTop: space.xl },
  note: { flexDirection: 'row', gap: space.sm, alignItems: 'center', marginTop: space.lg },
  flex: { flex: 1 },
});
