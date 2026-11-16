import { router, useLocalSearchParams } from 'expo-router';
import { FileSearch, FileText } from 'lucide-react-native';
import { StyleSheet, View } from 'react-native';

import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { DemoBadge } from '@/components/DemoBadge';
import { InfoAccordion } from '@/components/InfoAccordion';
import { InvalidLink } from '@/components/InvalidLink';
import { LoadingState } from '@/components/LoadingState';
import { Screen } from '@/components/Screen';
import { ErrorState, StateView } from '@/components/StateView';
import { WarningCard } from '@/components/WarningCard';
import { useCatalog } from '@/data/catalog';
import { DOCUMENT_TYPE_LABEL } from '@/features/documents/sections';
import { useResource } from '@/hooks/useResource';
import { ApiError } from '@/lib/http';
import { firstParam, parseUuid } from '@/lib/params';
import { useRouteSource } from '@/lib/useRouteSource';
import type { DataMode } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, space } from '@/theme/tokens';

const SECTION_KEY = /^[\w.-]{1,64}$/;

/** Sections of a public official document — GET /api/v1/documents/{id}/sections. */
export default function DocumentScreen() {
  const params = useLocalSearchParams<{ id?: string; source?: string; section?: string }>();
  const id = parseUuid(params.id);
  const source = useRouteSource(params.source);
  const rawSection = firstParam(params.section);
  const section = rawSection && SECTION_KEY.test(rawSection) ? rawSection : undefined;
  if (!id || !source) {
    return (
      <Screen header={<AppHeader title="Resmi Belge" />}>
        <InvalidLink />
      </Screen>
    );
  }
  return <DocumentContent id={id} source={source} openSection={section} />;
}

function DocumentContent({ id, source, openSection }: { id: string; source: DataMode; openSection?: string }) {
  const { colors } = useTheme();
  const catalog = useCatalog(source);
  const document = useResource(() => catalog.getDocumentSections(id), [catalog, id]);

  return (
    <Screen header={<AppHeader title="Resmi Belge" right={source === 'demo' ? <DemoBadge /> : undefined} />}>
      {document.status === 'loading' ? <LoadingState message="Resmi bilgiler yükleniyor..." /> : null}
      {document.status === 'error' ? (
        document.error instanceof ApiError && document.error.status === 404 ? (
          <StateView
            icon={FileSearch}
            title="Belge bulunamadı"
            description="Belge mevcut değil veya henüz doğrulanıp yayımlanmamış."
            primaryAction={{ label: 'Geri Dön', onPress: () => (router.canGoBack() ? router.back() : router.replace('/')) }}
          />
        ) : (
          <ErrorState error={document.error} onRetry={document.reload} />
        )
      ) : null}
      {document.status === 'success' ? (
        <View style={styles.content}>
          <View style={styles.chips}>
            <Chip label={DOCUMENT_TYPE_LABEL[document.data.document_type]} tone="strength" />
            <Chip
              label={document.data.status === 'current' ? 'Güncel sürüm' : 'Önceki sürüm'}
              tone={document.data.status === 'current' ? 'accent' : 'subtle'}
            />
          </View>
          <AppText variant="h1" accessibilityRole="header">
            {document.data.title}
          </AppText>
          {source === 'demo' ? (
            <WarningCard tone="info" inline title="Örnek içerik.">
              Bu belge ve bölümleri kurgusaldır; resmi bir belgeden alınmamıştır.
            </WarningCard>
          ) : (
            <WarningCard tone="info" inline title="Aynen aktarım.">
              Bölümler belgede yazıldığı gibi gösterilir; özetlenmez veya yorumlanmaz.
            </WarningCard>
          )}
          {document.data.status === 'superseded' ? (
            <WarningCard tone="warning" inline title="Önceki sürüm.">
              Bu belgenin daha yeni bir sürümü yayımlanmıştır.
            </WarningCard>
          ) : null}
          {document.data.items.length === 0 ? (
            <AppText variant="body" color={colors.text.secondary}>
              Bu belge için bölüm bulunmuyor.
            </AppText>
          ) : (
            [...document.data.items]
              .sort((a, b) => a.section_order - b.section_order)
              .map((item) => (
                <InfoAccordion
                  key={item.section_key}
                  title={item.heading}
                  icon={FileText}
                  defaultOpen={openSection === item.section_key}
                  testID={`document-section-${item.section_key}`}
                >
                  {item.page_number ? (
                    <AppText variant="caption" weight={fontFamily.semibold} color={colors.text.secondary}>
                      Sayfa {item.page_number}
                    </AppText>
                  ) : null}
                  <AppText variant="body" selectable>
                    {item.content || '—'}
                  </AppText>
                </InfoAccordion>
              ))
          )}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: space.md, paddingTop: space.sm },
  chips: { flexDirection: 'row', gap: space.sm, flexWrap: 'wrap' },
});
