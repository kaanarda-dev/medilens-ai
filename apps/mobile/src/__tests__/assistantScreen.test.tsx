/**
 * Assistant screen in API mode against a mocked POST /assistant/ask (fictional data), plus
 * demo/API isolation. Proves the client behaviour only - not retrieval quality.
 */
import { act } from '@testing-library/react-native';
import { router } from 'expo-router';
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';

import type { AssistantAnswer } from '@/api/types';
import { DEMO_IDS } from '@/data/demo/demoData';
import { turkishUpperCase } from '@/lib/turkish';

import { API, KUB_ID, PRODUCT_ID, apiProduct, mockApi, preloadAppRoutes, renderApp, seedSettings } from './helpers';

const WAIT = { timeout: 3000 };

// Route modules load during file evaluation, not inside the first test's timeout.
preloadAppRoutes();
const OTHER_ID = '99999999-9999-4999-8999-999999999999';

function answer(overrides: Partial<AssistantAnswer> = {}): AssistantAnswer {
  return {
    status: 'answered',
    evidence_status: 'sufficient',
    mode: 'extractive',
    message: 'Resmî belgelerde sorunuzla ilgili şu bölümler bulundu. Aşağıdaki metinler belgelerden aynen alıntıdır; yapay zekâ tarafından üretilmemiştir.',
    excerpts: [{ citation_id: 'S1', text: '25°C altındaki oda sıcaklığında saklayınız (kurgusal).' }],
    statements: [],
    citations: [
      {
        id: 'S1',
        document_id: KUB_ID,
        document_type: 'KUB',
        document_title: 'Testilin KÜB (kurgusal)',
        document_version: '2',
        publication_date: '2025-06-01',
        section_id: '88888888-8888-4888-8888-888888888888',
        section_key: '6.4',
        section_heading: '6.4. Saklamaya yönelik özel tedbirler',
        page_number: 6,
        passage_index: 0,
        char_start: 0,
        char_end: 54,
      },
    ],
    safety: { status: 'allowed', category: null },
    product: { id: PRODUCT_ID, brand_name: 'Testilin', strength: '200 mg + 50 mg', pharmaceutical_form: 'tablet' },
    notices: [],
    processing_ms: 12,
    disclaimer: 'Bilgiler yalnızca resmî ürün belgelerinden alınır; doktor ya da eczacı önerisinin yerine geçmez.',
    ...overrides,
  };
}

type Reply = { status?: number; body?: unknown } | 'network-error';

function mockBackend(reply: () => Reply) {
  return mockApi((path) => {
    if (path === `/products/${PRODUCT_ID}` || path === `/products/${OTHER_ID}`) return { body: apiProduct };
    if (path === '/assistant/ask') return reply();
    return undefined;
  });
}

async function openAssistant(productId: string | null = PRODUCT_ID) {
  await seedSettings();
  await renderApp(productId ? `/assistant?productId=${productId}&source=api` : '/assistant');
  await screen.findByText('MediLens AI Asistan', {}, WAIT);
}

async function send(question: string) {
  await fireEvent.changeText(screen.getByTestId('assistant-input'), question);
  await fireEvent.press(screen.getByTestId('assistant-send'));
}

describe('assistant (API mode)', () => {
  it('sends the selected product and question and shows cited excerpts', async () => {
    const fetchMock = mockBackend(() => ({ body: answer() }));
    await openAssistant();
    expect(await screen.findByText(/Testilin 200 mg \+ 50 mg/, {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('demo-badge')).toBeNull();

    await send('Nasıl saklanmalı?');
    expect(await screen.findByText('25°C altındaki oda sıcaklığında saklayınız (kurgusal).', {}, WAIT)).toBeTruthy();
    const call = fetchMock.mock.calls.find(([url]) => String(url) === `${API}/assistant/ask`);
    expect(call?.[1]).toMatchObject({ method: 'POST' });
    expect(JSON.parse(call?.[1].body)).toEqual({ product_id: PRODUCT_ID, question: 'Nasıl saklanmalı?' });
    expect(screen.getByText(turkishUpperCase('Belge alıntısı · yapay zekâ üretimi değil'))).toBeTruthy();
    expect(screen.queryByText('DEMO YANIT')).toBeNull();
    expect(screen.getByText('KÜB · Bölüm 6.4')).toBeTruthy();
    expect(screen.getByText(/Sürüm 2 · Yayım 01.06.2025 · s. 6/)).toBeTruthy();

    await fireEvent.press(screen.getByTestId('assistant-source-1'));
    await waitFor(() => expect(screen).toHavePathname(`/document/${KUB_ID}`), WAIT);
    expect(screen).toHaveSearchParams({ id: KUB_ID, source: 'api', section: '6.4' });
  });

  it('labels generated statements and their sources', async () => {
    mockBackend(() => ({
      body: answer({
        mode: 'llm',
        excerpts: [],
        statements: [{ text: 'Ürün 25°C altında saklanır.', citation_ids: ['S1'] }],
        message: 'Aşağıdaki özet yalnızca alıntılanan resmî belge bölümlerine dayanılarak otomatik oluşturuldu.',
      }),
    }));
    await openAssistant();
    await send('Nasıl saklanmalı?');
    expect(await screen.findByText(turkishUpperCase('Kaynaklı otomatik özet'), {}, WAIT)).toBeTruthy();
    expect(screen.getByText(/Ürün 25°C altında saklanır\./)).toBeTruthy();
  });

  it('shows insufficient evidence and refusals without answers', async () => {
    let reply: AssistantAnswer = answer({
      status: 'insufficient_evidence',
      evidence_status: 'insufficient',
      message: 'Resmî belgelerde bu soruyu güvenilir şekilde yanıtlayacak bir bölüm bulunamadı.',
      excerpts: [],
      citations: [],
    });
    mockBackend(() => ({ body: reply }));
    await openAssistant();
    await send('Kalp ritmine etkisi var mı?');
    expect(await screen.findByText('Güvenilir bilgi bulunamadı', {}, WAIT)).toBeTruthy();
    expect(screen.queryByText('Kaynaklar')).toBeNull();

    reply = answer({
      status: 'refused',
      evidence_status: 'not_evaluated',
      safety: { status: 'refused', category: 'personal_dosing' },
      message: 'Kişisel doz önerisi veya kullanım kararı veremem.',
      excerpts: [],
    });
    await send('Günde kaç tane almalıyım?');
    expect(await screen.findByText('Kişisel doz önerisi veya kullanım kararı veremem.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('İlgili resmî bölümler')).toBeTruthy();
  });

  it('recovers from network errors without demo fallback', async () => {
    let online = false;
    mockBackend(() => (online ? { body: answer() } : 'network-error'));
    await openAssistant();
    await send('Nasıl saklanmalı?');
    expect(await screen.findByText(/Sunucuya ulaşılamadı/, {}, WAIT)).toBeTruthy();
    expect(screen.queryByText(/demo yanıtıdır/)).toBeNull();
    online = true;
    await fireEvent.press(screen.getByText('Tekrar Dene'));
    expect(await screen.findByText('25°C altındaki oda sıcaklığında saklayınız (kurgusal).', {}, WAIT)).toBeTruthy();
  });

  it('maps validation and timeout errors', async () => {
    mockBackend(() => ({ status: 504, body: { error: { code: 'assistant_timeout', message: 'slow', request_id: 't' } } }));
    await openAssistant();
    await send('Nasıl saklanmalı?');
    expect(await screen.findByText(/zamanında hazırlanamadı/, {}, WAIT)).toBeTruthy();
  });

  it('shows a retryable error for server failures and never a demo answer', async () => {
    mockBackend(() => ({ status: 503, body: { error: { code: 'database_unavailable', message: 'down', request_id: 't' } } }));
    await openAssistant();
    await send('Nasıl saklanmalı?');
    expect(await screen.findByText(/Yanıt alınamadı/, {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Tekrar Dene')).toBeTruthy();
    expect(screen.queryByText(/demo yanıtıdır/)).toBeNull();
    expect(screen.queryByText('25°C altındaki oda sıcaklığında saklayınız (kurgusal).')).toBeNull();
  });

  it('cancels a running request', async () => {
    let signal: AbortSignal | undefined;
    globalThis.fetch = jest.fn((url: string, init?: { signal?: AbortSignal }) => {
      if (String(url).endsWith('/assistant/ask')) {
        signal = init?.signal;
        return new Promise((_, reject) => init?.signal?.addEventListener('abort', () => reject(new Error('aborted'))));
      }
      return Promise.resolve({
        status: 200,
        ok: true,
        headers: { get: () => 'application/json' },
        text: async () => JSON.stringify(apiProduct),
      });
    }) as unknown as typeof fetch;
    await openAssistant();
    await send('Nasıl saklanmalı?');
    expect(await screen.findByTestId('assistant-typing', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('assistant-cancel'));
    expect(await screen.findByText('İstek iptal edildi.', {}, WAIT)).toBeTruthy();
    expect(signal?.aborted).toBe(true);
    expect(screen.queryByTestId('assistant-typing')).toBeNull();
  });

  it('requires a selected product in API mode', async () => {
    const fetchMock = mockBackend(() => ({ body: answer() }));
    await openAssistant(null);
    expect(screen.getByTestId('assistant-select-product')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('assistant-input'), 'Nasıl saklanmalı?');
    expect(screen.getByTestId('assistant-send').props.accessibilityState).toMatchObject({ disabled: true });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('starts a new conversation when the product changes', async () => {
    mockBackend(() => ({ body: answer() }));
    await openAssistant();
    await send('Nasıl saklanmalı?');
    await screen.findByText('25°C altındaki oda sıcaklığında saklayınız (kurgusal).', {}, WAIT);
    await act(async () => router.setParams({ productId: OTHER_ID }));
    await waitFor(() => expect(screen.queryByText('25°C altındaki oda sıcaklığında saklayınız (kurgusal).')).toBeNull(), WAIT);
  });
});

describe('assistant demo/API isolation', () => {
  it('demo mode never calls the assistant endpoint', async () => {
    await seedSettings({ dataMode: 'demo' });
    const fetchMock = mockApi(() => undefined);
    await renderApp(`/assistant?productId=${DEMO_IDS.kurgulin500}&source=demo`);
    await screen.findByText(/Kurgulin 500 mg · Fiktivol/, {}, WAIT);
    await send('Nasıl saklanmalı?');
    expect(await screen.findByText(/Saklama koşulları/, {}, WAIT)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getAllByText('DEMO YANIT').length).toBeGreaterThan(0);
  });
});
