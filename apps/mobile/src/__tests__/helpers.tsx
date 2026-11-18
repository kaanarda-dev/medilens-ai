/**
 * Test helpers: render the real Expo Router app directory, seed persisted settings and mock
 * the network explicitly (every request must match a handler).
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { getMockContext, renderRouter } from 'expo-router/testing-library';
import type { ReactNode } from 'react';

import { CatalogContext, apiCatalog } from '@/data/catalog';
import { createDemoCatalog } from '@/data/demo/demoCatalog';
import { SETTINGS_STORAGE_KEY } from '@/settings/SettingsProvider';
import type { Settings } from '@/settings/SettingsProvider';

export const API = 'http://localhost:8000/api/v1';

export async function seedSettings(settings: Partial<Settings> = {}) {
  await AsyncStorage.clear();
  await AsyncStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify({ onboardingComplete: true, ...settings }));
}

export async function storedSettings(): Promise<Partial<Settings>> {
  return JSON.parse((await AsyncStorage.getItem(SETTINGS_STORAGE_KEY)) ?? '{}');
}

type MockReply = { status?: number; body?: unknown } | 'network-error';
type Handler = (path: string, url: URL) => MockReply | undefined;

/** Replaces fetch with a handler; unmatched requests fail the test loudly. */
export function mockApi(handler: Handler): jest.Mock {
  const fetchMock = jest.fn(async (input: string) => {
    const url = new URL(input);
    const reply = handler(url.pathname.replace('/api/v1', ''), url);
    if (reply === undefined) throw new Error(`Unmocked request: ${input}`);
    if (reply === 'network-error') throw new TypeError('Network request failed');
    const status = reply.status ?? 200;
    return {
      status,
      ok: status >= 200 && status < 300,
      headers: { get: (name: string) => (name.toLowerCase() === 'content-type' ? 'application/json' : null) },
      text: async () => JSON.stringify(reply.body ?? {}),
    };
  });
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  return fetchMock;
}

export function notFound(message = 'Not found.') {
  return { status: 404, body: { error: { code: 'not_found', message, request_id: 'test' } } };
}

const APP_DIR = './src/app';

/**
 * Loads (and Babel-transforms) every route module while the test file is being evaluated.
 *
 * `renderRouter` otherwise requires the whole route tree lazily during the first render, so the
 * one-off module cost (over 30 s per worker with a cold transform cache) was charged to the first
 * test of each screen suite and made exactly that test time out. Preloading moves this cost out
 * of the per-test budget without raising any timeout; the module registry is shared with
 * `renderRouter`, which then finds every route already loaded.
 */
export function preloadAppRoutes() {
  const context = getMockContext(APP_DIR) as unknown as ((key: string) => unknown) & { keys(): string[] };
  for (const key of context.keys()) context(key);
}

/** Renders the real app at `url`; the demo catalogue responds without artificial delay. */
export function renderApp(url: string) {
  const sources = { api: apiCatalog, demo: createDemoCatalog({ delayMs: 0 }) };
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <CatalogContext.Provider value={sources}>{children}</CatalogContext.Provider>
  );
  return renderRouter(APP_DIR, { initialUrl: url, wrapper: Wrapper });
}

export const PRODUCT_ID = '11111111-1111-4111-8111-111111111111';
export const MEDICATION_ID = '22222222-2222-4222-8222-222222222222';
export const KT_ID = '33333333-3333-4333-8333-333333333333';
export const KUB_ID = '44444444-4444-4444-8444-444444444444';

/** A realistic API product response (fictional record, as served by the backend). */
export const apiProduct = {
  id: PRODUCT_ID,
  medication_id: MEDICATION_ID,
  brand_name: 'Testilin',
  manufacturer: 'Test Laboratuvarı (kurgusal)',
  strength: '200 mg + 50 mg',
  pharmaceutical_form: 'tablet',
  package_description: '30 tablet',
  status: 'active',
  active_ingredients: [
    { id: '55555555-5555-4555-8555-555555555555', name: 'Testazol', amount: '200', unit: 'mg', concentration_basis: '1 tablet' },
    { id: '66666666-6666-4666-8666-666666666666', name: 'Örnekamin', amount: '50', unit: 'mg', concentration_basis: '1 tablet' },
  ],
  identifiers: [{ identifier_type: 'gtin', identifier_value: '02000000000015' }],
  documents: [
    {
      id: KT_ID,
      document_type: 'KT',
      title: 'Testilin KT (kurgusal)',
      document_version: '3',
      publication_date: '2025-06-01',
      verified_at: '2025-06-02T09:00:00Z',
      status: 'current',
      source_url: 'https://example.invalid/testilin-kt.pdf',
    },
    {
      id: KUB_ID,
      document_type: 'KUB',
      title: 'Testilin KÜB (kurgusal)',
      document_version: '2',
      publication_date: '2025-06-01',
      verified_at: '2025-06-02T09:00:00Z',
      status: 'current',
      source_url: 'https://example.invalid/testilin-kub.pdf',
    },
  ],
};

export const apiKtSections = {
  document_id: KT_ID,
  document_type: 'KT',
  title: 'Testilin KT (kurgusal)',
  status: 'current',
  items: [
    { section_key: '1', heading: '1. TESTİLİN nedir ve ne için kullanılır?', content: 'Sentetik bölüm 1 metni.', page_number: 1, section_order: 1 },
    { section_key: '4', heading: '4. Olası yan etkiler nelerdir?', content: 'Sentetik bölüm 4 metni.', page_number: 2, section_order: 4 },
    { section_key: 'preamble', heading: 'KULLANMA TALİMATI', content: 'Giriş.', page_number: 1, section_order: 0 },
  ],
};
