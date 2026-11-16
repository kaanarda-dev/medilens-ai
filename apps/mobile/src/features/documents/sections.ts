/**
 * Mapping of the standard Kullanma Talimatı (KT) sections (keys "1"–"5", as produced by the
 * ingestion pipeline) to the accordion titles of the design. Content is always the original
 * section text; only the accordion title comes from the design.
 */
import type { LucideIcon } from 'lucide-react-native';
import { Activity, BookOpen, Package, Pill, Users } from 'lucide-react-native';

import type { DocumentMetadata, DocumentType } from '@/api/types';

export type KtAccordion = { key: string; title: string; icon: LucideIcon };

/** Display order follows the design: purpose, who may use, side effects, …, how to use. */
export const KT_ACCORDIONS: KtAccordion[] = [
  { key: '1', title: 'Ne İşe Yarar?', icon: Pill },
  { key: '2', title: 'Kimler Kullanabilir?', icon: Users },
  { key: '4', title: 'Olası Yan Etkiler', icon: Activity },
  { key: '3', title: 'Kullanma Talimatı', icon: BookOpen },
  { key: '5', title: 'Saklama', icon: Package },
];

export function currentDocument(documents: DocumentMetadata[], type: DocumentType): DocumentMetadata | undefined {
  return documents.find((document) => document.document_type === type && document.status === 'current');
}

export const DOCUMENT_TYPE_LABEL: Record<DocumentType, string> = {
  KUB: 'Kısa Ürün Bilgisi (KÜB)',
  KT: 'Kullanma Talimatı (KT)',
};

export const DOCUMENT_TYPE_SHORT: Record<DocumentType, string> = { KUB: 'KÜB', KT: 'KT' };
