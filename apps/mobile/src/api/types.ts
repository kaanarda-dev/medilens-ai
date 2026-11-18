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

// --- Photo recognition (POST /recognition/image; backend/app/schemas/recognition.py) ------

export type RecognitionStatus = 'matched' | 'needs_confirmation' | 'not_recognized';
export type RecognitionReason = 'blank_image' | 'no_text' | 'no_catalog_match';
export type MatchLevel = 'exact' | 'partial' | 'weak';

export interface OcrBoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface OcrWord {
  text: string;
  /** Exactly as supplied by the OCR engine (Tesseract 0–100); not a probability. */
  confidence: number | null;
  bbox: OcrBoundingBox | null;
  used_as_evidence: boolean;
}

export interface OcrLine {
  text: string;
  bbox: OcrBoundingBox | null;
  words: OcrWord[];
}

export interface OcrObservations {
  provider: string;
  provider_version: string | null;
  languages: string;
  status: 'text_found' | 'no_text' | 'skipped';
  skipped_reason: string | null;
  rotation_degrees: number;
  duration_ms: number;
  lines: OcrLine[];
}

export interface MatchEvidence {
  brand: boolean;
  strength: boolean;
  pharmaceutical_form: boolean;
  active_ingredients: string[];
  all_active_ingredients: boolean;
  manufacturer: boolean;
}

export interface RecognitionCandidate {
  product_id: string;
  medication_id: string;
  brand_name: string;
  manufacturer: string | null;
  strength: string;
  pharmaceutical_form: string;
  package_description: string | null;
  status: ProductStatus;
  active_ingredients: string[];
  match_level: MatchLevel;
  evidence: MatchEvidence;
}

export interface RecognitionResponse {
  status: RecognitionStatus;
  reason: RecognitionReason | null;
  candidates: RecognitionCandidate[];
  candidates_truncated: boolean;
  observed: { strengths: string[] };
  ocr: OcrObservations;
  image: {
    source_format: 'JPEG' | 'PNG';
    original_width: number;
    original_height: number;
    width: number;
    height: number;
  };
  processing_ms: number;
  disclaimer: string;
}

// --- Source-grounded assistant (POST /assistant/ask; backend/app/schemas/assistant.py) ------

export type AssistantStatus = 'answered' | 'insufficient_evidence' | 'no_documents' | 'refused';
export type AssistantEvidenceStatus = 'sufficient' | 'insufficient' | 'conflicting' | 'none' | 'not_evaluated';

export interface AssistantCitation {
  id: string;
  document_id: string;
  document_type: DocumentType;
  document_title: string;
  document_version: string | null;
  publication_date: string | null;
  section_id: string;
  section_key: string;
  section_heading: string;
  page_number: number | null;
  passage_index: number;
  char_start: number;
  char_end: number;
}

export interface AssistantAnswer {
  status: AssistantStatus;
  evidence_status: AssistantEvidenceStatus;
  /** extractive: verbatim document passages (no generative AI); llm: cited generated statements. */
  mode: 'extractive' | 'llm';
  message: string;
  excerpts: { citation_id: string; text: string }[];
  statements: { text: string; citation_ids: string[] }[];
  citations: AssistantCitation[];
  safety: { status: 'allowed' | 'refused' | 'emergency'; category: string | null };
  product: { id: string; brand_name: string; strength: string; pharmaceutical_form: string };
  notices: string[];
  processing_ms: number;
  disclaimer: string;
}
