/**
 * API configuration.
 *
 * The backend base URL comes from the EXPO_PUBLIC_API_BASE_URL environment variable
 * (see apps/mobile/.env.example). Expo inlines EXPO_PUBLIC_* variables at build time, so
 * never put secrets in them.
 *
 * Typical values:
 * - iOS simulator / web:      http://localhost:8000
 * - Android emulator:         http://10.0.2.2:8000
 * - Physical device (Expo Go): http://<your-computer-LAN-IP>:8000
 */

const DEFAULT_API_BASE_URL = 'http://localhost:8000';
const API_V1_PREFIX = '/api/v1';
const DEFAULT_TIMEOUT_MS = 15_000;

function normalizeBaseUrl(url: string): string {
  return url.trim().replace(/\/+$/, '');
}

// Must be referenced as `process.env.EXPO_PUBLIC_…` literally so Expo can inline it.
const baseUrl = normalizeBaseUrl(process.env.EXPO_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL);

export const apiConfig = {
  /** Backend origin, e.g. http://localhost:8000 */
  baseUrl,
  /** Versioned API root, e.g. http://localhost:8000/api/v1 */
  v1BaseUrl: `${baseUrl}${API_V1_PREFIX}`,
  /** Default request timeout in milliseconds. */
  timeoutMs: DEFAULT_TIMEOUT_MS,
} as const;
