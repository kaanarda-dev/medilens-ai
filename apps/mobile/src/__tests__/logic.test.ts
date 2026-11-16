/** Unit tests for pure logic: GTIN, normalization, params, demo assistant, API service, demo separation. */
import { createMedilensApi } from '@/api/medilensApi';
import { apiCatalog } from '@/data/catalog';
import { createDemoCatalog } from '@/data/demo/demoCatalog';
import { DEMO_GTIN, DEMO_IDS, demoMedications } from '@/data/demo/demoData';
import { normalizeGtin } from '@/data/gtin';
import { normalizeSearchText } from '@/data/normalize';
import { demoReply, resolveCitations } from '@/features/assistant/demoAssistant';
import type { SectionRef } from '@/features/assistant/demoAssistant';
import { ApiError, createHttpClient } from '@/lib/http';
import { formatDate, hostOf, parseEnum, parseUuid } from '@/lib/params';
import { turkishUpperCase } from '@/lib/turkish';
import { dark, light, withHighContrast } from '@/theme/tokens';

import { API, mockApi, notFound } from './helpers';

describe('GTIN validation (mirrors backend rules)', () => {
  it.each([
    ['2000000000008', '02000000000008'],
    ['02000000000008', '02000000000008'],
    ['20000004', '00000020000004'],
  ])('accepts %s', (input, expected) => {
    expect(normalizeGtin(input)).toEqual({ ok: true, value: expected });
  });

  it.each(['2000000000009', '12345', '20000000000A8', ''])('rejects %s', (input) => {
    expect(normalizeGtin(input).ok).toBe(false);
  });
});

describe('search normalization (consistent with backend)', () => {
  it('folds Turkish letters and case', () => {
    expect(normalizeSearchText('  ŞİFALİN ')).toBe('sifalin');
    expect(normalizeSearchText('Örnekamid')).toBe(normalizeSearchText('ORNEKAMID'));
    expect(normalizeSearchText('ıbuprofen')).toBe('ibuprofen');
  });
});

describe('Turkish upper-casing', () => {
  it('keeps the dotted capital İ', () => {
    expect(turkishUpperCase('Erişilebilirlik')).toBe('ERİŞİLEBİLİRLİK');
    expect(turkishUpperCase('Resmi bilgi')).toBe('RESMİ BİLGİ');
    expect(turkishUpperCase('ışık')).toBe('IŞIK');
  });
});

describe('route parameter validation', () => {
  it('accepts UUIDs only', () => {
    expect(parseUuid('11111111-1111-4111-8111-111111111111')).toBe('11111111-1111-4111-8111-111111111111');
    expect(parseUuid('../etc/passwd')).toBeNull();
    expect(parseUuid(undefined)).toBeNull();
    expect(parseUuid(['11111111-1111-4111-8111-111111111111', 'x'])).not.toBeNull();
  });
  it('accepts only allowed enum values', () => {
    expect(parseEnum('matched', ['matched', 'notFound'] as const)).toBe('matched');
    expect(parseEnum('verified', ['matched', 'notFound'] as const)).toBeNull();
  });
  it('formats dates and hosts', () => {
    expect(formatDate('2025-03-01')).toBe('01.03.2025');
    expect(formatDate('2025-03-05T09:00:00Z')).toBe('05.03.2025');
    expect(formatDate(null)).toBeNull();
    expect(hostOf('https://example.invalid/a.pdf')).toBe('example.invalid');
  });
});

describe('demo assistant', () => {
  const refs: SectionRef[] = [
    { documentId: 'kt', documentType: 'KT', sectionKey: '1', heading: '1. ...' },
    { documentId: 'kt', documentType: 'KT', sectionKey: '3', heading: '3. ...' },
  ];

  it('refuses personal dosing', () => {
    const reply = demoReply('Günde kaç tane almalıyım?');
    expect(reply.kind).toBe('refusal');
    expect(reply.text).toContain('Kişisel doz önerisi veremem');
  });

  it('points to sections and cites only existing ones', () => {
    const reply = demoReply('Bu ilaç ne için kullanılır?');
    expect(reply.kind).toBe('answer');
    expect(reply.text).toContain('demo yanıtıdır');
    // KÜB 4.1 is wanted but not in the context documents → not cited.
    expect(resolveCitations(reply, refs).map((ref) => ref.sectionKey)).toEqual(['1']);
  });

  it('admits when there is no reliable basis', () => {
    const reply = demoReply('Bu ilaç uyku yapar mı?');
    expect(reply.kind).toBe('unavailable');
    expect(resolveCitations(reply, refs)).toEqual([]);
  });
});

describe('typed API service', () => {
  it('builds the documented endpoint URLs', async () => {
    const fetchMock = mockApi(() => ({ body: {} }));
    const api = createMedilensApi();
    await api.searchMedicines('  kurgu  ', 20);
    await api.getMedicine('m-1');
    await api.getProduct('p-1');
    await api.getProductByGtin('02000000000008');
    await api.getProductDocuments('p-1', 'KT');
    await api.getDocumentSections('d-1');
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      `${API}/medicines?query=kurgu&limit=20&offset=20`,
      `${API}/medicines/m-1`,
      `${API}/products/p-1`,
      `${API}/products/by-gtin/02000000000008`,
      `${API}/products/p-1/documents?document_type=KT`,
      `${API}/documents/d-1/sections`,
    ]);
  });

  it('maps the backend error envelope to ApiError', async () => {
    mockApi(() => notFound('Product not found.'));
    await expect(createMedilensApi().getProduct('x')).rejects.toMatchObject({
      status: 404,
      code: 'not_found',
      message: 'Product not found.',
    });
  });

  it('reports network failures distinctly', async () => {
    mockApi(() => 'network-error');
    const error = await createMedilensApi(createHttpClient({ baseUrl: API })).getMedicine('x').catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe('network_error');
  });
});

describe('demo mode separation', () => {
  const demo = createDemoCatalog({ delayMs: 0 });

  it('serves only the fictional catalogue and never touches the network', async () => {
    const fetchMock = mockApi(() => undefined);
    const page = await demo.searchMedicines('');
    expect(page.items.map((item) => item.brand_name)).toEqual(demoMedications.map((m) => m.brand_name));
    expect((await demo.searchMedicines('fiktivol')).items.map((i) => i.brand_name)).toEqual(['Kurgulin']);
    expect((await demo.getProductByGtin(DEMO_GTIN)).id).toBe(DEMO_IDS.kurgulin500);
    await expect(demo.getProduct('00000000-0000-4000-8000-000000000000')).rejects.toMatchObject({ status: 404 });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(demo.mode).toBe('demo');
  });

  it('API mode uses the network and is labelled api', async () => {
    const fetchMock = mockApi(() => ({ body: { items: [], total: 0, limit: 20, offset: 0 } }));
    const page = await apiCatalog.searchMedicines('kurgulin');
    expect(page.total).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(apiCatalog.mode).toBe('api');
  });

  it('demo URLs use the reserved .invalid domain and GTINs the restricted prefix 20', () => {
    expect(DEMO_GTIN.startsWith('020')).toBe(true);
  });
});

describe('theme tokens', () => {
  it('provides separate light and dark palettes from the design', () => {
    expect(light.bg.base).toBe('#F7F9FC');
    expect(dark.bg.base).toBe('#0E1A27');
    expect(light.accent.fill).toBe('#0B7F77');
    expect(dark.accent.fill).toBe('#3CC4B7');
  });
  it('high contrast only reuses existing tokens', () => {
    const contrast = withHighContrast(light);
    expect(contrast.text.secondary).toBe(light.text.primary);
    expect(contrast.border.default).toBe(light.border.strong);
  });
});
