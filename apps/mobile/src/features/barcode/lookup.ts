/**
 * The single GTIN → product lookup used by camera scans, manual entry and the demo action.
 * Only the canonical GTIN-14 is sent; batch, serial and expiry never leave the parser.
 */
import type { ProductDetailResponse } from '@/api/types';
import type { CatalogSource } from '@/data/catalog';
import { ApiError } from '@/lib/http';
import type { DataMode } from '@/settings/SettingsProvider';

export type LookupOutcome =
  | { kind: 'found'; product: ProductDetailResponse; mode: DataMode }
  | { kind: 'not_found' }
  | { kind: 'invalid'; message: string }
  | { kind: 'network_error'; message: string }
  | { kind: 'cancelled' };

export const NOT_FOUND_TITLE = 'Ürün veritabanımızda bulunamadı.';

function isAbort(error: unknown): boolean {
  return error instanceof ApiError && error.code === 'aborted';
}

export async function lookupProductByGtin(
  catalog: CatalogSource,
  gtin: string,
  signal?: AbortSignal,
): Promise<LookupOutcome> {
  if (signal?.aborted) return { kind: 'cancelled' };
  try {
    const product = await catalog.getProductByGtin(gtin, { signal });
    // A response that arrives after cancellation is stale and must not be shown.
    if (signal?.aborted) return { kind: 'cancelled' };
    return { kind: 'found', product, mode: catalog.mode };
  } catch (error) {
    if (signal?.aborted || isAbort(error)) return { kind: 'cancelled' };
    if (error instanceof ApiError) {
      if (error.status === 404) return { kind: 'not_found' };
      if (error.status === 422) return { kind: 'invalid', message: 'Sunucu bu GTIN değerini geçersiz buldu.' };
      if (error.code === 'timeout') {
        return { kind: 'network_error', message: 'Sunucu zamanında yanıt vermedi. Bağlantınızı kontrol edip tekrar deneyin.' };
      }
      if (error.status >= 500) {
        return { kind: 'network_error', message: 'Sunucuda geçici bir sorun oluştu. Biraz sonra tekrar deneyin.' };
      }
    }
    return { kind: 'network_error', message: 'Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.' };
  }
}
