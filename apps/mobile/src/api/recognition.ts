/**
 * Photo upload for POST /api/v1/recognition/image.
 *
 * The image file is streamed natively as the raw request body (expo-file-system
 * `UploadType.BINARY_CONTENT`): it is never read into JavaScript memory, and nothing is
 * sent anywhere except the configured MediLens backend. Errors use the shared `ApiError`
 * (backend error envelope); cancellation and timeouts are reported distinctly.
 */
import { File, UploadType } from 'expo-file-system';

import type { RecognitionResponse } from '@/api/types';
import { apiConfig } from '@/config/api';
import type { CapturedImage } from '@/features/recognition/session';
import { ApiError } from '@/lib/http';

export const RECOGNITION_TIMEOUT_MS = 60_000;

type Envelope = { error?: { code?: string; message?: string; request_id?: string } };

function parseJson(text: string): unknown {
  try {
    return text ? JSON.parse(text) : undefined;
  } catch {
    return undefined;
  }
}

export async function recognizeImage(
  image: CapturedImage,
  { signal, timeoutMs = RECOGNITION_TIMEOUT_MS }: { signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<RecognitionResponse> {
  if (signal?.aborted) throw new ApiError({ status: 0, code: 'aborted', message: 'The request was cancelled.' });

  const task = new File(image.uri).createUploadTask(`${apiConfig.v1BaseUrl}/recognition/image`, {
    httpMethod: 'POST',
    uploadType: UploadType.BINARY_CONTENT,
    mimeType: image.mimeType,
    headers: { 'Content-Type': image.mimeType, Accept: 'application/json' },
  });

  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    task.cancel();
  }, timeoutMs);
  const onAbort = () => task.cancel();
  signal?.addEventListener('abort', onAbort);

  try {
    let result: Awaited<ReturnType<typeof task.uploadAsync>>;
    try {
      result = await task.uploadAsync();
    } catch (cause) {
      if (timedOut) throw new ApiError({ status: 0, code: 'timeout', message: 'The request timed out.' });
      if (signal?.aborted) throw new ApiError({ status: 0, code: 'aborted', message: 'The request was cancelled.' });
      throw new ApiError({
        status: 0,
        code: 'network_error',
        message: 'Could not reach the server.',
        details: cause instanceof Error ? cause.message : undefined,
      });
    }
    if (signal?.aborted) throw new ApiError({ status: 0, code: 'aborted', message: 'The request was cancelled.' });

    const body = parseJson(result.body);
    if (result.status < 200 || result.status >= 300) {
      const envelope = (typeof body === 'object' && body !== null ? body : {}) as Envelope;
      throw new ApiError({
        status: result.status,
        code: envelope.error?.code ?? 'http_error',
        message: envelope.error?.message ?? `Request failed with status ${result.status}`,
        requestId: envelope.error?.request_id,
      });
    }
    if (typeof body !== 'object' || body === null || !('status' in body)) {
      throw new ApiError({ status: result.status, code: 'invalid_response', message: 'Unexpected response.' });
    }
    return body as RecognitionResponse;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', onAbort);
    task.release();
  }
}
