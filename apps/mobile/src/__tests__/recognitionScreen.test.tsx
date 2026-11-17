/**
 * Photo recognition flow with mocked camera, image picker and native upload. These tests
 * prove app logic (capture, preview, upload, cancellation, result states, cleanup, demo/API
 * separation) — not real camera hardware, native uploads or OCR accuracy.
 */
import { act } from '@testing-library/react-native';
import * as ImagePicker from 'expo-image-picker';
import { fireEvent, screen, waitFor } from 'expo-router/testing-library';
import { Linking } from 'react-native';

import { recognizeImage } from '@/api/recognition';
import type { RecognitionCandidate, RecognitionResponse } from '@/api/types';

import { cameraMock } from './expoCameraMock';
import { fsMock } from './expoFileSystemMock';
import { API, PRODUCT_ID, apiProduct, mockApi, notFound, preloadAppRoutes, renderApp, seedSettings } from './helpers';

const WAIT = { timeout: 3000 };

// Route modules load during file evaluation, not inside the first test's timeout.
preloadAppRoutes();
const PHOTO = 'file:///cache/Camera/photo-1.jpg';
const OTHER_ID = '77777777-7777-4777-8777-777777777777';

function candidate(overrides: Partial<RecognitionCandidate> = {}): RecognitionCandidate {
  return {
    product_id: PRODUCT_ID,
    medication_id: '22222222-2222-4222-8222-222222222222',
    brand_name: 'Testilin',
    manufacturer: null,
    strength: '200 mg + 50 mg',
    pharmaceutical_form: 'tablet',
    package_description: '30 tablet',
    status: 'active',
    active_ingredients: ['Testazol', 'Örnekamin'],
    match_level: 'exact',
    evidence: {
      brand: true,
      strength: true,
      pharmaceutical_form: true,
      active_ingredients: [],
      all_active_ingredients: false,
      manufacturer: false,
    },
    ...overrides,
  };
}

function response(overrides: Partial<RecognitionResponse> = {}): RecognitionResponse {
  return {
    status: 'matched',
    reason: null,
    candidates: [candidate()],
    candidates_truncated: false,
    observed: { strengths: ['200 mg + 50 mg'] },
    ocr: {
      provider: 'tesseract',
      provider_version: '5.5.0',
      languages: 'tur+eng',
      status: 'text_found',
      skipped_reason: null,
      rotation_degrees: 0,
      duration_ms: 150,
      lines: [
        { text: 'TESTİLİN', bbox: null, words: [{ text: 'TESTİLİN', confidence: 91, bbox: null, used_as_evidence: true }] },
        { text: '200 mg + 50 mg tablet', bbox: null, words: [] },
      ],
    },
    image: { source_format: 'JPEG', original_width: 3024, original_height: 4032, width: 1800, height: 2400 },
    processing_ms: 300,
    disclaimer: 'Bu sonuç ambalaj metninin otomatik okunmasına ve katalog eşleştirmesine dayanır; tıbbi doğrulama değildir.',
    ...overrides,
  };
}

async function openScan(settings: Parameters<typeof seedSettings>[0] = {}) {
  await seedSettings(settings);
  await renderApp('/scan');
  await screen.findByText('İlacı Tara', {}, WAIT);
}

async function captureAndConfirm() {
  fsMock.existing.add(PHOTO);
  await screen.findByTestId('scan-camera', {}, WAIT);
  await fireEvent.press(screen.getByTestId('scan-shutter'));
  await screen.findByTestId('preview-image', {}, WAIT);
  await fireEvent.press(screen.getByTestId('preview-confirm'));
}

async function respond(status: number, body: unknown) {
  await waitFor(() => expect(fsMock.uploads.length).toBeGreaterThan(0), WAIT);
  await act(async () => fsMock.uploads[fsMock.uploads.length - 1].respond(status, body));
}

describe('capture, preview and upload (API mode)', () => {
  it('uploads the confirmed photo as raw JPEG, shows the match and requires confirmation', async () => {
    mockApi((path) => (path === `/products/${PRODUCT_ID}` ? { body: apiProduct } : path.startsWith('/products/') ? notFound() : undefined));
    await openScan();
    expect(screen.getByTestId('scan-mode').props.children).toBe('Fotoğraf okunur, saklanmaz');
    await captureAndConfirm();
    expect(cameraMock.pictureOptions[0]).toMatchObject({ quality: 0.8, exif: false });

    expect(await screen.findByTestId('recognition-running', {}, WAIT)).toBeTruthy();
    const upload = fsMock.uploads[0];
    expect(upload.uri).toBe(PHOTO);
    expect(upload.url).toBe(`${API}/recognition/image`);
    expect(upload.options).toMatchObject({ httpMethod: 'POST', uploadType: 0, headers: { 'Content-Type': 'image/jpeg' } });

    await respond(200, response());
    expect(await screen.findByText('Olası eşleşme bulundu', {}, WAIT)).toBeTruthy();
    expect(screen.getByTestId('matched-name').props.children).toBe('Testilin 200 mg + 50 mg tablet');
    expect(screen.getByText('Ad, güç ve form okundu')).toBeTruthy();
    expect(screen.getByText('Marka: okundu')).toBeTruthy();
    expect(screen.getByTestId('recognition-disclaimer').props.children).toContain('tıbbi doğrulama değildir');
    expect(screen.queryByText(/%/)).toBeNull(); // no percentages / certainty scores
    // The temporary photo was deleted once the result arrived.
    expect(fsMock.deleted).toContain(PHOTO);
    expect(upload.released).toBe(true);

    await fireEvent.press(screen.getByTestId('confirm-match'));
    expect(await screen.findByText('Bu ilacı onaylıyor musunuz?', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Onayla'));
    await waitFor(() => expect(screen).toHavePathname(`/product/${PRODUCT_ID}`), WAIT);
    expect(screen).toHaveSearchParams({ id: PRODUCT_ID, source: 'api' });
  });

  it('accepts JPEG/PNG from the gallery and rejects other formats', async () => {
    jest.mocked(ImagePicker.launchImageLibraryAsync).mockResolvedValueOnce({
      canceled: false,
      assets: [{ uri: 'file:///cache/ImagePicker/a.heic', mimeType: 'image/heic', width: 10, height: 10 }],
    } as never);
    await openScan();
    await fireEvent.press(screen.getByTestId('scan-gallery'));
    expect((await screen.findByTestId('scan-message', {}, WAIT)).props.children).toContain('JPEG veya PNG');

    jest.mocked(ImagePicker.launchImageLibraryAsync).mockResolvedValueOnce({
      canceled: false,
      assets: [{ uri: 'file:///cache/ImagePicker/b.png', mimeType: 'image/png', width: 800, height: 600 }],
    } as never);
    await fireEvent.press(screen.getByTestId('scan-gallery'));
    expect(await screen.findByTestId('preview-image', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('preview-confirm'));
    await waitFor(() => expect(fsMock.uploads[0]?.options.headers?.['Content-Type']).toBe('image/png'), WAIT);
  });

  it('retake discards the temporary photo', async () => {
    await openScan();
    fsMock.existing.add(PHOTO);
    await screen.findByTestId('scan-camera', {}, WAIT);
    await fireEvent.press(screen.getByTestId('scan-shutter'));
    await fireEvent.press(await screen.findByTestId('preview-retake', {}, WAIT));
    await waitFor(() => expect(screen).toHavePathname('/scan'), WAIT);
    expect(fsMock.deleted).toEqual([PHOTO]);
    expect(fsMock.uploads).toHaveLength(0);
  });

  it('releases the camera while another screen is shown', async () => {
    await openScan();
    await screen.findByTestId('scan-camera', {}, WAIT);
    expect(cameraMock.mounted).toBe(1);
    await fireEvent.press(screen.getByTestId('scan-shutter'));
    await screen.findByTestId('preview-image', {}, WAIT);
    await waitFor(() => expect(cameraMock.mounted).toBe(0), WAIT);
  });

  it('reports a failed capture without leaving the screen', async () => {
    cameraMock.pictureError = new Error('capture failed');
    await openScan();
    await screen.findByTestId('scan-camera', {}, WAIT);
    await fireEvent.press(screen.getByTestId('scan-shutter'));
    expect((await screen.findByTestId('scan-message', {}, WAIT)).props.children).toContain('Fotoğraf çekilemedi');
  });
});

describe('camera permissions', () => {
  it('handles denial and keeps the gallery available', async () => {
    cameraMock.setPermission('undetermined');
    cameraMock.nextRequestAnswer = 'denied';
    await openScan();
    expect(await screen.findByTestId('scan-permission-title', {}, WAIT)).toBeTruthy();
    expect(screen.queryByTestId('scan-camera')).toBeNull();
    expect(screen.getByTestId('scan-shutter').props.accessibilityState).toMatchObject({ disabled: true });
    expect(screen.getByTestId('scan-gallery')).toBeTruthy();
    cameraMock.nextRequestAnswer = 'granted';
    await fireEvent.press(screen.getByTestId('scan-permission'));
    expect(await screen.findByTestId('scan-camera', {}, WAIT)).toBeTruthy();
  });

  it('sends permanently denied users to the settings', async () => {
    cameraMock.setPermission('denied', false);
    const openSettings = jest.spyOn(Linking, 'openSettings').mockResolvedValue(undefined);
    await openScan();
    await fireEvent.press(await screen.findByText('Ayarları aç', {}, WAIT));
    expect(openSettings).toHaveBeenCalledTimes(1);
    openSettings.mockRestore();
  });
});

describe('recognition progress and results', () => {
  it('cancels a running recognition and deletes the photo', async () => {
    await openScan();
    await captureAndConfirm();
    await screen.findByTestId('recognition-running', {}, WAIT);
    await fireEvent.press(screen.getByTestId('recognition-cancel'));
    await waitFor(() => expect(screen).toHavePathname('/scan'), WAIT);
    expect(fsMock.uploads[0].cancelled).toBe(true);
    expect(fsMock.deleted).toContain(PHOTO);
    expect(screen.queryByText('Olası eşleşme bulundu')).toBeNull();
  });

  it('lets the user choose among several candidates without auto-selection', async () => {
    mockApi(() => undefined);
    await openScan();
    await captureAndConfirm();
    await respond(
      200,
      response({
        status: 'needs_confirmation',
        candidates: [
          candidate({ match_level: 'partial', strength: '250 mg', pharmaceutical_form: 'film kaplı tablet' }),
          candidate({ product_id: OTHER_ID, match_level: 'partial', strength: '500 mg', pharmaceutical_form: 'film kaplı tablet' }),
        ],
      }),
    );
    expect(await screen.findByText('Onayınız gerekiyor', {}, WAIT)).toBeTruthy();
    expect(screen.getAllByText('Kısmi eşleşme')).toHaveLength(2);
    expect(screen.getByTestId('confirm-candidate').props.accessibilityState).toMatchObject({ disabled: true });
    await fireEvent.press(screen.getByTestId('candidate-1'));
    await waitFor(() => expect(screen.getByTestId('confirm-candidate').props.accessibilityState).toMatchObject({ disabled: false }));
    await fireEvent.press(screen.getByTestId('confirm-candidate'));
    await fireEvent.press(await screen.findByText('Onayla', {}, WAIT));
    await waitFor(() => expect(screen).toHaveSearchParams({ id: OTHER_ID, source: 'api' }), WAIT);
  });

  it('shows the safe not-recognised state with recovery actions', async () => {
    await openScan();
    await captureAndConfirm();
    await respond(200, response({ status: 'not_recognized', reason: 'no_text', candidates: [] }));
    expect(await screen.findByText('İlaç güvenilir şekilde tanınamadı.', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Fotoğrafta okunabilir metin bulunamadı')).toBeTruthy();
    expect(screen.getByTestId('rescan')).toBeTruthy();
    expect(screen.getByTestId('scan-barcode-instead')).toBeTruthy();
    expect(screen.getByTestId('search-instead')).toBeTruthy();
  });

  it('an empty catalogue simply yields no match (no fictional fallback)', async () => {
    await openScan();
    await captureAndConfirm();
    await respond(200, response({ status: 'not_recognized', reason: 'no_catalog_match', candidates: [] }));
    expect(await screen.findByText('Okunan metin veri tabanımızdaki bir ürünle güvenle eşleşmedi', {}, WAIT)).toBeTruthy();
    expect(screen.queryByText(/Kurgulin/)).toBeNull();
    expect(screen.queryByTestId('demo-badge')).toBeNull();
  });

  it('shows a recoverable error and retries', async () => {
    await openScan();
    await captureAndConfirm();
    await respond(503, { error: { code: 'ocr_unavailable', message: 'missing', request_id: 't' } });
    expect(await screen.findByText('Metin okuma şu anda kullanılamıyor', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByText('Tekrar dene'));
    await waitFor(() => expect(fsMock.uploads).toHaveLength(2), WAIT);
    await act(async () => fsMock.uploads[1].fail());
    expect(await screen.findByText('Sunucuya ulaşılamadı', {}, WAIT)).toBeTruthy();
  });

  it('rejects invalid uploads without retry', async () => {
    await openScan();
    await captureAndConfirm();
    await respond(422, { error: { code: 'invalid_image', message: 'corrupt', request_id: 't' } });
    expect(await screen.findByText('Fotoğraf okunamadı', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Yeni fotoğraf çek')).toBeTruthy();
  });

  it.each([
    [500, 'internal_error'],
    [503, 'database_unavailable'],
  ])('shows a retryable error for HTTP %i (%s) without any candidate or demo result', async (status, code) => {
    await openScan();
    await captureAndConfirm();
    await respond(status, { error: { code, message: 'server', request_id: 't' } });
    expect(await screen.findByText('Tanıma tamamlanamadı', {}, WAIT)).toBeTruthy();
    expect(screen.getByText('Tekrar dene')).toBeTruthy();
    expect(screen.queryByText('Testilin')).toBeNull();
    expect(screen.queryByText(/demo/i)).toBeNull();
  });

  it('shows the OCR text that was read', async () => {
    await openScan();
    await captureAndConfirm();
    await respond(200, response());
    await fireEvent.press(await screen.findByText('Okunan metin', {}, WAIT));
    expect(await screen.findByText('200 mg + 50 mg tablet', {}, WAIT)).toBeTruthy();
  });

  it('unknown session links are rejected', async () => {
    await seedSettings();
    await renderApp('/scan/result?session=nope');
    expect(await screen.findByText('Geçersiz bağlantı', {}, WAIT)).toBeTruthy();
  });
});

describe('demo mode isolation', () => {
  it('never uploads in demo mode and labels the scenario screen', async () => {
    await openScan({ dataMode: 'demo' });
    expect(screen.getByTestId('scan-mode').props.children).toBe('Demo modu · sonuç kurgusal');
    await captureAndConfirm();
    expect(await screen.findByText('Demo · gerçek görüntü analizi yapılmıyor.', {}, WAIT)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('scenario-matched'));
    expect(await screen.findByText('Eşleşme bulundu (demo)', {}, WAIT)).toBeTruthy();
    expect(fsMock.uploads).toHaveLength(0);
    expect(fsMock.deleted).toContain(PHOTO);
  });
});

describe('torch', () => {
  it('toggles only while the camera is live', async () => {
    await openScan();
    await screen.findByTestId('scan-camera', {}, WAIT);
    await fireEvent.press(screen.getByLabelText('Flaşı aç'));
    await waitFor(() => expect(cameraMock.props?.enableTorch).toBe(true), WAIT);
  });
});

describe('upload client', () => {
  const image = { uri: PHOTO, mimeType: 'image/jpeg' as const, source: 'camera' as const };
  // renderRouter() in earlier tests leaves fake timers enabled; the timeout needs real ones.
  beforeEach(() => jest.useRealTimers());

  it('reports timeouts and cancellations distinctly', async () => {
    await expect(recognizeImage(image, { timeoutMs: 10 })).rejects.toMatchObject({ code: 'timeout', status: 0 });
    expect(fsMock.uploads[0].cancelled).toBe(true);

    const controller = new AbortController();
    const pending = recognizeImage(image, { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ code: 'aborted' });
  });

  it('rejects malformed success responses', async () => {
    fsMock.autoRespond = { status: 200, body: { unexpected: true } };
    await expect(recognizeImage(image)).rejects.toMatchObject({ code: 'invalid_response' });
  });
});
