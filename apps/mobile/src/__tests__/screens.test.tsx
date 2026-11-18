/** Screen tests on the real Expo Router app directory, with explicitly mocked network. */
import { StyleSheet } from 'react-native';
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';

import { DEMO_IDS } from '@/data/demo/demoData';
import { dark, light } from '@/theme/tokens';

import {
  KT_ID,
  KUB_ID,
  PRODUCT_ID,
  apiKtSections,
  apiProduct,
  mockApi,
  notFound,
  preloadAppRoutes,
  renderApp,
  seedSettings,
  storedSettings,
} from './helpers';

const WAIT = { timeout: 3000 };

// Route modules load during file evaluation, not inside the first test's timeout.
preloadAppRoutes();

function emptySearch() {
  return { body: { items: [], total: 0, limit: 20, offset: 0 } };
}

// --- Onboarding, home, navigation ---------------------------------------------------------

describe('onboarding and navigation', () => {
  it('shows onboarding on first launch, then the home screen', async () => {
    await seedSettings({ onboardingComplete: false });
    await renderApp('/');
    expect(await screen.findByText('İlacınızı Tanıyın, Bilgiye Güvenle Ulaşın.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText(/doktor veya eczacı önerisinin yerine geçmez/)).toBeTruthy();

    await fireEvent.press(screen.getByTestId('onboarding-start'));
    expect(await screen.findByText('Bugün hangi ilacı öğrenmek istersiniz?', {}, WAIT)).toBeTruthy();
    expect((await storedSettings()).onboardingComplete).toBe(true);
  });

  it('home shows the design shortcuts and the bottom navigation with labels', async () => {
    await seedSettings();
    await renderApp('/');
    expect(await screen.findByText('İlacını Tara', {}, WAIT)).toBeTruthy();
    for (const label of ['Ana Sayfa', 'Tara', 'Asistan']) {
      expect(screen.getByRole('tab', { name: label })).toBeTruthy();
    }
    expect(screen.getByLabelText('Ayarlar')).toBeTruthy();
    expect(screen.getByText('Barkod Tara')).toBeTruthy();
    expect(screen.getByText('MediLens AI Asistan')).toBeTruthy();
  });

  it('navigates from home to search and back', async () => {
    await seedSettings();
    await renderApp('/');
    await fireEvent.press(await screen.findByTestId('home-search', {}, WAIT));
    expect(await screen.findByText('Önerilen aramalar', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('header-back'));
    expect(await screen.findByText('İlacını Tara', {}, WAIT)).toBeTruthy();
  });

  it('switches tabs predictably', async () => {
    await seedSettings();
    await renderApp('/');
    await fireEvent.press(await screen.findByTestId('tab-assistant', {}, WAIT));
    expect(await screen.findByText('Kaynak destekli ilaç bilgileri', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('tab-index'));
    expect(await screen.findByText('Bugün hangi ilacı öğrenmek istersiniz?', {}, WAIT)).toBeTruthy();
  });

  it.each(['/product/not-a-uuid', `/product/${PRODUCT_ID}?source=prod`, '/medication/123', '/document/x', '/info/secrets'])(
    'rejects invalid deep-link parameters: %s',
    async (url) => {
      await seedSettings();
      mockApi(() => undefined);
      await renderApp(url);
      expect(await screen.findByText('Geçersiz bağlantı', {}, WAIT)).toBeTruthy();
    },
  );
});

// --- Theme -----------------------------------------------------------------------------------------

describe('theme settings', () => {
  function background() {
    return StyleSheet.flatten(screen.getByTestId('settings-screen').props.style).backgroundColor;
  }

  it('switches between light and dark and persists the choice', async () => {
    await seedSettings({ themePreference: 'light' });
    await renderApp('/settings');
    await screen.findByText('GÖRÜNÜM', {}, WAIT);
    expect(background()).toBe(light.bg.base);

    await fireEvent.press(screen.getByRole('radio', { name: 'Koyu' }));
    await waitFor(() => expect(background()).toBe(dark.bg.base));
    expect((await storedSettings()).themePreference).toBe('dark');

    await fireEvent.press(screen.getByRole('radio', { name: 'Açık' }));
    await waitFor(() => expect(background()).toBe(light.bg.base));
  });

  it('toggles accessibility preferences and the data source', async () => {
    await seedSettings();
    await renderApp('/settings');
    await screen.findByText('ERİŞİLEBİLİRLİK', {}, WAIT);
    await fireEvent(screen.getByTestId('switch-high-contrast'), 'valueChange', true);
    await fireEvent(screen.getByTestId('switch-reduce-motion'), 'valueChange', true);
    await fireEvent.press(screen.getByRole('radio', { name: 'Demo' }));
    await waitFor(() =>
      expect(screen.getByRole('radio', { name: 'Demo' }).props.accessibilityState).toMatchObject({ selected: true }),
    );
    expect(await storedSettings()).toMatchObject({ highContrast: true, reduceMotion: true, dataMode: 'demo' });
  });

  it('opens privacy and medical disclaimer pages', async () => {
    await seedSettings();
    await renderApp('/settings');
    await fireEvent.press(await screen.findByTestId('open-disclaimer', {}, WAIT));
    expect(await screen.findByText(/İlaç Takip Sistemi/, {}, WAIT)).toBeTruthy();
  });
});

// --- Search (API mode) -----------------------------------------------------------------------------

describe('medication search', () => {
  it('debounces input and shows API results', async () => {
    await seedSettings();
    const fetchMock = mockApi((path, url) =>
      path === '/medicines'
        ? {
            body: {
              items: [{ id: '77777777-7777-4777-8777-777777777777', brand_name: 'Testilin', manufacturer: 'Test Laboratuvarı' }],
              total: 1,
              limit: 20,
              offset: Number(url.searchParams.get('offset')),
            },
          }
        : undefined,
    );
    await renderApp('/search');
    const input = await screen.findByTestId('search-input', {}, WAIT);
    await fireEvent.changeText(input, 'te');
    await fireEvent.changeText(input, 'test');
    expect(await screen.findByText('Testilin', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('1 sonuç')).toBeTruthy();
    // Debounced: only the final query was sent.
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain('query=test');
  });

  it('shows an empty state for an empty database', async () => {
    await seedSettings();
    mockApi((path) => (path === '/medicines' ? emptySearch() : undefined));
    await renderApp('/search');
    await fireEvent.changeText(await screen.findByTestId('search-input', {}, WAIT), 'kurgulin');
    expect(await screen.findByText('Sonuç bulunamadı', {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('demo-badge')).toBeNull(); // no silent demo substitution
  });

  it('shows a network error with a working retry', async () => {
    await seedSettings();
    let fail = true;
    mockApi((path) => {
      if (path !== '/medicines') return undefined;
      return fail ? 'network-error' : emptySearch();
    });
    await renderApp('/search');
    await fireEvent.changeText(await screen.findByTestId('search-input', {}, WAIT), 'abc');
    expect(await screen.findByText('İnternet bağlantısı yok', {}, WAIT)).toBeTruthy();
    fail = false;
    await fireEvent.press(screen.getByText('Tekrar Dene'));
    expect(await screen.findByText('Sonuç bulunamadı', {}, WAIT)).toBeTruthy();
  });

  it('paginates with "Daha fazla göster"', async () => {
    await seedSettings();
    const item = (n: number) => ({ id: `77777777-7777-4777-8777-${String(n).padStart(12, '0')}`, brand_name: `Ürün ${n}`, manufacturer: null });
    const fetchMock = mockApi((path, url) => {
      if (path !== '/medicines') return undefined;
      const offset = Number(url.searchParams.get('offset'));
      const count = offset === 0 ? 20 : 5;
      return { body: { items: Array.from({ length: count }, (_, i) => item(offset + i)), total: 25, limit: 20, offset } };
    });
    await renderApp('/search');
    await fireEvent.changeText(await screen.findByTestId('search-input', {}, WAIT), 'ürün');
    expect(await screen.findByText('Ürün 0', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('load-more'));
    expect(await screen.findByText('Ürün 24', {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('load-more')).toBeNull();
    expect(String(fetchMock.mock.calls[1][0])).toContain('offset=20');
  });

  it('uses the fictional catalogue in demo mode without network access', async () => {
    await seedSettings({ dataMode: 'demo' });
    const fetchMock = mockApi(() => undefined);
    await renderApp('/search');
    expect(await screen.findByTestId('demo-badge', {}, WAIT)).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('search-input'), 'ŞİFA');
    expect(await screen.findByText('Şifalin', {}, WAIT)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

// --- Medication / product detail ----------------------------------------------------------------

describe('product detail', () => {
  it('renders API data, KT sections verbatim and source references', async () => {
    await seedSettings();
    mockApi((path) => {
      if (path === `/products/${PRODUCT_ID}`) return { body: apiProduct };
      if (path === `/documents/${KT_ID}/sections`) return { body: apiKtSections };
      return undefined;
    });
    await renderApp(`/product/${PRODUCT_ID}?source=api`);
    expect(await screen.findByText('Testilin 200 mg + 50 mg', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Kaynak: Resmi ürün belgeleri (KÜB, KT)')).toBeTruthy();
    expect(screen.getByText('Testazol 200 mg / 1 tablet')).toBeTruthy();
    // KT section 1 is open by default and shows the original text.
    expect(await screen.findByText('Sentetik bölüm 1 metni.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Olası Yan Etkiler')).toBeTruthy();
    expect(screen.getByText('Kullanma Talimatı (KT)')).toBeTruthy();
    expect(screen.getByText('Kısa Ürün Bilgisi (KÜB)')).toBeTruthy();
    expect(screen.queryByTestId('demo-content-notice')).toBeNull();
    expect(screen.queryByText(/Örnek içerik/)).toBeNull();
  });

  it('shows no medical content when no official documents exist', async () => {
    await seedSettings();
    mockApi((path) => (path === `/products/${PRODUCT_ID}` ? { body: { ...apiProduct, documents: [] } } : undefined));
    await renderApp(`/product/${PRODUCT_ID}?source=api`);
    expect(await screen.findByTestId('no-documents', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Yayımlanmış resmi belge bulunmuyor')).toBeTruthy();
    expect(screen.queryByText('Ne İşe Yarar?')).toBeNull();
  });

  it('handles a missing product with a 404 state', async () => {
    await seedSettings();
    mockApi(() => notFound('Product not found.'));
    await renderApp(`/product/${PRODUCT_ID}?source=api`);
    expect(await screen.findByText('Ürün bulunamadı', {}, WAIT)).toBeTruthy();
  });

  it('labels demo product details as sample content', async () => {
    await seedSettings();
    mockApi(() => undefined);
    await renderApp(`/product/${DEMO_IDS.kurgulin500}?source=demo`);
    expect(await screen.findByTestId('demo-content-notice', {}, WAIT)).toBeTruthy();
    expect(screen.getAllByTestId('demo-badge').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/kurgusal kaynak/).length).toBeGreaterThan(0);
  });

  it('lists product variants of a medication (API)', async () => {
    await seedSettings();
    mockApi((path) =>
      path === `/medicines/${apiProduct.medication_id}`
        ? {
            body: {
              id: apiProduct.medication_id,
              brand_name: 'Testilin',
              manufacturer: null,
              products: [
                { id: PRODUCT_ID, strength: '200 mg + 50 mg', pharmaceutical_form: 'tablet', package_description: null, status: 'discontinued', active_ingredients: ['Testazol', 'Örnekamin'] },
              ],
            },
          }
        : undefined,
    );
    await renderApp(`/medication/${apiProduct.medication_id}?source=api`);
    expect(await screen.findByText('Testilin 200 mg + 50 mg', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Etken madde: Testazol, Örnekamin')).toBeTruthy();
    expect(screen.getByText('Durum: piyasada değil')).toBeTruthy();
  });

  it('shows document sections ordered by section_order', async () => {
    await seedSettings();
    mockApi((path) => (path === `/documents/${KT_ID}/sections` ? { body: apiKtSections } : undefined));
    await renderApp(`/document/${KT_ID}?source=api&section=4`);
    expect(await screen.findByText('Sentetik bölüm 4 metni.', {}, WAIT)).toBeTruthy();
    const headings = screen.getAllByRole('button').map((node) => node.props.accessibilityLabel).filter((label: string | undefined) => label?.match(/^(KULLANMA|\d\.)/));
    expect(headings).toEqual(['KULLANMA TALİMATI', '1. TESTİLİN nedir ve ne için kullanılır?', '4. Olası yan etkiler nelerdir?']);
  });

  it('reports a nonpublic document as not found', async () => {
    await seedSettings();
    mockApi(() => notFound('Document not found.'));
    await renderApp(`/document/${KUB_ID}?source=api`);
    expect(await screen.findByText('Belge bulunamadı', {}, WAIT)).toBeTruthy();
  });
});

// --- Recognition demo -------------------------------------------------------------------------------

describe('recognition demo', () => {
  it('lets the user pick a scenario and labels the match as simulated', async () => {
    await seedSettings();
    await renderApp('/scan/analyzing');
    expect(await screen.findByText('Demo · gerçek görüntü analizi yapılmıyor.', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('scenario-matched'));
    expect(await screen.findByText('Eşleşme bulundu (demo)', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('DEMO · SİMÜLE TANIMA')).toBeTruthy();
    expect(screen.queryByText(/AI TANIMASI/i)).toBeNull();
    expect(screen.getByTestId('demo-badge')).toBeTruthy();
  });

  it('requires a selection before confirming multiple candidates', async () => {
    await seedSettings();
    await renderApp('/scan/result?status=needsConfirmation');
    const confirm = await screen.findByTestId('confirm-candidate', {}, WAIT);
    expect(confirm.props.accessibilityState).toMatchObject({ disabled: true });
    await fireEvent.press(screen.getByTestId('candidate-250 mg'));
    await waitFor(() => expect(screen.getByTestId('confirm-candidate').props.accessibilityState).toMatchObject({ disabled: false }));
    await fireEvent.press(screen.getByTestId('confirm-candidate'));
    expect(await screen.findByText('Bu ilacı onaylıyor musunuz?', {}, WAIT)).toBeTruthy();
  });

  it('shows reasons and next actions when not recognised', async () => {
    await seedSettings();
    await renderApp('/scan/result?status=notFound');
    expect(await screen.findByText('İlaç güvenilir şekilde tanınamadı.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Ürün henüz veri tabanımızda olmayabilir')).toBeTruthy();
    expect(screen.getByTestId('rescan')).toBeTruthy();
  });

  it('rejects unknown result states', async () => {
    await seedSettings();
    await renderApp('/scan/result?status=verified');
    expect(await screen.findByText('Geçersiz bağlantı', {}, WAIT)).toBeTruthy();
  });
});

// --- Barcode ----------------------------------------------------------------------------------------

describe('barcode screen', () => {
  it('validates manual GTINs and queries the real API', async () => {
    await seedSettings();
    const fetchMock = mockApi((path) => (path.startsWith('/products/by-gtin/') ? notFound('Product not found.') : undefined));
    await renderApp('/barcode');
    await fireEvent.press(await screen.findByTestId('barcode-manual', {}, WAIT));
    await fireEvent.changeText(screen.getByTestId('gtin-input'), '2000000000009');
    await fireEvent.press(screen.getByText('Ürünü bul'));
    expect((await screen.findByTestId('gtin-message', {}, WAIT)).props.children).toContain('kontrol hanesi');
    expect(fetchMock).not.toHaveBeenCalled();

    await fireEvent.changeText(screen.getByTestId('gtin-input'), '2000000000022');
    await fireEvent.press(screen.getByText('Ürünü bul'));
    await waitFor(() => expect(screen.getByTestId('gtin-message').props.children).toContain('bulunamadı'));
    expect(String(fetchMock.mock.calls[0][0])).toContain('/products/by-gtin/02000000000022');
  });

  it('demo read never claims authenticity verification', async () => {
    await seedSettings();
    mockApi(() => undefined);
    await renderApp('/barcode');
    await fireEvent.press(await screen.findByTestId('barcode-demo-read', {}, WAIT));
    expect(await screen.findByText('Barkod okundu (demo)', {}, WAIT)).toBeTruthy();
    expect(screen.getAllByText(/orijinal olduğunu doğrulamaz/).length).toBeGreaterThan(0);
  });
});

// --- Assistant ---------------------------------------------------------------------------------------

describe('assistant (demo)', () => {
  it('answers with labelled demo replies and cites existing sections only', async () => {
    await seedSettings({ dataMode: 'demo' });
    mockApi(() => undefined);
    await renderApp(`/assistant?productId=${DEMO_IDS.kurgulin500}&source=demo`);
    expect(await screen.findByText(/Kurgulin 500 mg · Fiktivol/, {}, WAIT)).toBeTruthy();

    await fireEvent.changeText(screen.getByTestId('assistant-input'), 'Bu ilaç ne için kullanılır?');
    await fireEvent.press(screen.getByTestId('assistant-send'));
    expect(await screen.findByTestId('assistant-typing', {}, WAIT)).toBeTruthy();
    expect(await screen.findByText(/demo yanıtıdır/, {}, WAIT)).toBeTruthy();
    expect(screen.getAllByText('DEMO YANIT').length).toBeGreaterThan(0);
    expect(screen.getByText('KÜB · Bölüm 4.1')).toBeTruthy();
    expect(screen.getByText('KT · Bölüm 1')).toBeTruthy();
  });

  it('refuses dosing questions and shows the empty-state suggestions', async () => {
    await seedSettings({ dataMode: 'demo' });
    await renderApp('/assistant');
    expect(await screen.findByText('Önerilen sorular', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Günde kaç tane almalıyım?'));
    expect(await screen.findByText(/Kişisel doz önerisi veremem/, {}, WAIT)).toBeTruthy();
  });

  it('shows the error state and retries', async () => {
    await seedSettings({ dataMode: 'demo' });
    await renderApp('/assistant');
    await fireEvent.press(await screen.findByTestId('assistant-demo-error', {}, WAIT));
    await fireEvent.press(screen.getByText('Nasıl saklanmalı?'));
    expect(await screen.findByText('Asistan şu an yanıt veremiyor', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Tekrar Dene'));
    expect(await screen.findByText(/Saklama koşulları/, {}, WAIT)).toBeTruthy();
  });

  it('send button is disabled for empty input', async () => {
    await seedSettings();
    await renderApp('/assistant');
    const send = await screen.findByTestId('assistant-send', {}, WAIT);
    expect(send.props.accessibilityState).toMatchObject({ disabled: true });
    expect(screen.getByLabelText('Soru yazın')).toBeTruthy();
  });
});
