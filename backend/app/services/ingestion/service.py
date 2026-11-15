"""Stage F — provenance, duplicate detection and the human review workflow.

Lifecycle of an imported document::

    import ─▶ draft (not public) ─▶ [update / relink / replace sections] ─▶ verify ─▶ publish
                                                                             (still   (current;
                                                                              draft)   previous
                                                                                       current →
                                                                                       superseded)

Rules:
- Imports always create a ``draft``; nothing is ever published automatically.
- Corrections are only possible before verification; verified content is locked.
- Verification is an explicit operation with a reviewer identity; it requires a source URL,
  at least one section and acknowledgement of every review flag.
- Publication requires prior verification and unchanged content (hash recorded at
  verification); it supersedes the previous current version instead of overwriting it.
- Every operation writes an audit event. Exact duplicate files (SHA-256) are refused.
- None of this establishes that a file is authentic: verification means that a person
  compared the stored content with the official source they cite.

Services never commit; the caller (CLI) owns the transaction.
"""

import getpass
import hashlib
import json
import logging
import re
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AuditAction,
    DocumentAuditEvent,
    DocumentSection,
    DocumentStatus,
    DocumentType,
    MedicationProduct,
    OfficialDocument,
)
from app.schemas.common import InputModel, Text100, Text500
from app.schemas.documents import DocumentSectionCreate, SourceUrl
from app.services.ingestion.classification import classify, resolve_document_type
from app.services.ingestion.errors import (
    DocumentNotFoundError,
    DuplicateDocumentError,
    IngestionError,
    ProductMatchError,
    ReviewFlag,
    WorkflowError,
)
from app.services.ingestion.extraction import extract_text
from app.services.ingestion.matching import (
    ProductCheck,
    ProductEvidence,
    check_product,
    extract_evidence,
    find_candidates,
)
from app.services.ingestion.sections import ExtractedSection, extract_sections
from app.services.ingestion.validation import FileLimits, read_pdf_file
from app.services.medications.repository import MedicationRepository, OfficialDocumentRepository

logger = logging.getLogger(__name__)

REPORT_SCHEMA_VERSION = 1
MAX_ACTOR_LENGTH = 255
_DATE_PATTERN = re.compile(r"\b\d{1,2}[./]\d{1,2}[./]\d{4}\b")


# --- Inputs / outputs ----------------------------------------------------------------------


class SourceMetadata(InputModel):
    """Source-provided metadata. Only what the operator explicitly states is stored."""

    title: Text500 | None = None
    source_url: SourceUrl | None = None
    document_version: Text100 | None = None
    publication_date: date | None = None
    retrieved_at: AwareDatetime | None = None


class SectionReplacement(InputModel):
    sections: list[DocumentSectionCreate]

    def model_post_init(self, _context: Any) -> None:
        keys = [section.section_key for section in self.sections]
        orders = [section.section_order for section in self.sections]
        if not self.sections:
            raise ValueError("at least one section is required")
        if len(keys) != len(set(keys)) or len(orders) != len(set(orders)):
            raise ValueError("section_key and section_order must be unique")


@dataclass(frozen=True)
class ImportRequest:
    path: Path
    actor: str
    document_type: DocumentType | None = None
    product_id: uuid.UUID | None = None
    override_reason: str | None = None
    metadata: SourceMetadata = field(default_factory=SourceMetadata)


@dataclass(frozen=True)
class ImportResult:
    document: OfficialDocument
    flags: list[ReviewFlag]
    match_method: str


@dataclass(frozen=True)
class DocumentPreview:
    document: OfficialDocument
    sections: list[DocumentSection]
    events: list[DocumentAuditEvent]

    @property
    def review_flags(self) -> list[dict[str, Any]]:
        return list((self.document.extraction_report or {}).get("review_flags", []))


# --- Helpers ---------------------------------------------------------------------------------


def _require_actor(actor: str) -> str:
    cleaned = (actor or "").strip()
    if not cleaned:
        raise WorkflowError("An actor / reviewer identity is required.", code="actor_required")
    if len(cleaned) > MAX_ACTOR_LENGTH:
        raise WorkflowError("The actor identity is too long.", code="actor_required")
    return cleaned


def _system_user() -> str:
    try:
        return getpass.getuser()
    except Exception:  # no login name in some containers
        return "unknown"


def content_sha256(sections: list[DocumentSection]) -> str:
    """Fingerprint of the stored section content (used to lock verified content)."""
    payload = [
        [s.section_key, s.heading, s.content, s.page_number, s.section_order]
        for s in sorted(sections, key=lambda section: section.section_order)
    ]
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _date_candidates(document_type: DocumentType, sections: list[ExtractedSection]) -> list[dict]:
    """Dates written in the document, reported for the reviewer — never stored as metadata."""
    found: list[dict] = []
    for section in sections:
        relevant = (document_type is DocumentType.KUB and section.key in {"9", "10"}) or (
            document_type is DocumentType.KT
        )
        if not relevant:
            continue
        for line in section.content.splitlines():
            if document_type is DocumentType.KT and "onaylan" not in line.casefold():
                continue
            found.extend({"section": section.key, "text": m} for m in _DATE_PATTERN.findall(line))
    return found[:5]


def _metadata_error(exc: ValidationError) -> IngestionError:
    problems = "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )
    return IngestionError(f"Invalid metadata — {problems}", code="invalid_metadata")


def _stored_as_extracted(document: OfficialDocument) -> list[ExtractedSection]:
    return [
        ExtractedSection(s.section_key, s.heading, s.content, s.page_number or 1, s.section_order)
        for s in sorted(document.sections, key=lambda section: section.section_order)
    ]


# --- Service ---------------------------------------------------------------------------------


class DocumentIngestionService:
    def __init__(self, session: Session, limits: FileLimits) -> None:
        self.session = session
        self.limits = limits
        self.documents = OfficialDocumentRepository(session)
        self.medications = MedicationRepository(session)

    # --- Import --------------------------------------------------------------------------

    def import_document(self, request: ImportRequest) -> ImportResult:
        actor = _require_actor(request.actor)
        pdf = read_pdf_file(request.path, self.limits)  # Stage A
        extraction = extract_text(pdf)  # Stage B
        classification = classify(extraction.lines)  # Stage C
        resolved = resolve_document_type(classification, request.document_type)
        section_result = extract_sections(extraction.lines, resolved.document_type)  # Stage D

        flags = [*extraction.flags, *resolved.flags, *section_result.flags]
        evidence = extract_evidence(resolved.document_type, section_result.sections)
        product, match_method, checks = self._resolve_product(  # Stage E
            evidence, request.product_id, request.override_reason
        )
        if match_method == "operator_override":
            flags.append(
                ReviewFlag(
                    "product_check_overridden", "Product checks were overridden by the operator."
                )
            )

        flags += self._duplicate_flags(pdf.sha256, product.id, resolved.document_type)
        metadata = request.metadata
        self._check_version_free(product.id, resolved.document_type, metadata.document_version)

        title, title_source = self._title(metadata.title, evidence, section_result.sections)
        report = {
            "schema_version": REPORT_SCHEMA_VERSION,
            "extractor": extraction.extractor,
            "size_bytes": pdf.size_bytes,
            "character_count": extraction.character_count,
            "classification": {
                "detected": classification.detected.value if classification.detected else None,
                "resolved": resolved.document_type.value,
                "method": resolved.method,
                "kub_evidence": classification.kub_evidence,
                "kt_evidence": classification.kt_evidence,
            },
            "sections": {
                "count": len(section_result.sections),
                "keys": [section.key for section in section_result.sections],
                "kt_canonical": {
                    section.key: section.canonical
                    for section in section_result.sections
                    if section.canonical
                },
                "notes": section_result.notes,
            },
            "product_match": {
                "method": match_method,
                "product_name_line": evidence.product_name,
                "holder_found": evidence.holder_text is not None,
                "checks": [check.to_dict() for check in checks],
                "override_reason": request.override_reason
                if match_method == "operator_override"
                else None,
            },
            "title_source": title_source,
            "date_candidates": _date_candidates(resolved.document_type, section_result.sections),
            "review_flags": [flag.to_dict() for flag in flags],
        }

        document = OfficialDocument(
            product_id=product.id,
            document_type=resolved.document_type,
            title=title,
            source_url=metadata.source_url,
            document_version=metadata.document_version,
            publication_date=metadata.publication_date,
            retrieved_at=metadata.retrieved_at,
            checksum=pdf.sha256,
            status=DocumentStatus.DRAFT,
            import_reference=self._new_import_reference(pdf.sha256),
            source_filename=pdf.filename,
            page_count=pdf.page_count,
            extraction_report=report,
            sections=[
                DocumentSection(
                    section_key=section.key,
                    heading=section.heading[:500],
                    content=section.content,
                    page_number=section.page_number,
                    section_order=section.order,
                )
                for section in section_result.sections
            ],
        )
        self.session.add(document)
        self.session.flush()
        self.documents.add_audit_event(
            document.id,
            AuditAction.IMPORTED,
            actor,
            {
                "system_user": _system_user(),
                "checksum": pdf.sha256,
                "source_filename": pdf.filename,
                "page_count": pdf.page_count,
                "document_type": resolved.document_type.value,
                "classification_method": resolved.method,
                "product_id": str(product.id),
                "product_match_method": match_method,
                "section_count": len(section_result.sections),
                "review_flags": [flag.code for flag in flags],
                "content_sha256": content_sha256(document.sections),
            },
        )
        logger.info(
            "Document imported as draft",
            extra={
                "document_id": str(document.id),
                "import_reference": document.import_reference,
                "document_type": resolved.document_type.value,
                "review_flag_count": len(flags),
            },
        )
        return ImportResult(document=document, flags=flags, match_method=match_method)

    def _resolve_product(
        self,
        evidence: ProductEvidence,
        product_id: uuid.UUID | None,
        override_reason: str | None,
    ) -> tuple[MedicationProduct, str, list[ProductCheck]]:
        if product_id is not None:
            product = self.medications.get_product(product_id)
            if product is None:
                raise ProductMatchError(
                    "The given product does not exist.", code="product_not_found"
                )
            check = check_product(product, evidence)
            if check.passed:
                return product, "operator_selected_verified", [check]
            if override_reason and override_reason.strip():
                return product, "operator_override", [check]
            raise ProductMatchError(
                "The document does not match the given product exactly "
                f"({self._describe(check)}). Fix the product id, or record a reason with "
                "--override-product-check if the document genuinely covers this product.",
                code="product_mismatch",
            )

        checks = find_candidates(self.session, evidence)
        passed = [check for check in checks if check.passed]
        if len(passed) == 1:
            product = self.medications.get_product(passed[0].product_id)
            assert product is not None
            return product, "exact_unique_match", checks
        if len(passed) > 1:
            ids = ", ".join(str(check.product_id) for check in passed)
            raise ProductMatchError(
                f"Several products match exactly ({ids}); the document may cover several "
                "variants. Choose one with --product-id (one product per stored document)."
            )
        detail = "; ".join(f"{c.product_id}: {self._describe(c)}" for c in checks) or "none"
        raise ProductMatchError(
            "No product matches the document exactly "
            f"(product name line: {evidence.product_name!r}; candidates: {detail}). "
            "Specify the product explicitly with --product-id."
        )

    @staticmethod
    def _describe(check: ProductCheck) -> str:
        def mark(value: bool | None) -> str:
            return "n/a" if value is None else ("ok" if value else "MISMATCH")

        return (
            f"brand {mark(check.brand)}, strength {mark(check.strength)}, "
            f"form {mark(check.form)}, manufacturer {mark(check.manufacturer)}"
        )

    def _duplicate_flags(
        self, checksum: str, product_id: uuid.UUID, document_type: DocumentType
    ) -> list[ReviewFlag]:
        existing = self.documents.find_by_checksum(checksum)
        same = [
            d for d in existing if d.product_id == product_id and d.document_type == document_type
        ]
        if same:
            refs = ", ".join(f"{d.id} ({d.status})" for d in same)
            raise DuplicateDocumentError(
                f"This exact file (SHA-256 {checksum[:12]}…) is already stored "
                f"for this product: {refs}."
            )
        if existing:
            return [
                ReviewFlag(
                    "same_file_other_products",
                    "The same file is already linked to other products: "
                    + ", ".join(str(d.product_id) for d in existing),
                )
            ]
        return []

    def _check_version_free(
        self, product_id: uuid.UUID, document_type: DocumentType, version: str | None
    ) -> None:
        if version is None:
            return
        clash = self.session.scalar(
            select(OfficialDocument.id).where(
                OfficialDocument.product_id == product_id,
                OfficialDocument.document_type == document_type,
                OfficialDocument.document_version == version,
            )
        )
        if clash is not None:
            raise DuplicateDocumentError(
                f"Version {version!r} is already stored for this product ({clash}).",
                code="duplicate_version",
            )

    @staticmethod
    def _title(
        operator_title: str | None, evidence: ProductEvidence, sections: list[ExtractedSection]
    ) -> tuple[str, str]:
        if operator_title:
            return operator_title, "operator"
        if evidence.product_name:
            return evidence.product_name[:500], "extracted_product_name"
        if sections:
            return sections[0].heading[:500], "extracted_first_heading"
        return "(başlık yok)", "placeholder"

    @staticmethod
    def _new_import_reference(checksum: str) -> str:
        timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        return f"IMP-{timestamp}-{checksum[:10]}-{secrets.token_hex(3)}"

    # --- Review ----------------------------------------------------------------------------

    def _get(self, document_id: uuid.UUID, *, for_update: bool = False) -> OfficialDocument:
        document = self.documents.get(document_id, with_sections=True, for_update=for_update)
        if document is None:
            raise DocumentNotFoundError("Document not found.")
        return document

    @staticmethod
    def _require_unverified_draft(document: OfficialDocument) -> None:
        if document.status is not DocumentStatus.DRAFT or document.verified_at is not None:
            raise WorkflowError(
                "Only unverified drafts can be changed. Verified or published content is "
                "locked; import a new version instead.",
                code="document_locked",
            )

    def preview(self, document_id: uuid.UUID) -> DocumentPreview:
        document = self._get(document_id)
        sections = sorted(document.sections, key=lambda section: section.section_order)
        return DocumentPreview(document, sections, self.documents.list_audit_events(document_id))

    def list_documents(
        self,
        *,
        product_id: uuid.UUID | None = None,
        status: DocumentStatus | None = None,
        limit: int = 50,
    ) -> list[OfficialDocument]:
        return self.documents.list_documents(product_id=product_id, status=status, limit=limit)

    def update_metadata(
        self, document_id: uuid.UUID, actor: str, changes: dict[str, Any]
    ) -> OfficialDocument:
        actor = _require_actor(actor)
        try:
            validated = SourceMetadata(**changes)
        except ValidationError as exc:
            raise _metadata_error(exc) from exc
        document = self._get(document_id, for_update=True)
        self._require_unverified_draft(document)

        provided = validated.model_dump(exclude_unset=True)
        if not provided:
            raise WorkflowError("No changes were given.", code="no_changes")
        if "document_version" in provided:
            self._check_version_free(
                document.product_id, document.document_type, provided["document_version"]
            )
        diff = {}
        for name, value in provided.items():
            old = getattr(document, name)
            if old != value:
                diff[name] = {"old": _jsonable(old), "new": _jsonable(value)}
                setattr(document, name, value)
        if not diff:
            raise WorkflowError("The given values are already stored.", code="no_changes")
        self.session.flush()
        self.documents.add_audit_event(
            document.id, AuditAction.METADATA_UPDATED, actor, {"changes": diff}
        )
        return document

    def relink_product(
        self,
        document_id: uuid.UUID,
        actor: str,
        product_id: uuid.UUID,
        override_reason: str | None = None,
    ) -> OfficialDocument:
        actor = _require_actor(actor)
        document = self._get(document_id, for_update=True)
        self._require_unverified_draft(document)
        if document.product_id == product_id:
            raise WorkflowError(
                "The document is already linked to this product.", code="no_changes"
            )

        evidence = extract_evidence(document.document_type, _stored_as_extracted(document))
        product, method, checks = self._resolve_product(evidence, product_id, override_reason)
        if document.checksum:
            same = [
                d
                for d in self.documents.find_by_checksum(document.checksum)
                if d.product_id == product.id and d.document_type == document.document_type
            ]
            if same:
                raise DuplicateDocumentError("This file is already stored for the target product.")
        self._check_version_free(product.id, document.document_type, document.document_version)

        previous = document.product_id
        document.product_id = product.id
        report = dict(document.extraction_report or {})
        report["product_match"] = {
            **report.get("product_match", {}),
            "method": method,
            "checks": [check.to_dict() for check in checks],
            "override_reason": override_reason if method == "operator_override" else None,
        }
        if method == "operator_override":
            report["review_flags"] = [
                *report.get("review_flags", []),
                ReviewFlag("product_check_overridden", "Product checks were overridden.").to_dict(),
            ]
        document.extraction_report = report
        self.session.flush()
        self.documents.add_audit_event(
            document.id,
            AuditAction.PRODUCT_RELINKED,
            actor,
            {
                "from_product_id": str(previous),
                "to_product_id": str(product.id),
                "method": method,
                "override_reason": override_reason if method == "operator_override" else None,
            },
        )
        return document

    def replace_sections(
        self, document_id: uuid.UUID, actor: str, payload: dict[str, Any]
    ) -> OfficialDocument:
        actor = _require_actor(actor)
        try:
            replacement = SectionReplacement(**payload)
        except (ValidationError, ValueError) as exc:
            message = _metadata_error(exc).message if isinstance(exc, ValidationError) else str(exc)
            raise IngestionError(
                f"Invalid sections file: {message}", code="invalid_sections"
            ) from exc
        document = self._get(document_id, for_update=True)
        self._require_unverified_draft(document)

        before_hash, before_count = content_sha256(document.sections), len(document.sections)
        document.sections.clear()
        self.session.flush()  # delete old rows before inserting rows with the same keys
        document.sections.extend(
            DocumentSection(
                section_key=section.section_key,
                heading=section.heading,
                content=section.content,
                page_number=section.page_number,
                section_order=section.section_order,
            )
            for section in replacement.sections
        )
        self.session.flush()
        self.documents.add_audit_event(
            document.id,
            AuditAction.SECTIONS_REPLACED,
            actor,
            {
                "before_count": before_count,
                "after_count": len(document.sections),
                "before_content_sha256": before_hash,
                "after_content_sha256": content_sha256(document.sections),
            },
        )
        return document

    # --- Verification and publication ----------------------------------------------------

    def verify(
        self,
        document_id: uuid.UUID,
        actor: str,
        *,
        acknowledge_review_flags: bool = False,
        note: str | None = None,
    ) -> OfficialDocument:
        actor = _require_actor(actor)
        document = self._get(document_id, for_update=True)
        if document.status is not DocumentStatus.DRAFT:
            raise WorkflowError("Only draft documents can be verified.")
        if document.verified_at is not None:
            raise WorkflowError("The document is already verified.", code="already_verified")
        if not document.source_url:
            raise WorkflowError(
                "A source URL is required before verification (documents update --source-url).",
                code="source_url_required",
            )
        if not document.sections:
            raise WorkflowError("The document has no sections.", code="no_sections")
        flags = (document.extraction_report or {}).get("review_flags", [])
        if flags and not acknowledge_review_flags:
            codes = ", ".join(flag["code"] for flag in flags)
            raise WorkflowError(
                f"Unresolved review flags: {codes}. Review them and confirm with "
                "--acknowledge-review-flags.",
                code="review_flags_unacknowledged",
            )

        document.verified_at = self.session.scalar(select(func.now()))
        document.verified_by = actor
        self.session.flush()
        self.documents.add_audit_event(
            document.id,
            AuditAction.VERIFIED,
            actor,
            {
                "system_user": _system_user(),
                "content_sha256": content_sha256(document.sections),
                "source_url": document.source_url,
                "acknowledged_review_flags": [flag["code"] for flag in flags],
                "note": (note or "").strip() or None,
            },
        )
        return document

    def publish(self, document_id: uuid.UUID, actor: str) -> OfficialDocument:
        actor = _require_actor(actor)
        document = self._get(document_id, for_update=True)
        if document.status is not DocumentStatus.DRAFT:
            raise WorkflowError(
                f"Only verified drafts can be published (status: {document.status.value})."
            )
        if document.verified_at is None or not document.verified_by:
            raise WorkflowError(
                "The document has not been verified; run documents verify first.",
                code="verification_required",
            )
        if not document.source_url:
            raise WorkflowError("A source URL is required.", code="source_url_required")
        verified_event = next(
            (
                event
                for event in reversed(self.documents.list_audit_events(document.id))
                if event.action is AuditAction.VERIFIED
            ),
            None,
        )
        current_hash = content_sha256(document.sections)
        if verified_event is None or verified_event.details.get("content_sha256") != current_hash:
            raise WorkflowError(
                "The content differs from the verified content; it cannot be published.",
                code="content_changed",
            )

        previous = self.documents.get_current(
            document.product_id, document.document_type, for_update=True
        )
        if (
            previous is not None
            and previous.publication_date
            and document.publication_date
            and document.publication_date < previous.publication_date
        ):
            raise WorkflowError(
                "The document is older than the current version "
                f"({document.publication_date} < {previous.publication_date}); not published.",
                code="older_than_current",
            )
        if previous is not None:
            previous.status = DocumentStatus.SUPERSEDED
            self.session.flush()  # free the single-current slot before promoting
            self.documents.add_audit_event(
                previous.id, AuditAction.SUPERSEDED, actor, {"superseded_by": str(document.id)}
            )
        document.status = DocumentStatus.CURRENT
        self.session.flush()
        self.documents.add_audit_event(
            document.id,
            AuditAction.PUBLISHED,
            actor,
            {
                "system_user": _system_user(),
                "previous_current_id": str(previous.id) if previous else None,
                "content_sha256": current_hash,
            },
        )
        logger.info("Document published", extra={"document_id": str(document.id)})
        return document


def _jsonable(value: Any) -> Any:
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value
