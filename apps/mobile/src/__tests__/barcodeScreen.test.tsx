/**
 * Barcode screen workflow with a mocked camera (src/__tests__/expoCameraMock.tsx) and mocked
 * network. These tests prove the app logic (permissions, state transitions, duplicate
 * suppression, cancellation, navigation cleanup); they do NOT prove that a physical camera
 * decodes real packages.
 */
import { act } from '@testing-library/react-native';
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { Linking } from 'react-native';

import { DEMO_GTIN, DEMO_IDS } from '@/data/demo/demoData';
import { GS } from '@/features/barcode/gs1';

import { cameraMock } from './expoCameraMock';
import { PRODUCT_ID, apiProduct, mockApi, notFound, preloadAppRoutes, renderApp, seedSettings } from './helpers';

const WAIT = { timeout: 3000 };

// Route modules load during file evaluation, not inside the first test's timeout.
preloadAppRoutes();
const GTIN = '02000000000015';
const SERIAL = 'SYNTH0001';
const BATCH = 'LOT-A1';
const DATAMATRIX = `${GS}01${GTIN}17271231${'10'}${BATCH}${GS}21${SERIAL}`;

async function scan(result: { type: string; data: string; raw?: string }, times = 1) {
  await act(async () => {
    for (let i = 0; i < times; i += 1) cameraMock.scan(result);
  });
}

/** fetch that stays pending until the test resolves it. */
function pendingFetch() {
  const calls: { url: string; resolve: (body: unknown, status?: number) => void }[] = [];
  globalThis.fetch = jest.fn(
    (url: string) =>
      new Promise((resolve) => {
        calls.push({
          url,
          resolve: (body, status = 200) =>
            resolve({
              status,
              ok: status < 300,
              headers: { get: () => 'application/json' },
              text: async () => JSON.stringify(body),
            }),
        });
      }),
  ) as unknown as typeof fetch;
  return calls;
}

async function openScanner(settings: Parameters<typeof seedSettings>[0] = {}) {
  await seedSettings(settings);
  await renderApp('/barcode');
  await screen.findByText('Barkod Tara', {}, WAIT);
}

describe('camera permissions', () => {
  it('shows the live camera configured for DataMatrix and EAN-13 when permission is granted', async () => {
    mockApi(() => undefined);
    await openScanner();
    expect(await screen.findByTestId('barcode-camera', {}, WAIT)).toBeTruthy();
    expect(cameraMock.props?.barcodeScannerSettings).toEqual({ barcodeTypes: ['datamatrix', 'ean13'] });
    expect(cameraMock.props?.onBarcodeScanned).toBeDefined();
    expect(screen.getByText('Karekodu çerçevenin ortasına getirin.')).toBeTruthy();
    expect(cameraMock.requestCount).toBe(0);
  });

  it('asks once when undetermined and starts the camera after approval', async () => {
    cameraMock.setPermission('undetermined');
    await openScanner();
    expect(await screen.findByTestId('barcode-camera', {}, WAIT)).toBeTruthy();
    expect(cameraMock.requestCount).toBe(1);
  });

  it('handles denial with a retry and keeps manual entry available', async () => {
    cameraMock.setPermission('undetermined');
    cameraMock.nextRequestAnswer = 'denied';
    await openScanner();
    expect(await screen.findByText('Kamera izni verilmedi', {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('barcode-camera')).toBeNull();
    expect(screen.getByTestId('barcode-manual')).toBeTruthy();

    cameraMock.nextRequestAnswer = 'granted';
    await fireEvent.press(screen.getByText('Kamera izni ver'));
    expect(await screen.findByTestId('barcode-camera', {}, WAIT)).toBeTruthy();
  });

  it('sends permanently denied users to the system settings', async () => {
    cameraMock.setPermission('denied', false);
    const openSettings = jest.spyOn(Linking, 'openSettings').mockResolvedValue(undefined);
    await openScanner();
    expect(await screen.findByText(/Ayarlar’dan MediLens AI için kamerayı açabilir/, {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Ayarları aç'));
    expect(openSettings).toHaveBeenCalledTimes(1);
    expect(cameraMock.requestCount).toBe(0);
    openSettings.mockRestore();
  });

  it('reports an unavailable camera and can restart it', async () => {
    cameraMock.mountError = 'Camera not available';
    await openScanner();
    expect(await screen.findByText('Kamera başlatılamadı', {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('barcode-camera')).toBeNull();

    cameraMock.mountError = null;
    await fireEvent.press(screen.getByTestId('barcode-camera-restart'));
    expect(await screen.findByTestId('barcode-camera', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Karekodu çerçevenin ortasına getirin.')).toBeTruthy();
  });
});

describe('scanning workflow (API mode)', () => {
  it('looks up a GS1 DataMatrix once, sends only the GTIN and opens the product', async () => {
    const log = jest.spyOn(console, 'log').mockImplementation(() => undefined);
    const fetchMock = mockApi((path) => {
      if (path === `/products/by-gtin/${GTIN}`) return { body: apiProduct };
      if (path.startsWith('/products/') || path.startsWith('/medicines/') || path.startsWith('/documents/')) return notFound();
      return undefined;
    });
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);

    // The camera reports the same code repeatedly; only one request may be made.
    await scan({ type: 'datamatrix', data: DATAMATRIX, raw: DATAMATRIX }, 5);
    expect(await screen.findByText('Ürün bulundu', {}, WAIT)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain(`/products/by-gtin/${GTIN}`);
    expect(url).not.toContain(SERIAL);
    expect(url).not.toContain(BATCH);
    expect(url).not.toContain('271231');

    // Decoded · found · not verified are shown separately; payload details are never displayed.
    expect(screen.getByText('Kod çözüldü')).toBeTruthy();
    expect(screen.getByText('Ürün MediLens veri tabanında bulundu')).toBeTruthy();
    expect(screen.getByText('Orijinallik doğrulaması yapılmadı')).toBeTruthy();
    expect(screen.queryByText(new RegExp(SERIAL))).toBeNull();
    expect(screen.queryByText(new RegExp(BATCH))).toBeNull();
    expect(log).not.toHaveBeenCalled();

    await fireEvent.press(screen.getByText('Ürün bilgisini aç'));
    await waitFor(() => expect(screen).toHavePathname(`/product/${PRODUCT_ID}`), WAIT);
    expect(screen).toHaveSearchParams({ id: PRODUCT_ID, source: 'api' });
    // The scanner screen is no longer focused: the camera session is released.
    await waitFor(() => expect(cameraMock.mounted).toBe(0), WAIT);
    log.mockRestore();
  });

  it('accepts EAN-13 and shows the safe not-found state with all recovery actions', async () => {
    const fetchMock = mockApi((path) => (path.startsWith('/products/by-gtin/') ? notFound('Product not found.') : undefined));
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    await scan({ type: 'ean13', data: '2000000000015' });

    expect(await screen.findByText('Ürün veritabanımızda bulunamadı.', {}, WAIT)).toBeTruthy();
    expect(String(fetchMock.mock.calls[0][0])).toContain(`/products/by-gtin/${GTIN}`);
    expect(screen.getByText(/sahte, güvensiz veya geçersiz olduğu anlamına gelmez/)).toBeTruthy();
    expect(screen.getByText('Tekrar tara')).toBeTruthy();
    expect(screen.getAllByText('Barkodu elle gir').length).toBeGreaterThan(0);
    expect(screen.getByText('İlaç adıyla ara')).toBeTruthy();
    // No callback while the result is shown.
    expect(cameraMock.props?.onBarcodeScanned).toBeUndefined();

    await fireEvent.press(screen.getByText('Tekrar tara'));
    await waitFor(() => expect(cameraMock.props?.onBarcodeScanned).toBeDefined(), WAIT);
    await scan({ type: 'ean13', data: '2000000000015' });
    await screen.findByText('Ürün veritabanımızda bulunamadı.', {}, WAIT);
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await fireEvent.press(screen.getByText('İlaç adıyla ara'));
    await waitFor(() => expect(screen).toHavePathname('/search'), WAIT);
  });

  it('rejects uninterpretable codes without any network request', async () => {
    const fetchMock = mockApi(() => undefined);
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    await scan({ type: 'datamatrix', data: `01${GTIN.slice(0, 13)}6` }, 3); // wrong check digit
    expect(await screen.findByText('Kod yorumlanamadı', {}, WAIT)).toBeTruthy();
    expect(screen.getByText(/kontrol hanesi geçersiz/)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();

    await fireEvent.press(screen.getByText('Tekrar tara'));
    await waitFor(() => expect(cameraMock.props?.onBarcodeScanned).toBeDefined(), WAIT);
    await scan({ type: 'datamatrix', data: 'https://example.invalid/not-gs1' });
    expect(await screen.findByText(/kod türü desteklenmiyor/, {}, WAIT)).toBeTruthy();
  });

  it('offers retry after a network failure and never falls back to demo data', async () => {
    let online = false;
    const fetchMock = mockApi((path) => {
      if (!path.startsWith('/products/by-gtin/')) return undefined;
      return online ? { body: apiProduct } : 'network-error';
    });
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    await scan({ type: 'ean13', data: '2000000000015' });

    expect(await screen.findByText('Ürün sorgulanamadı', {}, WAIT)).toBeTruthy();
    expect(screen.getByText(/Sunucuya ulaşılamadı/)).toBeTruthy();
    expect(screen.queryByText(/Kurgulin/)).toBeNull();

    online = true;
    await fireEvent.press(screen.getByText('Tekrar dene'));
    expect(await screen.findByText('Ürün bulundu', {}, WAIT)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('cancels a running lookup and ignores its late response', async () => {
    const calls = pendingFetch();
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    await scan({ type: 'ean13', data: '2000000000015' });
    expect(await screen.findByTestId('barcode-processing', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Ürün aranıyor…')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('barcode-cancel'));
    await waitFor(() => expect(cameraMock.props?.onBarcodeScanned).toBeDefined(), WAIT);
    await act(async () => calls[0].resolve(apiProduct));
    expect(screen.queryByText('Ürün bulundu')).toBeNull();
    expect(screen.getByText('Karekodu çerçevenin ortasına getirin.')).toBeTruthy();
  });

  it('drops a pending lookup when the user leaves the screen', async () => {
    const calls = pendingFetch();
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    await scan({ type: 'ean13', data: '2000000000015' });
    await screen.findByTestId('barcode-processing', {}, WAIT);

    await fireEvent.press(screen.getByTestId('barcode-close'));
    await waitFor(() => expect(cameraMock.mounted).toBe(0), WAIT);
    await act(async () => calls[0].resolve(apiProduct));
    expect(screen.queryByText('Ürün bulundu')).toBeNull();
  });

  it('toggles the torch only while the camera is live', async () => {
    mockApi(() => undefined);
    await openScanner();
    await screen.findByTestId('barcode-camera', {}, WAIT);
    expect(cameraMock.props?.enableTorch).toBe(false);
    await fireEvent.press(screen.getByLabelText('Flaşı aç'));
    await waitFor(() => expect(cameraMock.props?.enableTorch).toBe(true), WAIT);
    await fireEvent.press(screen.getByLabelText('Flaşı kapat'));
    await waitFor(() => expect(cameraMock.props?.enableTorch).toBe(false), WAIT);
  });

  it('disables the torch without camera permission', async () => {
    cameraMock.setPermission('denied', false);
    await openScanner();
    await screen.findByText('Kamera izni verilmedi', {}, WAIT);
    expect(screen.getByTestId('barcode-torch').props.accessibilityState).toMatchObject({ disabled: true });
  });
});

describe('manual entry and demo mode', () => {
  it('uses the same lookup for manual entry and blocks double submission', async () => {
    const calls = pendingFetch();
    await openScanner();
    await fireEvent.press(await screen.findByTestId('barcode-manual', {}, WAIT));
    await fireEvent.changeText(screen.getByTestId('gtin-input'), '2000000000015');
    await fireEvent.press(screen.getByText('Ürünü bul'));
    expect(await screen.findByTestId('gtin-processing', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Ürünü bul'));
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toContain(`/products/by-gtin/${GTIN}`);
    // While the manual sheet is open the camera does not scan.
    expect(cameraMock.props?.onBarcodeScanned).toBeUndefined();

    await act(async () => calls[0].resolve(apiProduct));
    expect(await screen.findByText('Ürün bulundu', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('GTIN elle girildi')).toBeTruthy();
  });

  it('demo mode searches only the fictional catalogue and labels the demo action', async () => {
    const fetchMock = mockApi(() => undefined);
    await openScanner({ dataMode: 'demo' });
    expect(screen.getByTestId('barcode-mode').props.children.join('')).toContain('Demo kataloğunda aranır');
    await screen.findByTestId('barcode-camera', {}, WAIT);

    // A real-looking scanned code is not mapped to a fictional product.
    await scan({ type: 'ean13', data: '2000000000015' });
    expect(await screen.findByText('Ürün veritabanımızda bulunamadı.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Demo kataloğunda kayıt yok')).toBeTruthy();
    await fireEvent.press(screen.getByText('Tekrar tara'));

    // The demo GTIN in demo mode finds the fictional product.
    await waitFor(() => expect(cameraMock.props?.onBarcodeScanned).toBeDefined(), WAIT);
    await scan({ type: 'ean13', data: DEMO_GTIN.slice(1) });
    expect(await screen.findByText('Barkod okundu (demo)', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Ürün bilgisini aç'));
    await waitFor(() => expect(screen).toHaveSearchParams({ id: DEMO_IDS.kurgulin500, source: 'demo' }), WAIT);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('API-mode demo action uses the demo catalogue only and is labelled as demo', async () => {
    const fetchMock = mockApi(() => undefined);
    await openScanner();
    await fireEvent.press(await screen.findByTestId('barcode-demo-read', {}, WAIT));
    expect(await screen.findByText('Barkod okundu (demo)', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Demo kodu okundu (kurgusal)')).toBeTruthy();
    expect(screen.getByText('Ürün demo kataloğunda bulundu')).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
