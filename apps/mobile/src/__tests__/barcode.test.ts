/**
 * Unit tests for Milestone 5 logic: GS1 parsing, GTIN extraction, the scanner state machine and
 * the shared lookup service. All payloads are synthetic (GS1 prefix 20 = restricted
 * circulation, never assigned to real products); serial numbers are invented.
 */
import { createMedilensApi } from '@/api/medilensApi';
import { apiCatalog } from '@/data/catalog';
import { createDemoCatalog } from '@/data/demo/demoCatalog';
import { DEMO_GTIN } from '@/data/demo/demoData';
import { GS, describeScanError, extractGtin, parseEan13, parseGs1ElementString } from '@/features/barcode/gs1';
import { lookupProductByGtin } from '@/features/barcode/lookup';
import { createHttpClient } from '@/lib/http';
import { deriveScannerStatus, initialScannerState, scannerReducer } from '@/features/barcode/scannerMachine';
import type { ScannerEvent, ScannerState } from '@/features/barcode/scannerMachine';

import { API, apiProduct, mockApi, notFound } from './helpers';

const GTIN = '02000000000015'; // = apiProduct identifier
const EAN = '2000000000015';
const DM = `${GS}01${GTIN}17271231${'10'}LOT-A1${GS}21SYNTH0001`;

describe('EAN-13', () => {
  it('normalizes a valid EAN-13 to GTIN-14', () => {
    expect(parseEan13(EAN)).toEqual({ ok: true, gtin: GTIN, format: 'ean13' });
    expect(extractGtin({ type: 'ean13', data: EAN })).toEqual({ ok: true, gtin: GTIN, format: 'ean13' });
  });

  it('rejects a wrong check digit, short and non-numeric values', () => {
    expect(parseEan13('2000000000016')).toEqual({ ok: false, reason: 'check_digit' });
    expect(parseEan13('200000000001')).toEqual({ ok: false, reason: 'truncated' });
    expect(parseEan13('20000000A0015')).toEqual({ ok: false, reason: 'malformed' });
  });
});

describe('GS1 DataMatrix element strings', () => {
  it('parses GTIN, expiry, batch and serial with group separators', () => {
    expect(parseGs1ElementString(DM)).toEqual({
      ok: true,
      elements: { gtin: GTIN, expiry: '271231', batch: 'LOT-A1', serial: 'SYNTH0001', otherAis: [] },
    });
  });

  it('accepts a bare GTIN-14 element string (AI 01 only)', () => {
    expect(parseGs1ElementString(`01${GTIN}`)).toMatchObject({ ok: true, elements: { gtin: GTIN } });
  });

  it('does not depend on AI order', () => {
    const reordered = `${GS}21SYNTH0001${GS}10LOT-A1${GS}17271231${'01'}${GTIN}`;
    expect(parseGs1ElementString(reordered)).toMatchObject({
      ok: true,
      elements: { gtin: GTIN, serial: 'SYNTH0001', batch: 'LOT-A1', expiry: '271231' },
    });
  });

  it('handles variable-length batch and serial values of different lengths', () => {
    for (const batch of ['1', 'AB12', 'B'.repeat(20)]) {
      const parsed = parseGs1ElementString(`01${GTIN}10${batch}${GS}21X`);
      expect(parsed).toMatchObject({ ok: true, elements: { batch, serial: 'X' } });
    }
  });

  it('strips AIM symbology identifiers and tolerates separators after fixed fields / at the end', () => {
    expect(parseGs1ElementString(`]d201${GTIN}21S1`)).toMatchObject({ ok: true, elements: { serial: 'S1' } });
    expect(parseGs1ElementString(`01${GTIN}${GS}17271231${GS}10L1${GS}`)).toMatchObject({ ok: true });
    expect(parseGs1ElementString(`]d101${GTIN}`)).toEqual({ ok: false, reason: 'unsupported' });
  });

  it('skips other AIs using GS1 predefined lengths without keeping their values', () => {
    const parsed = parseGs1ElementString(`01${GTIN}11250101${'714'}ABC123${GS}21S1`);
    expect(parsed).toEqual({
      ok: true,
      elements: { gtin: GTIN, expiry: undefined, batch: undefined, serial: 'S1', otherAis: ['11', '71'] },
    });
  });

  it('reports an invalid GTIN check digit', () => {
    expect(parseGs1ElementString(`01020000000000161${'0'}L1`)).toEqual({ ok: false, reason: 'check_digit' });
  });

  it('reports truncated codes', () => {
    expect(parseGs1ElementString(`01${GTIN.slice(0, 10)}`)).toEqual({ ok: false, reason: 'truncated' });
    expect(parseGs1ElementString(`01${GTIN}1727`)).toEqual({ ok: false, reason: 'truncated' });
    expect(parseGs1ElementString(`01${GTIN}1`)).toEqual({ ok: false, reason: 'truncated' });
  });

  it('reports malformed structures', () => {
    expect(parseGs1ElementString(`01${GTIN}17271331`)).toEqual({ ok: false, reason: 'malformed' }); // month 13
    expect(parseGs1ElementString(`01${GTIN}10${GS}21S1`)).toEqual({ ok: false, reason: 'malformed' }); // empty batch
    expect(parseGs1ElementString(`01${GTIN}10LÖT`)).toEqual({ ok: false, reason: 'malformed' }); // not CSET 82
    expect(parseGs1ElementString(`01${GTIN}${GS}${GS}21S1`)).toEqual({ ok: false, reason: 'malformed' });
    expect(parseGs1ElementString(`01${GTIN}01${GTIN}`)).toEqual({ ok: false, reason: 'malformed' }); // duplicate
    expect(parseGs1ElementString(`0102000000000A15`)).toEqual({ ok: false, reason: 'malformed' });
  });

  it('refuses to guess ambiguous boundaries (missing separators)', () => {
    // Serial is followed by the GTIN without a separator: the GTIN is hidden inside AI 21.
    expect(parseGs1ElementString(`21SN1${'01'}${GTIN}`)).toEqual({ ok: false, reason: 'ambiguous' });
    // Batch followed by serial without GS: the value exceeds the 20-character maximum.
    expect(parseGs1ElementString(`01${GTIN}10LOT12345678${'21'}SERIAL12345678`)).toEqual({
      ok: false,
      reason: 'ambiguous',
    });
  });

  it('reports GS1 data without a GTIN', () => {
    expect(parseGs1ElementString(`17271231${'10'}L1`)).toEqual({ ok: false, reason: 'no_gtin' });
  });

  it('distinguishes non-GS1 content (unsupported) from malformed GS1', () => {
    expect(parseGs1ElementString('https://example.invalid/x')).toEqual({ ok: false, reason: 'unsupported' });
    expect(parseGs1ElementString('')).toEqual({ ok: false, reason: 'empty' });
    // An arbitrary 13-digit string inside a DataMatrix is not treated as a GTIN.
    expect(parseGs1ElementString(EAN).ok).toBe(false);
  });
});

describe('extractGtin (scanner callback → GTIN only)', () => {
  it('returns only the GTIN for DataMatrix and prefers the Android raw value', () => {
    const result = extractGtin({ type: 'datamatrix', data: 'display-value-without-gs', raw: DM });
    expect(result).toEqual({ ok: true, gtin: GTIN, format: 'datamatrix' });
    expect(JSON.stringify(result)).not.toContain('SYNTH0001');
    expect(JSON.stringify(result)).not.toContain('LOT-A1');
  });

  it('falls back to data when raw is missing or "null"', () => {
    expect(extractGtin({ type: 'datamatrix', data: DM, raw: 'null' })).toMatchObject({ ok: true, gtin: GTIN });
    expect(extractGtin({ type: 'org.iso.DataMatrix', data: DM })).toMatchObject({ ok: true, gtin: GTIN });
  });

  it('rejects unsupported symbologies', () => {
    expect(extractGtin({ type: 'qr', data: `01${GTIN}` })).toEqual({ ok: false, reason: 'unsupported' });
  });

  it('error messages never echo the payload', () => {
    const reasons = ['empty', 'malformed', 'truncated', 'ambiguous', 'check_digit', 'no_gtin', 'unsupported'] as const;
    for (const reason of reasons) expect(describeScanError(reason)).not.toMatch(/SYNTH|LOT|[0-9]{8}/);
  });
});

describe('scanner state machine', () => {
  const run = (events: ScannerEvent[], start: ScannerState = initialScannerState) => events.reduce(scannerReducer, start);
  const accept = (requestId: number, origin: 'camera' | 'manual' | 'demo' = 'camera'): ScannerEvent => ({
    type: 'ACCEPT',
    origin,
    gtin: GTIN,
    mode: 'api',
    requestId,
  });

  it('goes scanning → processing → product_found and back on rescan', () => {
    const found = run([accept(1), { type: 'RESULT', requestId: 1, outcome: { kind: 'found', mode: 'api', product: apiProduct as never } }]);
    expect(found.flow.status).toBe('product_found');
    expect(run([{ type: 'RESCAN' }], found).flow.status).toBe('ready');
  });

  it('ignores further camera scans while processing or showing a result', () => {
    const processing = run([accept(1)]);
    expect(run([accept(2)], processing)).toBe(processing);
    const invalid = run([{ type: 'INVALID', origin: 'camera', message: 'x' }]);
    expect(run([accept(3)], invalid)).toBe(invalid);
  });

  it('drops stale responses', () => {
    const state = run([accept(1), { type: 'RESCAN' }, accept(2)]);
    expect(run([{ type: 'RESULT', requestId: 1, outcome: { kind: 'not_found' } }], state)).toBe(state);
    expect(run([{ type: 'RESULT', requestId: 2, outcome: { kind: 'not_found' } }], state).flow.status).toBe('product_not_found');
  });

  it('maps outcomes, including cancellation back to scanning', () => {
    const outcome = (o: Parameters<typeof scannerReducer>[1]) => run([accept(1), o]).flow.status;
    expect(outcome({ type: 'RESULT', requestId: 1, outcome: { kind: 'network_error', message: 'm' } })).toBe('network_error');
    expect(outcome({ type: 'RESULT', requestId: 1, outcome: { kind: 'invalid', message: 'm' } })).toBe('invalid_code');
    expect(outcome({ type: 'RESULT', requestId: 1, outcome: { kind: 'cancelled' } })).toBe('ready');
  });

  it('allows an explicit retry after a network error, but not a new camera scan', () => {
    const failed = run([accept(1), { type: 'RESULT', requestId: 1, outcome: { kind: 'network_error', message: 'm' } }]);
    expect(run([accept(2)], failed)).toBe(failed);
    expect(run([{ ...accept(2), retry: true } as ScannerEvent], failed).flow.status).toBe('processing');
  });

  it('derives permission and camera states', () => {
    const s = initialScannerState;
    expect(deriveScannerStatus(null, false, s)).toBe('idle');
    expect(deriveScannerStatus({ granted: false, canAskAgain: true, status: 'undetermined' }, false, s)).toBe('requesting_permission');
    expect(deriveScannerStatus({ granted: false, canAskAgain: false, status: 'denied' }, false, s)).toBe('permission_denied');
    expect(deriveScannerStatus({ granted: true, canAskAgain: true, status: 'granted' }, false, s)).toBe('scanning');
    const broken = run([{ type: 'CAMERA_ERROR' }]);
    expect(deriveScannerStatus({ granted: true, canAskAgain: true, status: 'granted' }, false, broken)).toBe('camera_unavailable');
    // A result (e.g. from manual entry) is shown even without camera permission.
    const manual = run([accept(1, 'manual')]);
    expect(deriveScannerStatus({ granted: false, canAskAgain: false, status: 'denied' }, false, manual)).toBe('processing');
  });
});

describe('GTIN lookup service', () => {
  it('sends only the canonical GTIN to the documented endpoint', async () => {
    const fetchMock = mockApi((path) => (path === `/products/by-gtin/${GTIN}` ? { body: apiProduct } : undefined));
    const outcome = await lookupProductByGtin(apiCatalog, GTIN);
    expect(outcome).toMatchObject({ kind: 'found', mode: 'api', product: { id: apiProduct.id } });
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([`${API}/products/by-gtin/${GTIN}`]);
  });

  it('maps 404, 422, 5xx, network errors and timeouts', async () => {
    mockApi(() => notFound('Product not found.'));
    expect(await lookupProductByGtin(apiCatalog, GTIN)).toEqual({ kind: 'not_found' });
    mockApi(() => ({ status: 422, body: { error: { code: 'validation_error', message: 'bad' } } }));
    expect((await lookupProductByGtin(apiCatalog, GTIN)).kind).toBe('invalid');
    mockApi(() => ({ status: 503, body: {} }));
    expect(await lookupProductByGtin(apiCatalog, GTIN)).toMatchObject({ kind: 'network_error', message: expect.stringContaining('geçici') });
    mockApi(() => 'network-error');
    expect(await lookupProductByGtin(apiCatalog, GTIN)).toMatchObject({ kind: 'network_error' });
  });

  it('reports a timeout distinctly', async () => {
    globalThis.fetch = jest.fn(
      (_url: string, init: { signal: AbortSignal }) =>
        new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(new Error('aborted')))),
    ) as unknown as typeof fetch;
    const slow = { ...createMedilensApi(createHttpClient({ baseUrl: API, timeoutMs: 10 })), mode: 'api' as const };
    expect(await lookupProductByGtin(slow, GTIN)).toMatchObject({
      kind: 'network_error',
      message: expect.stringContaining('zamanında'),
    });
  });

  it('cancels requests and discards late responses', async () => {
    let resolveFetch: (value: unknown) => void = () => undefined;
    globalThis.fetch = jest.fn(() => new Promise((resolve) => (resolveFetch = resolve))) as unknown as typeof fetch;
    const controller = new AbortController();
    const pending = lookupProductByGtin(apiCatalog, GTIN, controller.signal);
    controller.abort();
    resolveFetch({ status: 200, ok: true, headers: { get: () => 'application/json' }, text: async () => JSON.stringify(apiProduct) });
    expect(await pending).toEqual({ kind: 'cancelled' });
    expect(await lookupProductByGtin(apiCatalog, GTIN, controller.signal)).toEqual({ kind: 'cancelled' });
  });

  it('keeps demo and API catalogues isolated', async () => {
    const fetchMock = mockApi(() => undefined);
    const demo = createDemoCatalog({ delayMs: 0 });
    expect(await lookupProductByGtin(demo, DEMO_GTIN)).toMatchObject({ kind: 'found', mode: 'demo' });
    // A real-world GTIN is not mapped to a fictional product in demo mode.
    expect(await lookupProductByGtin(demo, GTIN)).toEqual({ kind: 'not_found' });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
