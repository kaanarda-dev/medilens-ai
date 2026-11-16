import { router } from 'expo-router';
import { Info, Search, WifiOff } from 'lucide-react-native';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import type { MedicationSearchItem } from '@/api/types';
import { AppButton } from '@/components/AppButton';
import { AppHeader } from '@/components/AppHeader';
import { AppText } from '@/components/AppText';
import { DemoBadge, DemoBox } from '@/components/DemoBadge';
import { LoadingState } from '@/components/LoadingState';
import { MedicationCard } from '@/components/MedicationCard';
import { Screen } from '@/components/Screen';
import { SearchInput } from '@/components/SearchInput';
import { EmptyState, ErrorState, StateView } from '@/components/StateView';
import { useCatalog } from '@/data/catalog';
import { useDebouncedValue } from '@/hooks/useDebouncedValue';
import { useSettings } from '@/settings/SettingsProvider';
import { useTheme } from '@/theme/ThemeProvider';
import { fontFamily, radius, space } from '@/theme/tokens';

const SEARCH_DEBOUNCE_MS = 300;

/** Design suggestions (API mode) / fictional names (Demo mode). */
const SUGGESTIONS = {
  api: ['Enfluvir', 'Oseltamivir', 'Parasetamol', 'Setirizin'],
  demo: ['Kurgulin', 'Fiktivol', 'Demokombin', 'Şifalin'],
} as const;

type Loaded =
  | { status: 'error'; error: unknown }
  | { status: 'success'; items: MedicationSearchItem[]; total: number; loadingMore: boolean; moreError: boolean };
type Settled = Loaded & { key: string };
type SearchState = { status: 'idle' } | { status: 'loading' } | Settled;

/** 09 · İlaç Ara — GET /api/v1/medicines (API mode) or the fictional catalogue (Demo mode). */
export default function SearchScreen() {
  const { colors } = useTheme();
  const { settings } = useSettings();
  const catalog = useCatalog(settings.dataMode);

  const [query, setQuery] = useState('');
  const debounced = useDebouncedValue(query.trim(), SEARCH_DEBOUNCE_MS);
  const [attempt, setAttempt] = useState(0);
  const [demoScenario, setDemoScenario] = useState<'empty' | 'networkError' | null>(null);
  const [settled, setSettled] = useState<Settled | null>(null);
  // Identifies the current request; responses for older keys are ignored.
  const requestKey = `${catalog.mode}|${debounced}|${attempt}`;

  useEffect(() => {
    if (!debounced) return;
    let active = true;
    catalog
      .searchMedicines(debounced, 0)
      .then((page) => {
        if (active) {
          setSettled({ key: requestKey, status: 'success', items: page.items, total: page.total, loadingMore: false, moreError: false });
        }
      })
      .catch((error: unknown) => active && setSettled({ key: requestKey, status: 'error', error }));
    return () => {
      active = false;
    };
  }, [catalog, debounced, requestKey]);

  const state: SearchState = !debounced
    ? { status: 'idle' }
    : settled && settled.key === requestKey
      ? settled
      : { status: 'loading' };

  const loadMore = () => {
    if (state.status !== 'success' || state.loadingMore) return;
    const key = requestKey;
    setSettled({ ...state, key, loadingMore: true, moreError: false });
    catalog
      .searchMedicines(debounced, state.items.length)
      .then((page) =>
        setSettled((current) =>
          current?.key === key && current.status === 'success'
            ? { ...current, items: [...current.items, ...page.items], total: page.total, loadingMore: false }
            : current,
        ),
      )
      .catch(() =>
        setSettled((current) =>
          current?.key === key && current.status === 'success' ? { ...current, loadingMore: false, moreError: true } : current,
        ),
      );
  };

  const openMedication = (item: MedicationSearchItem) =>
    router.push({ pathname: '/medication/[id]', params: { id: item.id, source: catalog.mode } });

  const showDemoState = settings.dataMode === 'demo' ? demoScenario : null;

  return (
    <Screen
      keyboardAvoiding
      header={
        <AppHeader
          title="İlaç Ara"
          titleStyle="large"
          right={settings.dataMode === 'demo' ? <DemoBadge /> : undefined}
        />
      }
    >
      <SearchInput
        value={query}
        onChangeText={(text) => {
          setDemoScenario(null);
          setQuery(text);
        }}
        autoFocus
      />

      <View style={styles.body}>
        {showDemoState === 'empty' ? (
          <EmptyState
            overline="Demo durumu"
            title="Sonuç bulunamadı"
            description="Aradığınız ilaç için kayıt bulunamadı. Yazımı kontrol edin veya kutuyu tarayın."
            primaryAction={{ label: 'Kutuyu Tara', onPress: () => router.navigate('/scan') }}
            secondaryAction={{ label: 'Demo durumunu kapat', onPress: () => setDemoScenario(null) }}
          />
        ) : null}
        {showDemoState === 'networkError' ? (
          <StateView
            icon={WifiOff}
            tone="error"
            overline="Demo durumu"
            title="İnternet bağlantısı yok"
            description="Tanıma, arama ve asistan için bağlantı gerekiyor. Wi-Fi veya mobil veriyi kontrol edin."
            primaryAction={{ label: 'Tekrar Dene', onPress: () => setDemoScenario(null) }}
            testID="error-state"
          />
        ) : null}

        {!showDemoState && state.status === 'idle' ? (
          <>
            <AppText variant="bodySm" weight={fontFamily.semibold} color={colors.text.secondary}>
              Önerilen aramalar
            </AppText>
            <View style={styles.suggestions}>
              {SUGGESTIONS[settings.dataMode].map((suggestion) => (
                <Pressable
                  key={suggestion}
                  accessibilityRole="button"
                  accessibilityLabel={`${suggestion} ara`}
                  onPress={() => setQuery(suggestion)}
                  style={({ pressed }) => [
                    styles.suggestion,
                    { borderColor: colors.border.default, backgroundColor: colors.bg.surface, opacity: pressed ? 0.8 : 1 },
                  ]}
                >
                  <Search size={18} color={colors.text.secondary} />
                  <AppText variant="body">{suggestion}</AppText>
                </Pressable>
              ))}
            </View>
            <View style={[styles.info, { backgroundColor: colors.accent.soft }]}>
              <Info size={22} color={colors.accent.text} />
              <AppText variant="bodySm" color={colors.text.primary} style={styles.flex}>
                Benzer ürünlerin güç ve formları farklı olabilir. Sonuçlarda{' '}
                <AppText variant="bodySm" weight={fontFamily.bold} color={colors.accent.text}>
                  güç
                </AppText>{' '}
                koyu etiketle,{' '}
                <AppText variant="bodySm" weight={fontFamily.bold} color={colors.accent.text}>
                  form
                </AppText>{' '}
                gri etiketle gösterilir.
              </AppText>
            </View>
            {settings.dataMode === 'demo' ? (
              <DemoBox title="Demo durumları">
                <AppButton label="Sonuç yok" variant="secondary" size="sm" style={styles.flex} onPress={() => setDemoScenario('empty')} />
                <AppButton label="Ağ hatası" variant="secondary" size="sm" style={styles.flex} onPress={() => setDemoScenario('networkError')} />
              </DemoBox>
            ) : (
              <AppText variant="caption" color={colors.text.muted}>
                Kaynak: MediLens veri tabanı (API). Kayıt yoksa sonuç listesi boş görünür.
              </AppText>
            )}
          </>
        ) : null}

        {!showDemoState && state.status === 'loading' ? <LoadingState message="Aranıyor..." /> : null}

        {!showDemoState && state.status === 'error' ? (
          <ErrorState error={state.error} onRetry={() => setAttempt((value) => value + 1)} />
        ) : null}

        {!showDemoState && state.status === 'success' && state.items.length === 0 ? (
          <EmptyState
            title="Sonuç bulunamadı"
            description={`“${debounced}” için kayıt yok. Ürün henüz veri tabanında olmayabilir.`}
            primaryAction={{ label: 'Kutuyu Tara', onPress: () => router.navigate('/scan') }}
            secondaryAction={{ label: 'Aramayı temizle', onPress: () => setQuery('') }}
          />
        ) : null}

        {!showDemoState && state.status === 'success' && state.items.length > 0 ? (
          <View style={styles.results} testID="search-results">
            <AppText variant="bodySm" color={colors.text.secondary} accessibilityLiveRegion="polite">
              {state.total} sonuç
            </AppText>
            {state.items.map((item) => (
              <MedicationCard
                key={item.id}
                name={item.brand_name}
                subtitle={item.manufacturer ?? undefined}
                onPress={() => openMedication(item)}
                testID={`result-${item.id}`}
              />
            ))}
            {state.items.length < state.total ? (
              <AppButton
                label={state.moreError ? 'Tekrar dene' : 'Daha fazla göster'}
                variant="secondary"
                size="md"
                loading={state.loadingMore}
                onPress={loadMore}
                testID="load-more"
              />
            ) : null}
          </View>
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  body: { marginTop: space.xl, gap: space.lg },
  suggestions: { flexDirection: 'row', flexWrap: 'wrap', gap: space.md },
  suggestion: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.sm,
    borderWidth: 1,
    borderRadius: radius.md,
    paddingHorizontal: space.lg,
    minHeight: 44,
  },
  info: { flexDirection: 'row', gap: space.md, borderRadius: radius.lg, padding: space.lg },
  results: { gap: space.md },
  flex: { flex: 1 },
});
