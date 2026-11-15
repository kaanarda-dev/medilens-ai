"""PostgreSQL integration tests for document ingestion, review, verification and publication."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import (
    AuditAction,
    DocumentAuditEvent,
    DocumentStatus,
    DocumentType,
    OfficialDocument,
    ProductStatus,
)
from app.schemas.medications import MedicationProductCreate
from app.services.ingestion.errors import (
    ClassificationError,
    DuplicateDocumentError,
    IngestionError,
    InvalidFileError,
    ProductMatchError,
    WorkflowError,
)
from app.services.ingestion.service import DocumentIngestionService, ImportRequest, SourceMetadata
from app.services.ingestion.validation import FileLimits
from app.services.medications.catalog import MedicationCatalog
from app.services.medications.repository import MedicationRepository
from tests.fixtures.fictional_catalog import FictionalCatalog, seed_fictional_catalog
from tests.fixtures.pdf_factory import (
    SYNTHETIC_BODY,
    TURKISH_SAMPLE,
    kt_pages,
    kub_pages,
    neutral_pages,
    write_pdf,
)

SOURCE_URL = "https://example.invalid/kurgusal/kurgulin-500-kub-v3.pdf"
LIMITS = FileLimits(max_bytes=5 * 1024 * 1024, max_pages=50)
Importer = Callable[..., OfficialDocument]


@pytest.fixture
def catalog(db_session: Session) -> FictionalCatalog:
    return seed_fictional_catalog(db_session)


@pytest.fixture
def service(db_session: Session) -> DocumentIngestionService:
    return DocumentIngestionService(db_session, LIMITS)


@pytest.fixture
def kub_file(tmp_path: Path) -> Path:
    return write_pdf(tmp_path / "kurgulin-500-kub.pdf", kub_pages())


def _request(
    path: Path,
    *,
    actor: str = "Test Operatörü",
    metadata: SourceMetadata | None = None,
    **options: object,
) -> ImportRequest:
    return ImportRequest(path=path, actor=actor, metadata=metadata or SourceMetadata(), **options)  # type: ignore[arg-type]


def _document_count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(OfficialDocument)) or 0


def _public_ids(
    db_session: Session, product_id: uuid.UUID, document_type: DocumentType | None = None
) -> list[uuid.UUID]:
    documents = MedicationCatalog(db_session).list_public_documents(product_id, document_type)
    return [document.id for document in documents or []]


# --- Import ------------------------------------------------------------------------------------


def test_valid_kub_is_imported_as_nonpublic_draft(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    result = service.import_document(_request(kub_file))
    document = result.document

    assert document.status is DocumentStatus.DRAFT
    assert document.verified_at is None and document.verified_by is None
    assert document.product_id == catalog.kurgulin_500_tablet.id
    assert result.match_method == "exact_unique_match"
    assert document.document_type is DocumentType.KUB
    assert document.checksum == hashlib.sha256(kub_file.read_bytes()).hexdigest()
    assert document.page_count == 2
    assert document.source_filename == "kurgulin-500-kub.pdf"
    assert document.import_reference.startswith("IMP-")
    # Nothing that the source did not state is invented.
    assert document.document_version is None
    assert document.publication_date is None
    assert document.source_url is None
    assert document.title == "KURGULİN 500 mg film kaplı tablet"
    assert document.extraction_report["title_source"] == "extracted_product_name"
    assert result.flags == []
    # Not visible through the public API.
    assert document.id not in _public_ids(db_session, catalog.kurgulin_500_tablet.id)


def test_imported_sections_preserve_text_order_and_pages(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    sections = sorted(document.sections, key=lambda section: section.section_order)

    assert [s.section_key for s in sections][:6] == ["preamble", "1", "2", "3", "4", "4.1"]
    assert [s.section_order for s in sections] == list(range(len(sections)))
    by_key = {s.section_key: s for s in sections}
    assert TURKISH_SAMPLE in by_key["4.1"].content
    assert by_key["4.3"].page_number == 2
    assert by_key["1"].heading == "1. BEŞERİ TIBBİ ÜRÜNÜN ADI"


def test_extraction_report_contains_no_document_body_text(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    serialized = str(document.extraction_report)
    assert SYNTHETIC_BODY not in serialized
    assert TURKISH_SAMPLE not in serialized
    assert document.extraction_report["date_candidates"] == [
        {"section": "9", "text": "01.01.2020"},
        {"section": "10", "text": "15.03.2025"},
    ]


def test_valid_kt_is_imported(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    document = service.import_document(
        _request(write_pdf(tmp_path / "kt.pdf", kt_pages()))
    ).document
    assert document.document_type is DocumentType.KT
    assert [s.section_key for s in sorted(document.sections, key=lambda s: s.section_order)] == [
        "preamble",
        "1",
        "2",
        "3",
        "4",
        "5",
    ]
    checks = document.extraction_report["product_match"]["checks"]
    passed = [check for check in checks if check["passed"]]
    assert len(passed) == 1 and passed[0]["manufacturer"] is True


def test_import_records_audit_event(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    document = service.import_document(_request(kub_file, actor="  Ayşe Kurgu  ")).document
    events = db_session.scalars(
        select(DocumentAuditEvent).where(DocumentAuditEvent.document_id == document.id)
    ).all()
    assert [(e.action, e.actor) for e in events] == [(AuditAction.IMPORTED, "Ayşe Kurgu")]
    assert events[0].details["checksum"] == document.checksum
    assert events[0].details["product_match_method"] == "exact_unique_match"


def test_source_metadata_is_stored_only_when_given(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    metadata = SourceMetadata(
        title="Kurgulin 500 mg KÜB (kurgusal)",
        source_url=SOURCE_URL,
        document_version="3",
        publication_date=date(2026, 1, 5),
    )
    document = service.import_document(_request(kub_file, metadata=metadata)).document
    assert (document.title, document.source_url, document.document_version) == (
        "Kurgulin 500 mg KÜB (kurgusal)",
        SOURCE_URL,
        "3",
    )
    assert document.publication_date == date(2026, 1, 5)
    assert document.extraction_report["title_source"] == "operator"


def test_invalid_file_is_rejected_without_side_effects(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    tmp_path: Path,
    db_session: Session,
) -> None:
    before = _document_count(db_session)
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(InvalidFileError):
        service.import_document(_request(bad))
    assert _document_count(db_session) == before


def test_blank_actor_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    with pytest.raises(WorkflowError) as exc_info:
        service.import_document(_request(kub_file, actor="   "))
    assert exc_info.value.code == "actor_required"


# --- Classification at import ----------------------------------------------------------------


def test_ambiguous_document_requires_operator_confirmation(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "neutral.pdf", neutral_pages())
    with pytest.raises(ClassificationError):
        service.import_document(_request(path))
    result = service.import_document(
        _request(path, document_type=DocumentType.KT, product_id=catalog.kurgulin_500_tablet.id)
    )
    codes = {flag.code for flag in result.flags}
    assert {"classification_operator_confirmed", "no_sections_detected"} <= codes


def test_contradicting_document_type_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    with pytest.raises(ClassificationError) as exc_info:
        service.import_document(_request(kub_file, document_type=DocumentType.KT))
    assert exc_info.value.code == "classification_conflict"


def test_scanned_like_document_is_flagged_and_cannot_be_verified(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "scan.pdf", [[], []])
    result = service.import_document(
        _request(
            path,
            document_type=DocumentType.KUB,
            product_id=catalog.kurgulin_500_tablet.id,
            override_reason="Taranmış kurgusal belge testi",
            metadata=SourceMetadata(source_url=SOURCE_URL),
        )
    )
    assert {"low_text_pages", "insufficient_text", "no_text"} <= {f.code for f in result.flags}
    assert result.document.sections == []
    with pytest.raises(WorkflowError) as exc_info:
        service.verify(result.document.id, "Gözden Geçiren", acknowledge_review_flags=True)
    assert exc_info.value.code == "no_sections"


# --- Product matching ------------------------------------------------------------------------


def test_explicit_product_with_wrong_strength_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    with pytest.raises(ProductMatchError) as exc_info:
        service.import_document(_request(kub_file, product_id=catalog.kurgulin_250_tablet.id))
    assert exc_info.value.code == "product_mismatch"
    assert "strength MISMATCH" in str(exc_info.value)


def test_override_reason_allows_link_and_is_flagged(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    result = service.import_document(
        _request(
            kub_file,
            product_id=catalog.kurgulin_250_tablet.id,
            override_reason="Belge iki varyantı kapsıyor (kurgusal test)",
        )
    )
    assert result.match_method == "operator_override"
    assert "product_check_overridden" in {flag.code for flag in result.flags}
    assert result.document.extraction_report["product_match"]["override_reason"]


def test_unknown_brand_requires_explicit_product(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "x.pdf", kub_pages(brand="BİLİNMEYENKURGU"))
    with pytest.raises(ProductMatchError) as exc_info:
        service.import_document(_request(path))
    assert exc_info.value.code == "product_match_required"


def test_similar_brand_is_not_matched(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "x.pdf", kub_pages(brand="KURGULINE"))
    with pytest.raises(ProductMatchError):
        service.import_document(_request(path))


def test_manufacturer_mismatch_prevents_automatic_link(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "x.pdf", kub_pages(holder="Başka Kurgusal Firma A.Ş."))
    with pytest.raises(ProductMatchError, match="manufacturer MISMATCH"):
        service.import_document(_request(path))


def test_several_exact_matches_require_explicit_product(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    MedicationRepository(db_session).create_product(
        catalog.kurgulin.id,
        MedicationProductCreate(
            strength="500 mg",
            pharmaceutical_form="film kaplı tablet",
            package_description="30 film kaplı tablet",
            status=ProductStatus.ACTIVE,
        ),
    )
    with pytest.raises(ProductMatchError, match="Several products match"):
        service.import_document(_request(kub_file))
    result = service.import_document(_request(kub_file, product_id=catalog.kurgulin_500_tablet.id))
    assert result.match_method == "operator_selected_verified"


# --- Duplicates and versions -----------------------------------------------------------------


def test_exact_duplicate_file_is_refused(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    first = service.import_document(_request(kub_file)).document
    before = _document_count(db_session)
    with pytest.raises(DuplicateDocumentError, match=str(first.id)):
        service.import_document(_request(kub_file))
    assert _document_count(db_session) == before


def test_same_file_for_another_product_is_allowed_but_flagged(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    service.import_document(_request(kub_file))
    second = service.import_document(
        _request(
            kub_file,
            product_id=catalog.kurgulin_250_tablet.id,
            override_reason="Çok varyantlı belge",
        )
    )
    assert "same_file_other_products" in {flag.code for flag in second.flags}


def test_duplicate_official_version_label_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    # Fixture KÜB versions "1" and "2" already exist for this product.
    with pytest.raises(DuplicateDocumentError) as exc_info:
        service.import_document(_request(kub_file, metadata=SourceMetadata(document_version="2")))
    assert exc_info.value.code == "duplicate_version"


# --- Review: corrections -------------------------------------------------------------------


def test_metadata_corrections_are_audited(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    service.update_metadata(document.id, "Gözden Geçiren", {"source_url": SOURCE_URL})
    preview = service.preview(document.id)
    assert preview.document.source_url == SOURCE_URL
    event = preview.events[-1]
    assert event.action is AuditAction.METADATA_UPDATED
    assert event.details["changes"]["source_url"] == {"old": None, "new": SOURCE_URL}


def test_invalid_metadata_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    with pytest.raises(IngestionError) as exc_info:
        service.update_metadata(document.id, "Gözden Geçiren", {"source_url": "ftp://x.invalid/a"})
    assert exc_info.value.code == "invalid_metadata"


def test_sections_can_be_replaced_before_verification(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    payload = {
        "sections": [
            {
                "section_key": "1",
                "heading": "1. BEŞERİ TIBBİ ÜRÜNÜN ADI",
                "content": "Düzeltildi",
                "section_order": 0,
            },
            {
                "section_key": "2",
                "heading": "2. BAŞLIK",
                "content": "",
                "page_number": 1,
                "section_order": 1,
            },
        ]
    }
    service.replace_sections(document.id, "Gözden Geçiren", payload)
    preview = service.preview(document.id)
    assert [s.section_key for s in preview.sections] == ["1", "2"]
    assert preview.events[-1].action is AuditAction.SECTIONS_REPLACED
    assert preview.events[-1].details["after_count"] == 2

    duplicate_keys = {
        "sections": [payload["sections"][0], {**payload["sections"][0], "section_order": 5}]
    }
    with pytest.raises(IngestionError, match="unique"):
        service.replace_sections(document.id, "Gözden Geçiren", duplicate_keys)


def test_product_can_be_relinked_before_verification(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    with pytest.raises(ProductMatchError):
        service.relink_product(document.id, "Gözden Geçiren", catalog.kurgulin_250_tablet.id)
    service.relink_product(
        document.id, "Gözden Geçiren", catalog.kurgulin_250_tablet.id, "Kurgusal düzeltme testi"
    )
    preview = service.preview(document.id)
    assert preview.document.product_id == catalog.kurgulin_250_tablet.id
    assert preview.events[-1].action is AuditAction.PRODUCT_RELINKED
    assert "product_check_overridden" in {flag["code"] for flag in preview.review_flags}


# --- Verification and publication ----------------------------------------------------------


def _verified(
    service: DocumentIngestionService, path: Path, **metadata: object
) -> OfficialDocument:
    document = service.import_document(
        _request(path, metadata=SourceMetadata(source_url=SOURCE_URL, **metadata))
    ).document
    return service.verify(document.id, "Dr. Kurgu Gözden Geçiren", note="Kaynakla karşılaştırıldı")


def test_verification_requires_source_url(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(_request(kub_file)).document
    with pytest.raises(WorkflowError) as exc_info:
        service.verify(document.id, "Gözden Geçiren")
    assert exc_info.value.code == "source_url_required"


def test_review_flags_must_be_acknowledged(
    service: DocumentIngestionService, catalog: FictionalCatalog, tmp_path: Path
) -> None:
    path = write_pdf(tmp_path / "x.pdf", kub_pages(omit=("3",)))
    document = service.import_document(
        _request(
            path,
            product_id=catalog.kurgulin_500_tablet.id,
            override_reason="Bölüm 3 yok (test)",
            metadata=SourceMetadata(source_url=SOURCE_URL),
        )
    ).document
    with pytest.raises(WorkflowError) as exc_info:
        service.verify(document.id, "Gözden Geçiren")
    assert exc_info.value.code == "review_flags_unacknowledged"
    assert "missing_sections" in str(exc_info.value)
    verified = service.verify(document.id, "Gözden Geçiren", acknowledge_review_flags=True)
    event = service.preview(verified.id).events[-1]
    assert "missing_sections" in event.details["acknowledged_review_flags"]


def test_verification_records_reviewer_and_time_but_does_not_publish(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    document = _verified(service, kub_file)

    assert document.status is DocumentStatus.DRAFT
    assert document.verified_by == "Dr. Kurgu Gözden Geçiren"
    assert (
        document.verified_at is not None and document.verified_at.utcoffset().total_seconds() == 0
    )
    event = service.preview(document.id).events[-1]
    assert event.action is AuditAction.VERIFIED
    assert event.details["note"] == "Kaynakla karşılaştırıldı"
    # Verified drafts are still not public.
    assert document.id not in _public_ids(db_session, catalog.kurgulin_500_tablet.id)
    with pytest.raises(WorkflowError) as exc_info:
        service.verify(document.id, "Başka Biri")
    assert exc_info.value.code == "already_verified"


def test_verified_content_is_locked(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = _verified(service, kub_file)
    with pytest.raises(WorkflowError) as exc_info:
        service.update_metadata(document.id, "Gözden Geçiren", {"title": "Değişti"})
    assert exc_info.value.code == "document_locked"
    with pytest.raises(WorkflowError):
        service.replace_sections(
            document.id,
            "Gözden Geçiren",
            {
                "sections": [
                    {"section_key": "1", "heading": "H", "content": "C", "section_order": 0}
                ]
            },
        )


def test_unverified_document_cannot_be_published(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    document = service.import_document(
        _request(kub_file, metadata=SourceMetadata(source_url=SOURCE_URL))
    ).document
    with pytest.raises(WorkflowError) as exc_info:
        service.publish(document.id, "Yayıncı")
    assert exc_info.value.code == "verification_required"
    assert service.preview(document.id).document.status is DocumentStatus.DRAFT


def test_published_or_withdrawn_documents_cannot_be_published_again(
    service: DocumentIngestionService, catalog: FictionalCatalog
) -> None:
    with pytest.raises(WorkflowError):
        service.publish(catalog.kub_v2.id, "Yayıncı")  # already current
    with pytest.raises(WorkflowError):
        service.publish(catalog.kub_v1.id, "Yayıncı")  # superseded


def test_publication_supersedes_previous_version_and_preserves_history(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    document = _verified(service, kub_file, document_version="3")
    published = service.publish(document.id, "Yayın Sorumlusu")

    assert published.status is DocumentStatus.CURRENT
    db_session.expire_all()
    statuses = {
        d.document_version: d.status
        for d in db_session.scalars(
            select(OfficialDocument).where(
                OfficialDocument.product_id == catalog.kurgulin_500_tablet.id,
                OfficialDocument.document_type == DocumentType.KUB,
            )
        )
    }
    assert statuses == {
        "1": DocumentStatus.SUPERSEDED,
        "2": DocumentStatus.SUPERSEDED,
        "3": DocumentStatus.CURRENT,
    }
    # Public API: new version first, full history kept.
    assert _public_ids(db_session, catalog.kurgulin_500_tablet.id, DocumentType.KUB) == [
        published.id,
        catalog.kub_v2.id,
        catalog.kub_v1.id,
    ]
    previous_events = service.preview(catalog.kub_v2.id).events
    assert previous_events[-1].action is AuditAction.SUPERSEDED
    assert previous_events[-1].details["superseded_by"] == str(published.id)
    assert service.preview(published.id).events[-1].action is AuditAction.PUBLISHED


def test_publication_of_older_version_than_current_is_refused(
    service: DocumentIngestionService, catalog: FictionalCatalog, kub_file: Path
) -> None:
    # The current fixture version was published on 2025-03-01.
    document = _verified(service, kub_file, publication_date=date(2024, 6, 1))
    with pytest.raises(WorkflowError) as exc_info:
        service.publish(document.id, "Yayıncı")
    assert exc_info.value.code == "older_than_current"


def test_content_changed_after_verification_blocks_publication(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
) -> None:
    document = _verified(service, kub_file)
    db_session.execute(
        text("UPDATE document_sections SET content = 'kurcalandı' WHERE document_id = :id"),
        {"id": document.id},
    )
    db_session.expire_all()
    with pytest.raises(WorkflowError) as exc_info:
        service.publish(document.id, "Yayıncı")
    assert exc_info.value.code == "content_changed"


def test_documents_with_audit_history_cannot_be_deleted(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
    assert_violates: Callable[..., None],
) -> None:
    document = service.import_document(_request(kub_file)).document
    assert_violates(
        "fk_document_audit_events_document_id_official_documents",
        lambda: db_session.execute(
            text("DELETE FROM official_documents WHERE id = :id"), {"id": document.id}
        ),
    )


def test_public_document_requires_source_url_in_database(
    catalog: FictionalCatalog, db_session: Session, assert_violates: Callable[..., None]
) -> None:
    assert_violates(
        "ck_official_documents_public_requires_source_url",
        lambda: db_session.execute(
            text("UPDATE official_documents SET source_url = NULL WHERE id = :id"),
            {"id": catalog.kub_v2.id},
        ),
    )


# --- Transaction rollback ------------------------------------------------------------------


def test_failure_during_import_rolls_back_everything(
    service: DocumentIngestionService,
    catalog: FictionalCatalog,
    kub_file: Path,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before_documents = _document_count(db_session)
    before_sections = db_session.scalar(text("SELECT count(*) FROM document_sections"))

    def fail(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated failure after the document was flushed")

    monkeypatch.setattr(service.documents, "add_audit_event", fail)
    with pytest.raises(RuntimeError), db_session.begin_nested():
        service.import_document(_request(kub_file))

    assert _document_count(db_session) == before_documents
    assert db_session.scalar(text("SELECT count(*) FROM document_sections")) == before_sections
