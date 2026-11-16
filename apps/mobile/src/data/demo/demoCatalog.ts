/**
 * In-memory implementation of the catalogue interface for Demo mode. Responses have exactly
 * the API's shapes so that screens use one code path, but they always carry mode 'demo' and
 * are rendered with visible demo labels.
 */
import type {
  DocumentSectionsResponse,
  DocumentType,
  MedicationSearchResponse,
} from '@/api/types';
import { SEARCH_PAGE_SIZE } from '@/api/medilensApi';
import type { CatalogSource } from '@/data/catalog';
import { demoDocuments, demoMedications, demoProducts, demoSections } from '@/data/demo/demoData';
import { normalizeGtin } from '@/data/gtin';
import { normalizeSearchText } from '@/data/normalize';
import { ApiError } from '@/lib/http';

function notFound(message: string): never {
  throw new ApiError({ status: 404, code: 'not_found', message });
}

export function createDemoCatalog({ delayMs = 300 }: { delayMs?: number } = {}): CatalogSource {
  const wait = <T,>(value: () => T): Promise<T> =>
    new Promise((resolve, reject) => {
      const run = () => {
        try {
          resolve(value());
        } catch (error) {
          reject(error);
        }
      };
      if (delayMs > 0) setTimeout(run, delayMs);
      else run();
    });

  const findProduct = (productId: string) =>
    demoProducts.find((product) => product.id === productId) ?? notFound('Product not found.');

  return {
    mode: 'demo',
    searchMedicines: (query, offset = 0, limit = SEARCH_PAGE_SIZE) =>
      wait<MedicationSearchResponse>(() => {
        const key = normalizeSearchText(query);
        const matches = demoMedications
          .filter(
            (medication) =>
              !key ||
              normalizeSearchText(medication.brand_name).includes(key) ||
              medication.products.some((product) =>
                product.active_ingredients.some((name) => normalizeSearchText(name).includes(key)),
              ),
          )
          .map(({ id, brand_name, manufacturer }) => ({ id, brand_name, manufacturer }));
        return { items: matches.slice(offset, offset + limit), total: matches.length, limit, offset };
      }),
    getMedicine: (medicationId) =>
      wait(() => demoMedications.find((m) => m.id === medicationId) ?? notFound('Medication not found.')),
    getProduct: (productId) => wait(() => findProduct(productId)),
    getProductByGtin: (gtin) =>
      wait(() => {
        const canonical = normalizeGtin(gtin);
        if (!canonical.ok) {
          throw new ApiError({ status: 422, code: 'validation_error', message: canonical.message });
        }
        return (
          demoProducts.find((product) =>
            product.identifiers.some((identifier) => identifier.identifier_value === canonical.value),
          ) ?? notFound('Product not found.')
        );
      }),
    getProductDocuments: (productId, documentType?: DocumentType) =>
      wait(() => {
        const product = findProduct(productId);
        const items = product.documents.filter(
          (document) => !documentType || document.document_type === documentType,
        );
        return { product_id: productId, items };
      }),
    getDocumentSections: (documentId) =>
      wait<DocumentSectionsResponse>(() => {
        const document = demoDocuments.find((item) => item.id === documentId);
        if (!document) notFound('Document not found.');
        return {
          document_id: document.id,
          document_type: document.document_type,
          title: document.title,
          status: document.status,
          items: demoSections[document.id] ?? [],
        };
      }),
  };
}

export const demoCatalog = createDemoCatalog();
