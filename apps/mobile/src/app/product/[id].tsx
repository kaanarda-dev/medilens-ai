import { router, useLocalSearchParams } from 'expo-router';
import { FileText, Link2, SearchX, Sparkles, TriangleAlert } from 'lucide-react-native';
import { Linking, StyleSheet, View } from 'react-native';

import type { DocumentMetadata, ProductDetailResponse } from '@/api/types';
import { AppButton } from '@/components/AppButton';
import { AppCard } from '@/components/AppCard';
import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { Chip } from '@/components/Chip';
import { DemoBadge } from '@/components/DemoBadge';
import { InfoAccordion } from '@/components/InfoAccordion';
import { InvalidLink } from '@/components/InvalidLink';
import { LoadingState, Skeleton } from '@/components/LoadingState';
import { MedicationDetailHeader } from '@/components/MedicationDetailHeader';
import { Screen } from '@/components/Screen';
import { SourceReference } from '@/components/SourceReference';
import { ErrorState, StateView } from '@/components/StateView';
import { WarningCard } from '@/components/WarningCard';
import { useCatalog } from '@/data/catalog';
import type { CatalogSource } from '@/data/catalog';
import {
  DOCUMENT_TYPE_LABEL,
  DOCUMENT_TYPE_SHORT,
  KT_ACCORDIONS,
  currentDocument,
} from '@/features/documents/sections';
import { STATUS_LABEL, documentMeta } from '@/features/catalog/format';
import { useResource } from '@/hooks/useResource';
import { ApiError } from '@/lib/http';
import { formatDate, parseUuid } from '@/lib/params';
import { useRouteSource } from '@/lib/useRouteSource';
import type { DataMode } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, space } from '@/theme/tokens';

/** 06 · İlaç Bilgisi — GET /api/v1/products/{id} (+ sections of the current KT). */
export default function ProductScreen() {
  const params = useLocalSearchParams<{ id?: string; source?: string }>();
  const id = parseUuid(params.id);
  const source = useRouteSource(params.source);
  if (!id || !source) {
    return (
      <Screen header={<AppHeader title="İlaç Bilgisi" />}>
        <InvalidLink />
      </Screen>
    );
  }
  return <ProductContent id={id} source={source} />;
}

function openDocument(document: DocumentMetadata, source: DataMode, section?: string) {
  router.push({ pathname: '/document/[id]', params: { id: document.id, source, ...(section ? { section } : {}) } });
}

function ProductInfoCard({ product }: { product: ProductDetailResponse }) {
  const { colors } = useTheme();
  const rows: [string, string][] = [
    ...product.active_ingredients.map(
      (ingredient): [string, string] => [
        'Etken madde',
        [ingredient.name, ingredient.amount && ingredient.unit ? `${ingredient.amount} ${ingredient.unit}` : null, ingredient.concentration_basis ? `/ ${ingredient.concentration_basis}` : null]
          .filter(Boolean)
          .join(' '),
      ],
    ),
    ...(product.package_description ? [['Ambalaj', product.package_description] as [string, string]] : []),
    ...(STATUS_LABEL[product.status] ? [['Durum', STATUS_LABEL[product.status] as string] as [string, string]] : []),
    ...product.identifiers.map((identifier): [string, string] => ['GTIN', identifier.identifier_value]),
    ...(product.manufacturer ? [['Üretici', product.manufacturer] as [string, string]] : []),
  ];
  if (!rows.length) return null;
  return (
    <AppCard>
      {rows.map(([label, value], index) => (
        <View key={`${label}-${index}`} style={[styles.row, index < rows.length - 1 && { borderBottomWidth: 1, borderBottomColor: colors.border.default }]}>
          <AppText variant="bodySm" color={colors.text.secondary}>
            {label}
          </AppText>
          <AppText variant="bodySm" weight={fontFamily.semibold} align="right" style={styles.flex}>
            {value}
          </AppText>
        </View>
      ))}
    </AppCard>
  );
}

function KtSections({ catalog, document, source }: { catalog: CatalogSource; document: DocumentMetadata; source: DataMode }) {
  const { colors } = useTheme();
  const sections = useResource(() => catalog.getDocumentSections(document.id), [catalog, document.id]);

  if (sections.status === 'loading') {
    return (
      <AppCard>
        <Skeleton width="70%" height={16} />
      </AppCard>
    );
  }
  if (sections.status === 'error') {
    return (
      <WarningCard tone="warning" title="Resmi belgelere ulaşılamıyor">
        <AppText variant="bodySm">Belge bölümleri yüklenemedi. Doğrulanmamış bilgi göstermiyoruz.</AppText>
        <AppButton label="Tekrar Dene" variant="text" size="sm" onPress={sections.reload} />
      </WarningCard>
    );
  }
  const byKey = new Map(sections.data.items.map((section) => [section.section_key, section]));
  const renderSection = ({ key, title, icon }: (typeof KT_ACCORDIONS)[number]) => {
    const section = byKey.get(key);
    if (!section) return null;
    return (
      <InfoAccordion key={key} title={title} icon={icon} defaultOpen={key === '1'} testID={`kt-section-${key}`}>
        <AppText variant="caption" weight={fontFamily.semibold} color={colors.text.secondary}>
          {section.heading}
        </AppText>
        <AppText variant="body" selectable>
          {section.content || '—'}
        </AppText>
        <SourceReference
          compact
          index={1}
          title={`KT · Bölüm ${section.section_key}${section.page_number ? ` · Sayfa ${section.page_number}` : ''}`}
          onPress={() => openDocument(document, source, section.section_key)}
          accessibilityHint="Belgenin tüm bölümlerini açar"
        />
      </InfoAccordion>
    );
  };
  // Design order: purpose, who may use, side effects, important warnings, how to use, storage.
  const afterSideEffects = KT_ACCORDIONS.findIndex((accordion) => accordion.key === '4') + 1;
  return (
    <>
      {KT_ACCORDIONS.slice(0, afterSideEffects).map(renderSection)}
      <InfoAccordion title="Önemli Uyarılar" icon={TriangleAlert} tone="warning">
        <WarningCard tone="warning" inline title="Dikkat:">
          Kullanmadan önce dikkat edilmesi gereken durumlar Kullanma Talimatı Bölüm 2’de yer alır. Sorularınız için doktorunuza veya eczacınıza danışın.
        </WarningCard>
      </InfoAccordion>
      {KT_ACCORDIONS.slice(afterSideEffects).map(renderSection)}
    </>
  );
}

function ProductContent({ id, source }: { id: string; source: DataMode }) {
  const { colors } = useTheme();
  const catalog = useCatalog(source);
  const product = useResource(() => catalog.getProduct(id), [catalog, id]);

  return (
    <Screen header={<AppHeader title="İlaç Bilgisi" right={source === 'demo' ? <DemoBadge /> : undefined} />}>
      {product.status === 'loading' ? <LoadingState message="Resmi bilgiler yükleniyor..." /> : null}
      {product.status === 'error' ? (
        product.error instanceof ApiError && product.error.status === 404 ? (
          <StateView
            icon={SearchX}
            title="Ürün bulunamadı"
            description="Bu ürün kaydı mevcut değil veya kaldırılmış olabilir."
            primaryAction={{ label: 'İlaç Ara', onPress: () => router.replace('/search') }}
          />
        ) : (
          <ErrorState error={product.error} onRetry={product.reload} />
        )
      ) : null}

      {product.status === 'success' ? (
        <View style={styles.content}>
          {(() => {
            const data = product.data;
            const kt = currentDocument(data.documents, 'KT');
            const currentDocs = data.documents.filter((document) => document.status === 'current');
            return (
              <>
                <MedicationDetailHeader
                  title={`${data.brand_name} ${data.strength}`}
                  ingredients={data.active_ingredients.map((ingredient) => ingredient.name)}
                  form={data.pharmaceutical_form}
                  strength={data.strength}
                  hasOfficialSources={data.documents.length > 0}
                />

                {source === 'demo' ? (
                  <WarningCard tone="info" inline title="Örnek içerik." testID="demo-content-notice">
                    Bu ekrandaki metinler kurgusaldır ve resmi belgelerden alınmamıştır.
                  </WarningCard>
                ) : data.documents.length > 0 ? (
                  <WarningCard tone="info" inline title="Resmi belge içeriği.">
                    Metinler doğrulanmış KÜB/KT belgelerinden aynen aktarılır; doktor veya eczacı önerisinin yerine geçmez.
                  </WarningCard>
                ) : null}

                <ProductInfoCard product={data} />

                {data.documents.length === 0 ? (
                  <WarningCard tone="info" title="Resmi belge bulunmuyor" testID="no-documents">
                    Bu ürün için yayımlanmış ve doğrulanmış KÜB/KT belgesi yok. Bu nedenle kullanım, yan etki veya uyarı bilgisi gösterilmiyor.
                  </WarningCard>
                ) : null}

                {kt ? <KtSections catalog={catalog} document={kt} source={source} /> : null}

                {data.documents.length > 0 ? (
                  <InfoAccordion title="Resmi Belgeler" icon={FileText} testID="documents-accordion">
                    {data.documents.map((document) => (
                      <AppCard key={document.id} radiusSize="lg" onPress={() => openDocument(document, source)} accessibilityLabel={`${document.title}, ${document.status === 'current' ? 'güncel sürüm' : 'önceki sürüm'}`}>
                        <View style={styles.docTop}>
                          <Chip label={DOCUMENT_TYPE_SHORT[document.document_type]} tone="strength" />
                          <Chip label={document.status === 'current' ? 'Güncel' : 'Önceki sürüm'} tone={document.status === 'current' ? 'accent' : 'subtle'} />
                        </View>
                        <AppText variant="bodySm" weight={fontFamily.semibold} style={styles.docTitle}>
                          {document.title}
                        </AppText>
                        <AppText variant="caption" color={colors.text.secondary}>
                          {[
                            document.document_version ? `Sürüm ${document.document_version}` : null,
                            formatDate(document.publication_date) ? `Yayım ${formatDate(document.publication_date)}` : null,
                            formatDate(document.verified_at) ? `Doğrulama ${formatDate(document.verified_at)}` : null,
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </AppText>
                      </AppCard>
                    ))}
                  </InfoAccordion>
                ) : null}

                {currentDocs.length > 0 ? (
                  <InfoAccordion title="Kaynaklar" icon={Link2} defaultOpen testID="sources-accordion">
                    {currentDocs.map((document, index) => (
                      <SourceReference
                        key={document.id}
                        index={index + 1}
                        title={DOCUMENT_TYPE_LABEL[document.document_type]}
                        meta={documentMeta(document, source)}
                        onPress={source === 'api' ? () => Linking.openURL(document.source_url).catch(() => undefined) : undefined}
                        accessibilityHint="Resmi kaynağı tarayıcıda açar"
                      />
                    ))}
                  </InfoAccordion>
                ) : null}

                <AppButton
                  label="Bu İlaç Hakkında Soru Sor"
                  icon={Sparkles}
                  variant="dark"
                  onPress={() => router.navigate({ pathname: '/assistant', params: { productId: data.id, source } })}
                  testID="ask-about-product"
                />
                <AppText variant="caption" color={colors.text.secondary} align="center">
                  Verilen bilgiler doktor veya eczacı önerisinin yerine geçmez.
                </AppText>
              </>
            );
          })()}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  content: { gap: space.md, paddingTop: space.sm },
  row: { flexDirection: 'row', justifyContent: 'space-between', gap: space.md, paddingVertical: space.sm + 2 },
  docTop: { flexDirection: 'row', gap: space.sm },
  docTitle: { marginTop: space.sm },
  flex: { flex: 1 },
});
