import Constants from 'expo-constants';
import { useLocalSearchParams } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { InvalidLink } from '@/components/InvalidLink';
import { Screen } from '@/components/Screen';
import { WarningCard } from '@/components/WarningCard';
import { parseEnum } from '@/lib/params';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, space } from '@/theme/tokens';

const TOPICS = ['privacy', 'disclaimer', 'about'] as const;
type Topic = (typeof TOPICS)[number];

type Content = { title: string; sections: { heading: string; body: string }[] };

const CONTENT: Record<Topic, Content> = {
  privacy: {
    title: 'Gizlilik',
    sections: [
      { heading: 'Hesap yok', body: 'MediLens AI kullanıcı hesabı oluşturmaz; ad, e-posta veya sağlık geçmişi istemez ve saklamaz.' },
      {
        heading: 'Fotoğraflar',
        body: 'Galeriden seçtiğiniz fotoğraf yalnızca cihazınızda önizlenir. Sunucuya gönderilmez ve uygulama tarafından saklanmaz. Bu sürümde görüntü analizi yapılmaz.',
      },
      {
        heading: 'Sunucuya giden veriler',
        body: 'API modunda arama terimleri ve girdiğiniz barkod numaraları, sonuç getirmek için yapılandırılan MediLens sunucusuna gönderilir. Sunucu logları istek gövdesi veya arama terimi içermez.',
      },
      { heading: 'Cihazda saklananlar', body: 'Yalnızca uygulama tercihleri (tema, veri kaynağı, erişilebilirlik, karşılama ekranının görüldüğü) cihazınızda saklanır.' },
      { heading: 'Asistan', body: 'Asistan şu an demo modundadır; sorularınız hiçbir sunucuya gönderilmez.' },
    ],
  },
  disclaimer: {
    title: 'Tıbbi Uyarı',
    sections: [
      {
        heading: 'Bilgilendirme amaçlıdır',
        body: 'MediLens AI teşhis koymaz, tedavi veya kişisel doz önermez. Verilen bilgiler doktor veya eczacı önerisinin yerine geçmez.',
      },
      {
        heading: 'Resmi kaynaklar',
        body: 'Gerçek ilaç bilgileri yalnızca doğrulanıp yayımlanmış KÜB ve Kullanma Talimatı belgelerinden, aynen aktarılarak gösterilir. Kaynak ve sürüm bilgisi her zaman belirtilir.',
      },
      {
        heading: 'Barkod ve tanıma',
        body: 'Barkod okuma veya ürün eşleştirme, ilacın orijinal olduğunu doğrulamaz ve İlaç Takip Sistemi (İTS) sorgusu değildir. Bu sürümde fotoğrafla tanıma yalnızca demo olarak çalışır.',
      },
      { heading: 'Acil durumlar', body: 'Acil bir sağlık durumunda 112\'yi arayın veya en yakın sağlık kuruluşuna başvurun.' },
    ],
  },
  about: {
    title: 'MediLens AI Hakkında',
    sections: [
      {
        heading: 'Ne yapar?',
        body: 'MediLens AI, ilaçları tanımanıza ve resmi ilaç bilgilerini anlamanıza yardımcı olmayı hedefleyen Türkçe bir bilgilendirme uygulamasıdır.',
      },
      {
        heading: 'Bu sürümde',
        body: 'İlaç arama, ürün ve resmi belge görüntüleme gerçek MediLens API\'si ile çalışır. Fotoğrafla tanıma, kamera ile barkod okuma ve yapay zekâ asistanı henüz demo olarak sunulur.',
      },
      {
        heading: 'Demo modu',
        body: 'Demo modundaki ilaçlar (ör. Kurgulin, Demokombin) ve belgeler tamamen kurgusaldır ve gerçek ilaçlara karşılık gelmez.',
      },
    ],
  },
};

/** Static information pages (Ayarlar → Bilgi). */
export default function InfoScreen() {
  const { colors } = useTheme();
  const params = useLocalSearchParams<{ topic?: string }>();
  const topic = parseEnum(params.topic, TOPICS);
  if (!topic) {
    return (
      <Screen header={<AppHeader title="Bilgi" />}>
        <InvalidLink />
      </Screen>
    );
  }
  const content = CONTENT[topic];
  return (
    <Screen header={<AppHeader title={content.title} />}>
      <View style={styles.content}>
        {topic === 'disclaimer' ? (
          <WarningCard tone="warning" title="Önemli">
            MediLens AI bir tıbbi cihaz veya teşhis aracı değildir.
          </WarningCard>
        ) : null}
        {content.sections.map((section) => (
          <AppCard key={section.heading}>
            <AppText variant="title" weight={fontFamily.semibold} accessibilityRole="header">
              {section.heading}
            </AppText>
            <AppText variant="body" color={colors.text.secondary} style={styles.body}>
              {section.body}
            </AppText>
          </AppCard>
        ))}
        {topic === 'about' ? (
          <AppText variant="caption" color={colors.text.secondary} align="center">
            Sürüm {Constants.expoConfig?.version ?? '0.0.0'}
          </AppText>
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: space.md, paddingTop: space.sm },
  body: { marginTop: space.xs },
});
