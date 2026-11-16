import { router, useLocalSearchParams } from 'expo-router';
import { PackageX, SearchX } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { DemoBadge } from '@/components/DemoBadge';
import { InvalidLink } from '@/components/InvalidLink';
import { LoadingState } from '@/components/LoadingState';
import { MedicationCard } from '@/components/MedicationCard';
import { Screen } from '@/components/Screen';
import { ErrorState, StateView } from '@/components/StateView';
import { WarningCard } from '@/components/WarningCard';
import { useCatalog } from '@/data/catalog';
import { STATUS_LABEL } from '@/features/catalog/format';
import { useResource } from '@/hooks/useResource';
import { ApiError } from '@/lib/http';
import { parseUuid } from '@/lib/params';
import { useRouteSource } from '@/lib/useRouteSource';
import { useTheme } from '@/theme/ThemeProvider';
import { space } from '@/theme/tokens';

/** Medication (brand) detail: lists the product variants (GET /api/v1/medicines/{id}). */
export default function MedicationScreen() {
  const params = useLocalSearchParams<{ id?: string; source?: string }>();
  const id = parseUuid(params.id);
  const source = useRouteSource(params.source);
  if (!id || !source) {
    return (
      <Screen header={<AppHeader title="İlaç" />}>
        <InvalidLink />
      </Screen>
    );
  }
  return <MedicationContent id={id} source={source} />;
}

function MedicationContent({ id, source }: { id: string; source: 'api' | 'demo' }) {
  const { colors } = useTheme();
  const catalog = useCatalog(source);
  const medication = useResource(() => catalog.getMedicine(id), [catalog, id]);

  return (
    <Screen header={<AppHeader title="İlaç" right={source === 'demo' ? <DemoBadge /> : undefined} />}>
      {medication.status === 'loading' ? <LoadingState message="İlaç bilgileri yükleniyor..." /> : null}

      {medication.status === 'error' ? (
        medication.error instanceof ApiError && medication.error.status === 404 ? (
          <StateView
            icon={SearchX}
            title="İlaç bulunamadı"
            description="Bu kayıt mevcut değil veya kaldırılmış olabilir."
            primaryAction={{ label: 'İlaç Ara', onPress: () => router.replace('/search') }}
          />
        ) : (
          <ErrorState error={medication.error} onRetry={medication.reload} />
        )
      ) : null}

      {medication.status === 'success' ? (
        <View style={styles.content}>
          {source === 'demo' ? (
            <WarningCard tone="info" inline title="Örnek içerik.">
              Bu kayıt kurgusaldır ve gerçek bir ilaca ait değildir.
            </WarningCard>
          ) : null}
          <View>
            <AppText variant="display" accessibilityRole="header">
              {medication.data.brand_name}
            </AppText>
            {medication.data.manufacturer ? (
              <AppText variant="body" color={colors.text.secondary}>
                {medication.data.manufacturer}
              </AppText>
            ) : null}
          </View>
          <AppText variant="overline" color={colors.text.secondary}>
            Ürün varyantları ({medication.data.products.length})
          </AppText>
          {medication.data.products.length === 0 ? (
            <StateView
              icon={PackageX}
              title="Kayıtlı ürün varyantı yok"
              description="Bu ilaç için henüz güç veya form bilgisi kaydedilmemiş."
              primaryAction={{ label: 'İlaç Ara', onPress: () => router.replace('/search') }}
            />
          ) : (
            medication.data.products.map((product) => (
              <MedicationCard
                key={product.id}
                name={`${medication.data.brand_name} ${product.strength}`}
                subtitle={product.active_ingredients.length ? `Etken madde: ${product.active_ingredients.join(', ')}` : undefined}
                form={product.pharmaceutical_form}
                strength={product.strength}
                note={[product.package_description, STATUS_LABEL[product.status] ? `Durum: ${STATUS_LABEL[product.status]}` : null].filter(Boolean).join(' · ') || undefined}
                onPress={() => router.push({ pathname: '/product/[id]', params: { id: product.id, source } })}
                testID={`variant-${product.id}`}
              />
            ))
          )}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: space.md, paddingTop: space.sm },
});
