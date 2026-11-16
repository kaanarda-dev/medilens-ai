import type { DocumentMetadata, ProductStatus } from '@/api/types';
import { formatDate, hostOf } from '@/lib/params';
import type { DataMode } from '@/settings/SettingsProvider';

export const STATUS_LABEL: Record<ProductStatus, string | undefined> = {
  active: undefined,
  suspended: 'askıda',
  discontinued: 'piyasada değil',
};

/** Second line of a source citation: host · version · publication date (· fictional). */
export function documentMeta(document: DocumentMetadata, source: DataMode): string {
  return [
    hostOf(document.source_url),
    document.document_version ? `Sürüm ${document.document_version}` : null,
    formatDate(document.publication_date) ? `Yayım ${formatDate(document.publication_date)}` : null,
    source === 'demo' ? 'kurgusal kaynak' : null,
  ]
    .filter(Boolean)
    .join(' · ');
}
