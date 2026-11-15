/**
 * Reusable HTTP client foundation built on `fetch`.
 *
 * - JSON request/response handling
 * - Per-request timeout (AbortController) and caller cancellation
 * - Typed `ApiError` that understands the backend error envelope:
 *   { "error": { "code", "message", "request_id", "details" } }
 */

import { apiConfig } from '@/config/api';

export type HttpMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

export type QueryParams = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions {
  method?: HttpMethod;
  query?: QueryParams;
  /** Serialized as JSON when provided. */
  body?: unknown;
  headers?: Record<string, string>;
  timeoutMs?: number;
  signal?: AbortSignal;
}

interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
    details?: unknown;
  };
}

export class ApiError extends Error {
  /** HTTP status code, or 0 when no response was received (network error / timeout). */
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    requestId?: string;
    details?: unknown;
  }) {
    super(params.message);
    this.name = 'ApiError';
    this.status = params.status;
    this.code = params.code;
    this.requestId = params.requestId;
    this.details = params.details;
  }
}

export interface HttpClientConfig {
  baseUrl: string;
  timeoutMs?: number;
  defaultHeaders?: Record<string, string>;
}

export interface HttpClient {
  request<T>(path: string, options?: RequestOptions): Promise<T>;
  get<T>(path: string, options?: Omit<RequestOptions, 'method' | 'body'>): Promise<T>;
  post<T>(path: string, body?: unknown, options?: Omit<RequestOptions, 'method' | 'body'>): Promise<T>;
}

function buildUrl(baseUrl: string, path: string, query?: QueryParams): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const params = Object.entries(query ?? {})
    .filter(([, value]) => value !== undefined && value !== null)
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return `${baseUrl}${normalizedPath}${params ? `?${params}` : ''}`;
}

async function parseBody(response: Response): Promise<unknown> {
  if (response.status === 204) return undefined;
  const text = await response.text();
  if (!text) return undefined;
  const contentType = response.headers.get('content-type') ?? '';
  if (contentType.includes('application/json')) {
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  }
  return text;
}

function toApiError(response: Response, body: unknown): ApiError {
  const envelope = (typeof body === 'object' && body !== null ? body : {}) as ApiErrorEnvelope;
  return new ApiError({
    status: response.status,
    code: envelope.error?.code ?? 'http_error',
    message: envelope.error?.message ?? `Request failed with status ${response.status}`,
    requestId: envelope.error?.request_id ?? response.headers.get('x-request-id') ?? undefined,
    details: envelope.error?.details,
  });
}

export function createHttpClient(config: HttpClientConfig): HttpClient {
  const defaultTimeout = config.timeoutMs ?? 15_000;

  async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const { method = 'GET', query, body, headers, timeoutMs = defaultTimeout, signal } = options;

    const controller = new AbortController();
    let timedOut = false;
    const timeoutId = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    const onCallerAbort = () => controller.abort();
    if (signal) {
      if (signal.aborted) controller.abort();
      else signal.addEventListener('abort', onCallerAbort);
    }

    const requestHeaders: Record<string, string> = {
      Accept: 'application/json',
      ...config.defaultHeaders,
      ...headers,
    };
    if (body !== undefined) requestHeaders['Content-Type'] = 'application/json';

    try {
      let response: Response;
      try {
        response = await fetch(buildUrl(config.baseUrl, path, query), {
          method,
          headers: requestHeaders,
          body: body !== undefined ? JSON.stringify(body) : undefined,
          signal: controller.signal,
        });
      } catch (cause) {
        if (timedOut) {
          throw new ApiError({ status: 0, code: 'timeout', message: 'The request timed out.' });
        }
        if (signal?.aborted) {
          throw new ApiError({ status: 0, code: 'aborted', message: 'The request was cancelled.' });
        }
        throw new ApiError({
          status: 0,
          code: 'network_error',
          message: 'Could not reach the server.',
          details: cause instanceof Error ? cause.message : undefined,
        });
      }

      const responseBody = await parseBody(response);
      if (!response.ok) throw toApiError(response, responseBody);
      return responseBody as T;
    } finally {
      clearTimeout(timeoutId);
      signal?.removeEventListener('abort', onCallerAbort);
    }
  }

  return {
    request,
    get: (path, options) => request(path, { ...options, method: 'GET' }),
    post: (path, body, options) => request(path, { ...options, method: 'POST', body }),
  };
}

/** Shared client for the MediLens API v1. */
export const apiClient = createHttpClient({
  baseUrl: apiConfig.v1BaseUrl,
  timeoutMs: apiConfig.timeoutMs,
});
