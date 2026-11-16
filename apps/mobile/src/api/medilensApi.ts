/**
 * Typed functions for the six read-only MediLens endpoints. Uses the shared HTTP client and
 * the environment-based base URL (src/config/api.ts). Production code only — no mock data.
 */
import type {
  DocumentSectionsResponse,
  DocumentType,
  MedicationDetailResponse,
  MedicationSearchResponse,
  ProductDetailResponse,
  ProductDocumentsResponse,
} from '@/api/types';
import { apiClient } from '@/lib/http';
import type { HttpClient } from '@/lib/http';

export const SEARCH_PAGE_SIZE = 20;

export function createMedilensApi(client: HttpClient = apiClient) {
  const id = (value: string) => encodeURIComponent(value);
  return {
    searchMedicines: (query: string, offset = 0, limit = SEARCH_PAGE_SIZE) =>
      client.get<MedicationSearchResponse>('/medicines', {
        query: { query: query.trim() || undefined, limit, offset },
      }),
    getMedicine: (medicationId: string) =>
      client.get<MedicationDetailResponse>(`/medicines/${id(medicationId)}`),
    getProduct: (productId: string) =>
      client.get<ProductDetailResponse>(`/products/${id(productId)}`),
    getProductByGtin: (gtin: string) =>
      client.get<ProductDetailResponse>(`/products/by-gtin/${id(gtin)}`),
    getProductDocuments: (productId: string, documentType?: DocumentType) =>
      client.get<ProductDocumentsResponse>(`/products/${id(productId)}/documents`, {
        query: { document_type: documentType },
      }),
    getDocumentSections: (documentId: string) =>
      client.get<DocumentSectionsResponse>(`/documents/${id(documentId)}/sections`),
  };
}

export type MedilensApi = ReturnType<typeof createMedilensApi>;

export const medilensApi = createMedilensApi();
