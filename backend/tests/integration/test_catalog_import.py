"""PostgreSQL integration tests for the catalogue onboarding workflow (service level).

Every record is fictional (tests/fixtures/catalog_files.py); each test runs in a rolled-back
transaction on an isolated, migrated test database.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    CatalogAuditAction,
    CatalogAuditEvent,
    CatalogImportBatch,
    CatalogImportRecord,
    ImportBatchStatus,
    Medication,
    MedicationProduct,
    ProductIdentifier,
    RecordMatchStatus,
    RecordPublishResult,
    RecordReviewStatus,
)
from app.services.catalog_import.errors import (
    CatalogWorkflowError,
    ManifestError,
    RecordValidationError,
)
from app.services.catalog_import.service import CatalogImportService, CatalogLimits
from app.services.medications.repository import MedicationRepository
from tests.fixtures.catalog_files import (
    DEMO_CSV,
    DEMO_MANIFEST,
    MAKER,
    BatchFiles,
    fictional_gtin,
    record,
    write_batch,
)
from tests.fixtures.fictional_catalog import (
    FICTIONAL_GTIN_13,
    FICTIONAL_MANUFACTURER,
    FictionalCatalog,
    seed_fictional_catalog,
)

ACTOR = "Test İnceleyici (kurgusal)"


def _service(session: Session, *, allow_fictional: bool = True) -> CatalogImportService:
    return CatalogImportService(
        session,
        CatalogLimits(
            max_bytes=1024 * 1024, max_records=100, allow_fictional_publication=allow_fictional
        ),
    )


@pytest.fixture
def service(db_session: Session) -> CatalogImportService:
    return _service(db_session)


@pytest.fixture
def catalog(db_session: Session) -> FictionalCatalog:
    return seed_fictional_catalog(db_session)


@pytest.fixture
def batch_files(tmp_path: Path) -> Callable[..., BatchFiles]:
    counter = iter(range(1, 1000))

    def _make(records: list[dict], **options) -> BatchFiles:
        options.setdefault("batch_id", f"TEST-BATCH-{next(counter):03d}")
        return write_batch(tmp_path, records, **options)

    return _make


def _stage(service: CatalogImportService, files: BatchFiles) -> CatalogImportBatch:
    return service.import_batch(files.data, files.manifest, ACTOR).batch


def _approve(service: CatalogImportService, reference: str, **options) -> CatalogImportBatch:
    return service.approve(
        reference,
        ACTOR,
        source_authenticity_confirmed=True,
        usage_authorization_confirmed=True,
        **options,
    )


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def _gtin(serial: int) -> dict:
    return {"gtin": fictional_gtin(serial), "gtin_evidence": f"Kurgusal liste satır {serial}"}


# --- Staging ---------------------------------------------------------------------------------


def test_demo_package_stages_without_touching_the_catalogue(
    service: CatalogImportService, db_session: Session
) -> None:
    before = (_count(db_session, Medication), _count(db_session, MedicationProduct))
    outcome = service.import_batch(DEMO_CSV, DEMO_MANIFEST, ACTOR)
    batch = outcome.batch
    assert outcome.created
    assert batch.status is ImportBatchStatus.STAGED
    assert batch.batch_reference == "FICTIONAL-DEMO-001"
    assert batch.is_fictional and batch.record_count == 4
    assert [r.match_status for r in batch.records] == [RecordMatchStatus.NEW_MEDICATION] * 4
    assert all(r.review_status is RecordReviewStatus.PENDING for r in batch.records)
    # Staging never changes the public catalogue.
    assert (_count(db_session, Medication), _count(db_session, MedicationProduct)) == before
    events = db_session.scalars(select(CatalogAuditEvent)).all()
    assert [e.action for e in events] == [CatalogAuditAction.STAGED]
    assert events[0].details["match_summary"] == {"new_medication": 4}


def test_checksum_and_filename_must_match_manifest(
    service: CatalogImportService, batch_files, tmp_path: Path
) -> None:
    files = batch_files([record()])
    files.data.write_bytes(files.data.read_bytes() + b"\n")
    with pytest.raises(ManifestError) as exc_info:
        service.validate(files.data, files.manifest)
    assert exc_info.value.code == "checksum_mismatch"

    renamed = tmp_path / "renamed.csv"
    other = batch_files([record()])
    renamed.write_bytes(other.data.read_bytes())
    with pytest.raises(ManifestError) as exc_info:
        service.validate(renamed, other.manifest)
    assert exc_info.value.code == "manifest_mismatch"


def test_invalid_records_refuse_staging(
    service: CatalogImportService, batch_files, db_session: Session
) -> None:
    files = batch_files([record(), record("Kurgu2", gtin="2000001000015")])
    with pytest.raises(RecordValidationError) as exc_info:
        service.import_batch(files.data, files.manifest, ACTOR)
    assert [(e.row, e.field) for e in exc_info.value.errors] == [(2, "gtin")]
    assert _count(db_session, CatalogImportBatch) == 0


def test_missing_authorization_allows_staging_but_blocks_approval(
    db_session: Session, batch_files
) -> None:
    service = _service(db_session)
    files = batch_files(
        [record()],
        source_type="licensed_dataset",
        authorization_status="pending",
        authorization_reference=None,
    )
    batch = _stage(service, files)
    assert batch.status is ImportBatchStatus.STAGED
    assert [b["code"] for b in service.batch_blockers(batch)] == ["usage_not_authorized"]
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _approve(service, batch.batch_reference)
    assert exc_info.value.code == "usage_not_authorized"

    no_reference = batch_files(
        [record("Kurgu2")],
        source_type="licensed_dataset",
        authorization_status="authorized",
        authorization_reference=None,
    )
    batch2 = _stage(service, no_reference)
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _approve(service, batch2.batch_reference)
    assert exc_info.value.code == "authorization_reference_missing"


def test_fictional_data_cannot_be_published_unless_explicitly_allowed(
    db_session: Session, batch_files
) -> None:
    service = _service(db_session, allow_fictional=False)
    batch = _stage(service, batch_files([record()]))
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _approve(service, batch.batch_reference)
    assert exc_info.value.code == "fictional_publication_disabled"


# --- Matching ----------------------------------------------------------------------------------


def test_conservative_matching_against_the_catalogue(
    service: CatalogImportService, catalog: FictionalCatalog, batch_files
) -> None:
    kurgulin = {
        "manufacturer": FICTIONAL_MANUFACTURER,
        "pharmaceutical_form": "film kaplı tablet",
        "package_description": "20 film kaplı tablet",
    }
    fiktivol = lambda amount: [  # noqa: E731
        {
            "name": "Fiktivol",
            "amount": amount,
            "unit": "mg",
            "concentration_basis": "1 film kaplı tablet",
        }
    ]
    records = [
        # 1 identical to the existing 500 mg product (absent GTIN = "not supplied", no change)
        record("Kurgulin", "500 mg", **kurgulin, active_ingredients=fiktivol("500")),
        # 2 changed: existing 250 mg product with a different structured amount
        record("Kurgulin", "250 mg", **kurgulin, active_ingredients=fiktivol("255")),
        # 3 new variant of an existing medication
        record("Kurgulin", "1000 mg", **kurgulin, active_ingredients=fiktivol("1000")),
        # 4 brand exists, but with another manufacturer → ambiguous
        record("KURGULİN", "750 mg", manufacturer="Başka Üretici (kurgusal)"),
        # 5 GTIN already assigned to another product → conflict
        record("Yenikurgu", "1 mg", gtin=FICTIONAL_GTIN_13, gtin_evidence="Kurgusal kanıt"),
        # 6 variant text differs from the syrup only in case/spacing → ambiguous
        record(
            "Kurgulin",
            "125 MG/5  ML",
            manufacturer=FICTIONAL_MANUFACTURER,
            pharmaceutical_form="şurup",
            package_description="100 ml şişe",
        ),
        # 7 GTIN without evidence → invalid
        record("Kanıtsız", "1 mg", gtin=fictional_gtin(7)),
    ]
    batch = _stage(service, batch_files(records))
    statuses = {r.row_number: r.match_status for r in batch.records}
    codes = {r.row_number: {i["code"] for i in r.issues} for r in batch.records}

    assert statuses[1] is RecordMatchStatus.IDENTICAL
    assert statuses[2] is RecordMatchStatus.CHANGED
    assert batch.records[1].diff["active_ingredients"]["current"][0]["amount"] == "250"
    assert batch.records[1].diff["active_ingredients"]["incoming"][0]["amount"] == "255"
    assert statuses[3] is RecordMatchStatus.NEW_PRODUCT
    assert batch.records[2].matched_medication_id == catalog.kurgulin.id
    assert statuses[4] is RecordMatchStatus.AMBIGUOUS and "manufacturer_mismatch" in codes[4]
    assert statuses[5] is RecordMatchStatus.CONFLICT
    assert "gtin_assigned_to_other_product" in codes[5]
    assert statuses[6] is RecordMatchStatus.AMBIGUOUS and "variant_text_differs" in codes[6]
    assert statuses[7] is RecordMatchStatus.INVALID and "gtin_evidence_missing" in codes[7]


def test_product_with_existing_gtin_is_not_given_a_second_one(
    service: CatalogImportService, catalog: FictionalCatalog, batch_files
) -> None:
    files = batch_files(
        [
            record(
                "Kurgulin",
                "500 mg",
                manufacturer=FICTIONAL_MANUFACTURER,
                pharmaceutical_form="film kaplı tablet",
                package_description="20 film kaplı tablet",
                active_ingredients=[],
                **_gtin(9),
            ),
        ]
    )
    item = _stage(service, files).records[0]
    assert item.match_status is RecordMatchStatus.AMBIGUOUS
    assert {i["code"] for i in item.issues} >= {"product_has_different_gtin"}


def test_duplicates_inside_one_batch_are_conflicts(
    service: CatalogImportService, batch_files
) -> None:
    records = [
        record("Çiftkurgu", "1 mg", **_gtin(10), source_product_reference="REF-1"),
        record("Çiftkurgu", "1 mg", source_product_reference="REF-1"),
    ]
    batch = _stage(service, batch_files(records))
    codes = [{i["code"] for i in r.issues} for r in batch.records]
    assert all(r.match_status is RecordMatchStatus.CONFLICT for r in batch.records)
    assert {"duplicate_in_batch", "duplicate_source_reference_in_batch"} <= codes[0]


def test_duplicate_gtin_in_one_file_refuses_staging(
    service: CatalogImportService, batch_files, db_session: Session
) -> None:
    files = batch_files(
        [
            record("Birincikurgu", "1 mg", **_gtin(14)),
            record("İkincikurgu", "2 mg", **_gtin(14)),
        ]
    )
    with pytest.raises(RecordValidationError) as exc_info:
        _stage(service, files)
    assert [(e.row, e.field) for e in exc_info.value.errors] == [(2, "gtin")]
    assert "row 1" in exc_info.value.errors[0].message
    assert _count(db_session, CatalogImportBatch) == 0


def test_multi_ingredient_record_creates_all_links(
    service: CatalogImportService, db_session: Session
) -> None:
    batch = service.import_batch(DEMO_CSV, DEMO_MANIFEST, ACTOR).batch
    _approve(service, batch.batch_reference)
    service.publish(batch.batch_reference, ACTOR)
    combination = next(r for r in batch.records if r.brand_name == "Şimdikombin")
    product = MedicationRepository(db_session).get_product(combination.published_product_id)
    assert product is not None and product.strength == "250 mg + 125 mg"
    assert sorted(
        (link.active_ingredient.name, format(link.amount.normalize(), "f"))
        for link in product.active_ingredients
    ) == [("Demovit", "125"), ("Kurgamid", "250")]
    assert product.identifiers == []  # no GTIN in the source → none invented


# --- Review and approval -------------------------------------------------------------------------


def test_approval_requires_explicit_decisions_and_resolved_records(
    service: CatalogImportService, catalog: FictionalCatalog, batch_files, db_session: Session
) -> None:
    batch = _stage(
        service,
        batch_files(
            [
                record("Yenikurgu", "1 mg"),
                record("Çatışma", "1 mg", gtin=FICTIONAL_GTIN_13, gtin_evidence="kanıt"),
            ]
        ),
    )
    ref = batch.batch_reference
    with pytest.raises(CatalogWorkflowError) as exc_info:
        service.approve(
            ref, ACTOR, source_authenticity_confirmed=True, usage_authorization_confirmed=False
        )
    assert exc_info.value.code == "decision_required"
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _approve(service, ref)
    assert exc_info.value.code == "unresolved_records"

    service.reject_records(ref, [2], ACTOR, "GTIN başka ürüne atanmış; kaynak incelenecek.")
    approved = _approve(service, ref, note="Kurgusal onay")
    assert approved.status is ImportBatchStatus.APPROVED
    assert approved.source_authenticity_confirmed_by == ACTOR
    assert approved.usage_authorization_confirmed_at is not None
    rejected = approved.records[1]
    assert rejected.review_status is RecordReviewStatus.REJECTED
    assert rejected.review_note.startswith("GTIN")
    actions = [
        e.action
        for e in db_session.scalars(
            select(CatalogAuditEvent)
            .where(CatalogAuditEvent.batch_id == batch.id)
            .order_by(CatalogAuditEvent.id)
        )
    ]
    assert actions == [
        CatalogAuditAction.STAGED,
        CatalogAuditAction.RECORD_REJECTED,
        CatalogAuditAction.SOURCE_AUTHENTICITY_CONFIRMED,
        CatalogAuditAction.USAGE_AUTHORIZATION_CONFIRMED,
        CatalogAuditAction.RECORD_APPROVED,
        CatalogAuditAction.BATCH_APPROVED,
    ]


def test_changes_to_existing_products_need_explicit_acceptance(
    service: CatalogImportService, catalog: FictionalCatalog, batch_files, db_session: Session
) -> None:
    batch = _stage(
        service,
        batch_files(
            [
                record(
                    "Kurgulin",
                    "250 mg",
                    manufacturer=FICTIONAL_MANUFACTURER,
                    pharmaceutical_form="film kaplı tablet",
                    package_description="20 film kaplı tablet",
                    marketing_status="suspended",
                    active_ingredients=[
                        {
                            "name": "Fiktivol",
                            "amount": "250",
                            "unit": "mg",
                            "concentration_basis": "1 film kaplı tablet",
                        }
                    ],
                    **_gtin(11),
                ),
            ]
        ),
    )
    assert set(batch.records[0].diff) == {"marketing_status", "gtin"}
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _approve(service, batch.batch_reference)
    assert exc_info.value.code == "changes_not_accepted"
    _approve(service, batch.batch_reference, accept_changes=True)
    service.publish(batch.batch_reference, ACTOR)
    db_session.refresh(catalog.kurgulin_250_tablet)
    assert catalog.kurgulin_250_tablet.status.value == "suspended"
    identifier = db_session.scalars(
        select(ProductIdentifier).where(
            ProductIdentifier.product_id == catalog.kurgulin_250_tablet.id
        )
    ).one()
    assert identifier.identifier_value == "0" + fictional_gtin(11)
    assert identifier.source_record_id == batch.records[0].id
    assert identifier.evidence_reference == "Kurgusal liste satır 11"


def test_unapproved_and_rejected_batches_cannot_be_published(
    service: CatalogImportService, batch_files, db_session: Session
) -> None:
    batch = _stage(service, batch_files([record()]))
    with pytest.raises(CatalogWorkflowError) as exc_info:
        service.publish(batch.batch_reference, ACTOR)
    assert exc_info.value.code == "approval_required"
    service.reject_batch(batch.batch_reference, ACTOR, "Kaynak doğrulanamadı.")
    with pytest.raises(CatalogWorkflowError) as exc_info:
        service.publish(batch.batch_reference, ACTOR)
    assert exc_info.value.code == "invalid_state"
    with pytest.raises(CatalogWorkflowError):
        _approve(service, batch.batch_reference)
    assert batch.status is ImportBatchStatus.REJECTED
    assert _count(db_session, CatalogImportRecord) == 1  # history kept


# --- Publication -------------------------------------------------------------------------------


def test_publish_creates_catalogue_records_with_provenance(
    service: CatalogImportService, db_session: Session
) -> None:
    batch = service.import_batch(DEMO_CSV, DEMO_MANIFEST, ACTOR).batch
    _approve(service, batch.batch_reference)
    summary = service.publish(batch.batch_reference, ACTOR)
    assert summary.counts == {"created": 4, "updated": 0, "unchanged": 0}
    assert batch.status is ImportBatchStatus.PUBLISHED and batch.published_by == ACTOR

    repo = MedicationRepository(db_session)
    pilotamin = repo.find_medications_by_brand_name("pilotamin")
    assert len(pilotamin) == 1 and len(repo.list_products(pilotamin[0].id)) == 2  # one brand
    product = repo.get_product_by_gtin("2000001000014")
    assert product is not None and product.strength == "10 mg"
    identifier = product.identifiers[0]
    assert identifier.evidence_reference.startswith("KURGUSAL-LISTE-2026")
    assert all(r.publish_result is RecordPublishResult.CREATED for r in batch.records)
    assert service.records_for_product(product.id)[0].batch_id == batch.id


def test_reimport_is_idempotent(
    service: CatalogImportService, db_session: Session, batch_files
) -> None:
    first = service.import_batch(DEMO_CSV, DEMO_MANIFEST, ACTOR)
    again = service.import_batch(DEMO_CSV, DEMO_MANIFEST, ACTOR)
    assert first.created and not again.created and again.batch.id == first.batch.id
    assert _count(db_session, CatalogImportBatch) == 1
    assert _count(db_session, CatalogImportRecord) == 4

    _approve(service, "FICTIONAL-DEMO-001")
    service.publish("FICTIONAL-DEMO-001", ACTOR)
    catalogue = (
        _count(db_session, Medication),
        _count(db_session, MedicationProduct),
        _count(db_session, ProductIdentifier),
    )

    # The same data under a new batch id is re-checked: everything is identical, nothing changes.
    copy = batch_files(
        [], batch_id="FICTIONAL-DEMO-002", raw=DEMO_CSV.read_bytes(), name="fictional_products.csv"
    )
    second = _stage(service, copy)
    assert {r.match_status for r in second.records} == {RecordMatchStatus.IDENTICAL}
    _approve(service, second.batch_reference)
    summary = service.publish(second.batch_reference, ACTOR)
    assert summary.counts == {"created": 0, "updated": 0, "unchanged": 4}
    assert (
        _count(db_session, Medication),
        _count(db_session, MedicationProduct),
        _count(db_session, ProductIdentifier),
    ) == catalogue


def test_batch_id_reuse_and_pending_duplicates_are_refused(
    service: CatalogImportService, batch_files
) -> None:
    files = batch_files([record()], batch_id="REUSED-001")
    original = files.data.read_bytes()
    _stage(service, files)
    changed = batch_files([record(strength="6 mg")], batch_id="REUSED-001", name="changed.csv")
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _stage(service, changed)
    assert exc_info.value.code == "batch_reference_conflict"
    duplicate = batch_files([], batch_id="REUSED-002", raw=original)
    with pytest.raises(CatalogWorkflowError) as exc_info:
        _stage(service, duplicate)
    assert exc_info.value.code == "duplicate_source_file"


def test_publication_refuses_when_catalogue_changed_after_review(
    service: CatalogImportService, batch_files, db_session: Session
) -> None:
    batch = _stage(service, batch_files([record("Sonradankurgu", "1 mg", **_gtin(12))]))
    _approve(service, batch.batch_reference)
    # Someone else assigns the same GTIN in the meantime.
    other = _stage(service, batch_files([record("Araydakurgu", "1 mg", **_gtin(12))]))
    _approve(service, other.batch_reference)
    service.publish(other.batch_reference, ACTOR)
    with pytest.raises(CatalogWorkflowError) as exc_info:
        service.publish(batch.batch_reference, ACTOR)
    assert exc_info.value.code == "review_outdated"
    assert batch.status is ImportBatchStatus.APPROVED


def test_failed_publication_writes_nothing(
    service: CatalogImportService, batch_files, db_session: Session, monkeypatch
) -> None:
    batch = _stage(service, batch_files([record("Birkurgu", "1 mg"), record("İkikurgu", "1 mg")]))
    _approve(service, batch.batch_reference)
    before = (_count(db_session, Medication), _count(db_session, MedicationProduct))
    original = MedicationRepository.create_product
    calls = {"n": 0}

    def failing(self, medication_id, data):
        calls["n"] += 1
        if calls["n"] == 2:  # the second product violates a constraint
            return original(self, medication_id, data.model_copy(update={"strength": " "}))
        return original(self, medication_id, data)

    monkeypatch.setattr(MedicationRepository, "create_product", failing)
    with pytest.raises(CatalogWorkflowError) as exc_info:
        service.publish(batch.batch_reference, ACTOR)
    assert exc_info.value.code == "publish_failed"
    assert (_count(db_session, Medication), _count(db_session, MedicationProduct)) == before
    db_session.refresh(batch)
    assert batch.status is ImportBatchStatus.APPROVED
    assert all(r.publish_result is None for r in batch.records)


def test_source_reference_previously_published_elsewhere_is_ambiguous(
    service: CatalogImportService, batch_files
) -> None:
    first = _stage(
        service, batch_files([record("Referanskurgu", "1 mg", source_product_reference="SRC-77")])
    )
    _approve(service, first.batch_reference)
    service.publish(first.batch_reference, ACTOR)
    second = _stage(
        service, batch_files([record("Referanskurgu", "2 mg", source_product_reference="SRC-77")])
    )
    item = second.records[0]
    assert item.match_status is RecordMatchStatus.AMBIGUOUS
    assert "source_reference_points_elsewhere" in {i["code"] for i in item.issues}


# --- Database invariants --------------------------------------------------------------------------


def test_database_enforces_approval_and_evidence_invariants(
    service: CatalogImportService, batch_files, db_session: Session, assert_violates
) -> None:
    batch = _stage(
        service,
        batch_files(
            [record("Kısıtkurgu", "1 mg", **_gtin(13))],
            source_type="licensed_dataset",
            authorization_status="pending",
        ),
    )

    def approve_without_decisions() -> None:
        batch.status = ImportBatchStatus.APPROVED

    assert_violates("ck_catalog_import_batches_approval_complete", approve_without_decisions)
    db_session.refresh(batch)

    def approve_unauthorized() -> None:
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        batch.status = ImportBatchStatus.APPROVED
        batch.approved_by = batch.source_authenticity_confirmed_by = ACTOR
        batch.usage_authorization_confirmed_by = ACTOR
        batch.approved_at = batch.source_authenticity_confirmed_at = now
        batch.usage_authorization_confirmed_at = now

    assert_violates(
        "ck_catalog_import_batches_publication_requires_authorization", approve_unauthorized
    )
    db_session.refresh(batch)
    item = batch.records[0]

    def approve_gtin_without_evidence() -> None:
        from datetime import UTC, datetime

        item.gtin_evidence = None
        item.review_status = RecordReviewStatus.APPROVED
        item.reviewed_by, item.reviewed_at = ACTOR, datetime.now(UTC)

    assert_violates(
        "ck_catalog_import_records_approved_gtin_has_evidence", approve_gtin_without_evidence
    )


def test_manufacturer_is_compared_conservatively(
    service: CatalogImportService, catalog: FictionalCatalog, batch_files
) -> None:
    # Demokombin has no manufacturer in the catalogue; a record naming one is ambiguous.
    item = _stage(
        service, batch_files([record("Demokombin", "200 mg + 50 mg", manufacturer=MAKER)])
    ).records[0]
    assert item.match_status is RecordMatchStatus.AMBIGUOUS
