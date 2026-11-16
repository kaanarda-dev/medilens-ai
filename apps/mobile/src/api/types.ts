/**
 * Response types of the MediLens read-only API (/api/v1).
 *
 * Mirrors the backend Pydantic response schemas (backend/app/schemas/catalog.py) as exposed
 * in the OpenAPI document (/api/v1/openapi.json). UUIDs and dates are ISO strings.
 */

export type ProductStatus = 'active' | 'suspended' | 'discontinued';
export type DocumentStatus = 'draft' | 'current' | 'superseded' | 'withdrawn';
export type DocumentType = 'KUB' | 'KT';
export type IdentifierType = 'gtin';

export interface MedicationSearchItem {
  id: string;
  brand_name: string;
  manufacturer: string | null;
}

export interface MedicationSearchResponse {
  items: MedicationSearchItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface ProductVariant {
  id: string;
  strength: string;
  pharmaceutical_form: string;
  package_description: string | null;
  status: ProductStatus;
  active_ingredients: string[];
}

export interface MedicationDetailResponse {
  id: string;
  brand_name: string;
  manufacturer: string | null;
  products: ProductVariant[];
}

export interface ProductIngredient {
  id: string;
  name: string;
  /** Exact decimal as a string ("250", "0.5"), if recorded. */
  amount: string | null;
  unit: string | null;
  concentration_basis: string | null;
}

export interface ProductIdentifierItem {
  identifier_type: IdentifierType;
  /** GTINs are returned as 14 digits. */
  identifier_value: string;
}

export interface DocumentMetadata {
  id: string;
  document_type: DocumentType;
  title: string;
  document_version: string | null;
  /** ISO date (YYYY-MM-DD). */
  publication_date: string | null;
  /** ISO date-time. */
  verified_at: string | null;
  /** Public API returns only 'current' or 'superseded'. */
  status: DocumentStatus;
  source_url: string;
}

export interface ProductDetailResponse {
  id: string;
  medication_id: string;
  brand_name: string;
  manufacturer: string | null;
  strength: string;
  pharmaceutical_form: string;
  package_description: string | null;
  status: ProductStatus;
  active_ingredients: ProductIngredient[];
  identifiers: ProductIdentifierItem[];
  documents: DocumentMetadata[];
}

export interface ProductDocumentsResponse {
  product_id: string;
  items: DocumentMetadata[];
}

export interface DocumentSectionItem {
  section_key: string;
  heading: string;
  content: string;
  page_number: number | null;
  section_order: number;
}

export interface DocumentSectionsResponse {
  document_id: string;
  document_type: DocumentType;
  title: string;
  status: DocumentStatus;
  items: DocumentSectionItem[];
}
