import Constants from 'expo-constants';
import { router } from 'expo-router';
import { Database, Globe, Info, Lock, Moon, ShieldAlert, Type } from 'lucide-react-native';
import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppCard } from '@/components/AppCard';
import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { Screen } from '@/components/Screen';
import { Segmented } from '@/components/Segmented';
import { SettingsRow } from '@/components/SettingsRow';
import { apiConfig } from '@/config/api';
import { useSettings } from '@/settings/SettingsProvider';
import type { DataMode, ThemePreference } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { space } from '@/theme/tokens';

const APP_VERSION = Constants.expoConfig?.version ?? '0.0.0';

function Group({ title, children }: { title: string; children: ReactNode }) {
  const { colors } = useTheme();
  return (
    <View style={styles.group}>
      <AppText variant="overline" color={colors.text.secondary}>
        {title}
      </AppText>
      <AppCard padded={false}>{children}</AppCard>
    </View>
  );
}

/** 10 · Ayarlar (theme, accessibility, data source, information). No accounts. */
export default function SettingsScreen() {
  const { colors, reduceMotion } = useTheme();
  const { settings, update } = useSettings();

  return (
    <Screen header={<AppHeader title="Ayarlar" titleStyle="large" />} testID="settings-screen">
      <Group title="Görünüm">
        <SettingsRow icon={Globe} label="Dil" value="Türkçe" description="Şu an yalnızca Türkçe desteklenir" />
        <SettingsRow icon={Moon} label="Tema" divider={false}>
          <Segmented<ThemePreference>
            accessibilityLabel="Tema"
            value={settings.themePreference}
            onChange={(value) => update({ themePreference: value })}
            options={[
              { value: 'light', label: 'Açık' },
              { value: 'dark', label: 'Koyu' },
              { value: 'system', label: 'Sistem' },
            ]}
          />
        </SettingsRow>
      </Group>

      <Group title="Erişilebilirlik">
        <SettingsRow icon={Type} label="Metin boyutu" value="Sistem" description="Cihazınızın yazı boyutu ayarını izler (en fazla ×1,6)" />
        <SettingsRow
          label="Hareketi azalt"
          description="Tarama ve yükleme animasyonlarını sadeleştirir"
          switchValue={reduceMotion}
          onSwitchChange={(value) => update({ reduceMotion: value })}
          testID="switch-reduce-motion"
        />
        <SettingsRow
          label="Yüksek kontrast"
          description="Metin ve kenarlıkları belirginleştirir"
          switchValue={settings.highContrast}
          onSwitchChange={(value) => update({ highContrast: value })}
          divider={false}
          testID="switch-high-contrast"
        />
      </Group>

      <Group title="Veri kaynağı">
        <SettingsRow
          icon={Database}
          label="İlaç verileri"
          description={
            settings.dataMode === 'api'
              ? `Gerçek MediLens sunucusu: ${apiConfig.baseUrl}. Kayıt yoksa boş sonuç gösterilir.`
              : 'Demo: kurgusal örnek katalog. Gerçek ilaç bilgisi değildir.'
          }
          divider={false}
        >
          <Segmented<DataMode>
            accessibilityLabel="İlaç veri kaynağı"
            value={settings.dataMode}
            onChange={(value) => update({ dataMode: value })}
            options={[
              { value: 'api', label: 'API' },
              { value: 'demo', label: 'Demo' },
            ]}
          />
        </SettingsRow>
      </Group>

      <Group title="Bilgi">
        <SettingsRow icon={Lock} label="Gizlilik bilgileri" onPress={() => router.push({ pathname: '/info/[topic]', params: { topic: 'privacy' } })} testID="open-privacy" />
        <SettingsRow icon={ShieldAlert} label="Tıbbi uyarı" onPress={() => router.push({ pathname: '/info/[topic]', params: { topic: 'disclaimer' } })} testID="open-disclaimer" />
        <SettingsRow
          icon={Info}
          label="MediLens AI hakkında"
          value={`Sürüm ${APP_VERSION}`}
          onPress={() => router.push({ pathname: '/info/[topic]', params: { topic: 'about' } })}
          divider={false}
          testID="open-about"
        />
      </Group>

      <AppText variant="caption" color={colors.text.secondary} align="center" style={styles.footer}>
        MediLens AI bilgilendirme amaçlıdır; teşhis koymaz, tedavi veya doz önermez. Verilen bilgiler doktor veya eczacı önerisinin yerine geçmez.
      </AppText>
    </Screen>
  );
}

const styles = StyleSheet.create({
  group: { gap: space.sm, marginTop: space.xl },
  footer: { marginTop: space.xxl },
});
