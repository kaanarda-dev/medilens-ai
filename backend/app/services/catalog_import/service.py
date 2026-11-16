"""Catalogue import workflow: stage → review → approve → publish.

Lifecycle of a batch::

    import ─▶ staged ─▶ [reject records] ─▶ approve ─▶ approved ─▶ publish ─▶ published
                 └──────────── reject batch ◀──────────────┘           (catalogue changed
                                (rejected, terminal; history kept)       transactionally)

Rules:
- Importing only stages data; nothing is ever published automatically.
- Staging requires a valid manifest whose filename and SHA-256 match the data file and a
  file in which every record is valid. Re-importing the same batch (same id, same files)
  changes nothing; reusing a batch id for different data is refused.
- Approval is explicit and records three separate decisions: source authenticity, usage
  authorization (batch level) and product matching (per record). It is refused while
  manifest-level publication blockers exist (e.g. usage not authorized), while any pending
  record has a blocking issue (conflict / ambiguity / missing GTIN evidence — such records
  must be rejected) and, for records that change existing products, without
  ``accept_changes``.
- Publication is a separate operation. It re-checks every approved record against the
  current catalogue and refuses if anything differs from what was reviewed, then applies
  all changes inside one savepoint: either every approved record is published or none.
- Every action writes an audit event. Staged data is never deleted.

Services never commit; the caller (CLI) owns the transaction. Actor identities are
supplied on the command line and are not authenticated.
"""

import hashlib
import logging
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    CatalogAuditAction,
    CatalogAuditEvent,
    CatalogImportBatch,
    CatalogImportRecord,
    IdentifierType,
    ImportBatchStatus,
    Medication,
    MedicationProduct,
    ProductActiveIngredient,
    ProductIdentifier,
    ProductStatus,
    RecordMatchStatus,
    RecordPublishResult,
    RecordReviewStatus,
)
from app.schemas.medications import (
    ActiveIngredientCreate,
    MedicationCreate,
    MedicationProductCreate,
    ProductIngredientCreate,
)
from app.services.catalog_import.errors import (
    BatchNotFoundError,
    CatalogWorkflowError,
    ManifestError,
)
from app.services.catalog_import.manifest import (
    MAX_MANIFEST_BYTES,
    ImportManifest,
    parse_manifest,
    publication_blockers,
)
from app.services.catalog_import.matching import (
    CatalogMatcher,
    RecordAnalysis,
    record_input_from_row,
)
from app.services.catalog_import.parsing import (
    LoadedFile,
    ParsedRecord,
    RecordInput,
    ingredients_payload,
    load_file,
    load_manifest_bytes,
    parse_records,
)
from app.services.ingestion.service import _require_actor, _system_user
from app.services.medications.normalization import normalize_name
from app.services.medications.repository import MedicationRepository

logger = logging.getLogger(__name__)

MAX_REASON_LENGTH = 2000
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass(frozen=True)
class CatalogLimits:
    max_bytes: int
    max_records: int
    import_root: Path | None = None
    allow_fictional_publication: bool = False


@dataclass(frozen=True)
class SourceBundle:
    manifest: ImportManifest
    manifest_sha256: str
    loaded: LoadedFile
    records: list[ParsedRecord]


@dataclass(frozen=True)
class ValidationReport:
    manifest: ImportManifest
    loaded: LoadedFile
    analyses: list[tuple[ParsedRecord, RecordAnalysis]]
    publication_blockers: list[dict[str, str]]
    existing_batch: CatalogImportBatch | None


@dataclass(frozen=True)
class ImportOutcome:
    batch: CatalogImportBatch
    created: bool


@dataclass(frozen=True)
class BatchPreview:
    batch: CatalogImportBatch
    records: list[CatalogImportRecord]
    events: list[CatalogAuditEvent]
    publication_blockers: list[dict[str, str]]


@dataclass(frozen=True)
class PublishSummary:
    batch: CatalogImportBatch
    counts: dict[str, int]


def _require_reason(reason: str | None) -> str:
    cleaned = (reason or "").strip()
    if not cleaned:
        raise CatalogWorkflowError("A reason is required.", code="reason_required")
    if len(cleaned) > MAX_REASON_LENGTH or _CONTROL_CHARS.search(cleaned):
        raise CatalogWorkflowError("The reason is too long or invalid.", code="reason_required")
    return cleaned


def stored_analysis(record: CatalogImportRecord) -> RecordAnalysis:
    return RecordAnalysis(
        match_status=record.match_status,
        matched_medication_id=record.matched_medication_id,
        matched_product_id=record.matched_product_id,
        issues=list(record.issues),
        diff=dict(record.diff),
    )


class CatalogImportService:
    def __init__(self, session: Session, limits: CatalogLimits) -> None:
        self.session = session
        self.limits = limits
        self.medications = MedicationRepository(session)

    # --- Loading and validation ------------------------------------------------------------

    def _load(self, data_path: Path, manifest_path: Path) -> SourceBundle:
        manifest_bytes = load_manifest_bytes(
            manifest_path, import_root=self.limits.import_root, max_bytes=MAX_MANIFEST_BYTES
        )
        manifest = parse_manifest(manifest_bytes)
        loaded = load_file(
            data_path, max_bytes=self.limits.max_bytes, import_root=self.limits.import_root
        )
        if loaded.filename != manifest.source.original_filename:
            raise ManifestError(
                "The data file name does not match source.original_filename in the manifest.",
                code="manifest_mismatch",
            )
        if loaded.sha256 != manifest.source.sha256:
            raise ManifestError(
                "The SHA-256 checksum of the data file does not match the manifest.",
                code="checksum_mismatch",
            )
        records = parse_records(loaded, max_records=self.limits.max_records)
        return SourceBundle(
            manifest=manifest,
            manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
            loaded=loaded,
            records=records,
        )

    def _manifest_blockers(self, manifest: ImportManifest) -> list[dict[str, str]]:
        return publication_blockers(
            source_type=manifest.source.type,
            authorization_status=manifest.authorization.status,
            authorization_reference=manifest.authorization.reference,
            allow_fictional_publication=self.limits.allow_fictional_publication,
        )

    def batch_blockers(self, batch: CatalogImportBatch) -> list[dict[str, str]]:
        return publication_blockers(
            source_type=batch.source_type,
            authorization_status=batch.authorization_status,
            authorization_reference=batch.authorization_reference,
            allow_fictional_publication=self.limits.allow_fictional_publication,
        )

    def validate(self, data_path: Path, manifest_path: Path) -> ValidationReport:
        """Full analysis without writing anything."""
        bundle = self._load(data_path, manifest_path)
        analyses = CatalogMatcher(self.session, bundle.manifest.source.organization).analyze(
            bundle.records
        )
        return ValidationReport(
            manifest=bundle.manifest,
            loaded=bundle.loaded,
            analyses=[(item, analyses[item.row_number]) for item in bundle.records],
            publication_blockers=self._manifest_blockers(bundle.manifest),
            existing_batch=self._find(bundle.manifest.batch_id),
        )

    # --- Staging ---------------------------------------------------------------------------

    def import_batch(self, data_path: Path, manifest_path: Path, actor: str) -> ImportOutcome:
        actor = _require_actor(actor)
        bundle = self._load(data_path, manifest_path)
        manifest, loaded = bundle.manifest, bundle.loaded

        existing = self._find(manifest.batch_id)
        if existing is not None:
            if (
                existing.file_sha256 == loaded.sha256
                and existing.manifest_sha256 == bundle.manifest_sha256
            ):
                self._audit(existing, CatalogAuditAction.REIMPORT_IGNORED, actor, {})
                return ImportOutcome(existing, created=False)
            raise CatalogWorkflowError(
                f"Batch id {manifest.batch_id!r} is already used for different data; "
                "choose a new batch_id.",
                code="batch_reference_conflict",
            )
        duplicate = self.session.scalars(
            select(CatalogImportBatch).where(
                CatalogImportBatch.file_sha256 == loaded.sha256,
                CatalogImportBatch.status.in_(
                    [ImportBatchStatus.STAGED, ImportBatchStatus.APPROVED]
                ),
            )
        ).first()
        if duplicate is not None:
            raise CatalogWorkflowError(
                f"The same data file is already pending review as batch "
                f"{duplicate.batch_reference!r}.",
                code="duplicate_source_file",
            )

        analyses = CatalogMatcher(self.session, manifest.source.organization).analyze(
            bundle.records
        )
        source = manifest.source
        batch = CatalogImportBatch(
            batch_reference=manifest.batch_id,
            status=ImportBatchStatus.STAGED,
            source_organization=source.organization,
            source_title=source.title,
            source_url=source.url,
            source_publication_date=source.publication_date,
            source_type=source.type,
            acquired_on=source.acquired_on,
            authorization_status=manifest.authorization.status,
            authorization_reference=manifest.authorization.reference,
            original_filename=loaded.filename,
            file_format=loaded.file_format,
            file_sha256=loaded.sha256,
            manifest_sha256=bundle.manifest_sha256,
            operator=manifest.operator,
            imported_by=actor,
            notes=manifest.notes,
            record_count=len(bundle.records),
        )
        self.session.add(batch)
        self.session.flush()
        for item in bundle.records:
            self.session.add(self._staged_record(batch, item, analyses[item.row_number]))
        self.session.flush()

        summary = Counter(analysis.match_status.value for analysis in analyses.values())
        self._audit(
            batch,
            CatalogAuditAction.STAGED,
            actor,
            {
                "system_user": _system_user(),
                "record_count": len(bundle.records),
                "match_summary": dict(sorted(summary.items())),
                "file_sha256": loaded.sha256,
                "manifest_sha256": bundle.manifest_sha256,
                "publication_blockers": [b["code"] for b in self._manifest_blockers(manifest)],
            },
        )
        logger.info(
            "Catalogue batch staged",
            extra={"batch_reference": batch.batch_reference, "records": len(bundle.records)},
        )
        self.session.refresh(batch)
        return ImportOutcome(batch, created=True)

    @staticmethod
    def _staged_record(
        batch: CatalogImportBatch, item: ParsedRecord, analysis: RecordAnalysis
    ) -> CatalogImportRecord:
        record = item.record
        return CatalogImportRecord(
            batch_id=batch.id,
            row_number=item.row_number,
            brand_name=record.brand_name,
            normalized_brand_name=record.normalized_brand_name,
            manufacturer=record.manufacturer,
            strength=record.strength,
            pharmaceutical_form=record.pharmaceutical_form,
            package_description=record.package_description,
            marketing_status=record.marketing_status,
            active_ingredients=ingredients_payload(record),
            gtin=record.gtin,
            gtin_evidence=record.gtin_evidence,
            source_product_reference=record.source_product_reference,
            source_document_reference=record.source_document_reference,
            record_sha256=item.sha256,
            match_status=analysis.match_status,
            matched_medication_id=analysis.matched_medication_id,
            matched_product_id=analysis.matched_product_id,
            issues=analysis.issues,
            diff=analysis.diff,
            review_status=RecordReviewStatus.PENDING,
        )

    # --- Reading ---------------------------------------------------------------------------

    def _find(self, reference: str) -> CatalogImportBatch | None:
        return self.session.scalars(
            select(CatalogImportBatch).where(CatalogImportBatch.batch_reference == reference)
        ).one_or_none()

    def _get(self, reference: str, *, for_update: bool = False) -> CatalogImportBatch:
        statement = select(CatalogImportBatch).options(selectinload(CatalogImportBatch.records))
        try:
            batch_id = uuid.UUID(reference)
        except ValueError:
            statement = statement.where(CatalogImportBatch.batch_reference == reference)
        else:
            statement = statement.where(CatalogImportBatch.id == batch_id)
        if for_update:
            statement = statement.with_for_update(of=CatalogImportBatch)
        batch = self.session.scalars(statement).one_or_none()
        if batch is None:
            raise BatchNotFoundError("Import batch not found.")
        return batch

    def list_batches(
        self, *, status: ImportBatchStatus | None = None, limit: int = 50
    ) -> list[CatalogImportBatch]:
        statement = select(CatalogImportBatch).order_by(
            CatalogImportBatch.created_at.desc(), CatalogImportBatch.batch_reference
        )
        if status is not None:
            statement = statement.where(CatalogImportBatch.status == status)
        return list(self.session.scalars(statement.limit(limit)))

    def preview(self, reference: str) -> BatchPreview:
        batch = self._get(reference)
        events = list(
            self.session.scalars(
                select(CatalogAuditEvent)
                .where(CatalogAuditEvent.batch_id == batch.id)
                .order_by(CatalogAuditEvent.id)
            )
        )
        return BatchPreview(batch, list(batch.records), events, self.batch_blockers(batch))

    def records_for_product(self, product_id: uuid.UUID) -> list[CatalogImportRecord]:
        """Source evidence history of a catalogue product (all batches that touched it)."""
        statement = (
            select(CatalogImportRecord)
            .where(CatalogImportRecord.published_product_id == product_id)
            .order_by(CatalogImportRecord.created_at)
        )
        return list(self.session.scalars(statement))

    # --- Review ----------------------------------------------------------------------------

    def reject_records(
        self, reference: str, rows: list[int], actor: str, reason: str
    ) -> list[CatalogImportRecord]:
        actor, reason = _require_actor(actor), _require_reason(reason)
        batch = self._get(reference, for_update=True)
        if batch.status is not ImportBatchStatus.STAGED:
            raise CatalogWorkflowError(
                "Records can only be rejected while the batch is staged; reject the whole "
                "batch instead.",
            )
        by_row = {record.row_number: record for record in batch.records}
        missing = sorted(set(rows) - set(by_row))
        if missing:
            raise CatalogWorkflowError(f"Unknown record row(s): {missing}.", code="not_found")
        now = datetime.now(UTC)
        rejected = []
        for row in sorted(set(rows)):
            record = by_row[row]
            if record.review_status is not RecordReviewStatus.PENDING:
                raise CatalogWorkflowError(f"Record {row} has already been reviewed.")
            record.review_status = RecordReviewStatus.REJECTED
            record.reviewed_by, record.reviewed_at, record.review_note = actor, now, reason
            rejected.append(record)
        self.session.flush()
        for record in rejected:
            self._audit(
                batch,
                CatalogAuditAction.RECORD_REJECTED,
                actor,
                {
                    "row": record.row_number,
                    "reason": reason,
                    "match_status": record.match_status.value,
                    "issue_codes": [issue["code"] for issue in record.issues],
                },
                record=record,
            )
        return rejected

    def reject_batch(self, reference: str, actor: str, reason: str) -> CatalogImportBatch:
        actor, reason = _require_actor(actor), _require_reason(reason)
        batch = self._get(reference, for_update=True)
        if batch.status not in (ImportBatchStatus.STAGED, ImportBatchStatus.APPROVED):
            raise CatalogWorkflowError(
                f"A {batch.status.value} batch cannot be rejected. Published data is corrected "
                "through a new reviewed batch (see the compensating procedure in the docs).",
            )
        previous = batch.status
        batch.status = ImportBatchStatus.REJECTED
        batch.rejected_by, batch.rejected_at, batch.rejection_reason = (
            actor,
            datetime.now(UTC),
            reason,
        )
        self.session.flush()
        self._audit(
            batch,
            CatalogAuditAction.BATCH_REJECTED,
            actor,
            {"reason": reason, "previous_status": previous.value},
        )
        return batch

    def approve(
        self,
        reference: str,
        actor: str,
        *,
        source_authenticity_confirmed: bool,
        usage_authorization_confirmed: bool,
        accept_changes: bool = False,
        note: str | None = None,
    ) -> CatalogImportBatch:
        actor = _require_actor(actor)
        note = _require_reason(note) if note else None
        batch = self._get(reference, for_update=True)
        if batch.status is not ImportBatchStatus.STAGED:
            raise CatalogWorkflowError(
                f"Only staged batches can be approved (status: {batch.status.value})."
            )
        if not (source_authenticity_confirmed and usage_authorization_confirmed):
            raise CatalogWorkflowError(
                "Approval requires two explicit decisions: the source is authentic "
                "(--confirm-source-authenticity) and its reuse is authorized "
                "(--confirm-usage-authorization).",
                code="decision_required",
            )
        blockers = self.batch_blockers(batch)
        if blockers:
            raise CatalogWorkflowError(
                " ".join(blocker["message"] for blocker in blockers), code=blockers[0]["code"]
            )
        pending = [r for r in batch.records if r.review_status is RecordReviewStatus.PENDING]
        unresolved = [r.row_number for r in pending if r.blocking_issues]
        if unresolved:
            raise CatalogWorkflowError(
                f"Record(s) {unresolved} have blocking issues (conflict, ambiguity or missing "
                "GTIN evidence). Reject them with 'catalog reject --record N' or fix the source "
                "and import a new batch.",
                code="unresolved_records",
            )
        changed = [r.row_number for r in pending if r.match_status is RecordMatchStatus.CHANGED]
        if changed and not accept_changes:
            raise CatalogWorkflowError(
                f"Record(s) {changed} change existing catalogue products. Review "
                "'catalog diff' and re-run with --accept-changes.",
                code="changes_not_accepted",
            )
        if not pending:
            raise CatalogWorkflowError("No pending records to approve.", code="nothing_to_approve")

        now = datetime.now(UTC)
        batch.source_authenticity_confirmed_by = actor
        batch.source_authenticity_confirmed_at = now
        batch.usage_authorization_confirmed_by = actor
        batch.usage_authorization_confirmed_at = now
        for record in pending:
            record.review_status = RecordReviewStatus.APPROVED
            record.reviewed_by, record.reviewed_at, record.review_note = actor, now, note
        batch.status = ImportBatchStatus.APPROVED
        batch.approved_by, batch.approved_at = actor, now
        self.session.flush()

        self._audit(batch, CatalogAuditAction.SOURCE_AUTHENTICITY_CONFIRMED, actor, {})
        self._audit(
            batch,
            CatalogAuditAction.USAGE_AUTHORIZATION_CONFIRMED,
            actor,
            {
                "authorization_status": batch.authorization_status.value,
                "authorization_reference": batch.authorization_reference,
            },
        )
        for record in pending:
            self._audit(
                batch,
                CatalogAuditAction.RECORD_APPROVED,
                actor,
                {
                    "row": record.row_number,
                    "match_status": record.match_status.value,
                    "changed_fields": sorted(record.diff),
                    "record_sha256": record.record_sha256,
                },
                record=record,
            )
        self._audit(
            batch,
            CatalogAuditAction.BATCH_APPROVED,
            actor,
            {
                "approved_records": len(pending),
                "accept_changes": accept_changes,
                "note": note,
            },
        )
        return batch

    # --- Publication -----------------------------------------------------------------------

    def publish(self, reference: str, actor: str) -> PublishSummary:
        actor = _require_actor(actor)
        batch = self._get(reference, for_update=True)
        if batch.status is not ImportBatchStatus.APPROVED:
            raise CatalogWorkflowError(
                f"Only approved batches can be published (status: {batch.status.value}); "
                "run 'catalog approve' first.",
                code="approval_required"
                if batch.status is ImportBatchStatus.STAGED
                else "invalid_state",
            )
        blockers = self.batch_blockers(batch)
        if blockers:
            raise CatalogWorkflowError(
                " ".join(blocker["message"] for blocker in blockers), code=blockers[0]["code"]
            )
        approved = [r for r in batch.records if r.review_status is RecordReviewStatus.APPROVED]

        # Re-check against the catalogue as it is now; it may have changed since review.
        inputs = {r.row_number: record_input_from_row(r) for r in approved}
        parsed = [
            ParsedRecord(r.row_number, inputs[r.row_number], r.record_sha256) for r in approved
        ]
        current = CatalogMatcher(self.session, batch.source_organization).analyze(
            parsed, exclude_batch_id=batch.id
        )
        outdated = [
            r.row_number
            for r in approved
            if current[r.row_number].fingerprint() != stored_analysis(r).fingerprint()
        ]
        if outdated:
            raise CatalogWorkflowError(
                f"The catalogue changed since record(s) {outdated} were reviewed. Reject this "
                "batch and import the source again for a fresh review.",
                code="review_outdated",
            )

        try:
            with self.session.begin_nested():
                counts = self._apply(approved, inputs, current)
        except IntegrityError as exc:
            logger.warning(
                "Catalogue publication failed",
                extra={"batch_reference": batch.batch_reference, "error": type(exc).__name__},
            )
            raise CatalogWorkflowError(
                "Publication failed on a database constraint; no catalogue changes were made.",
                code="publish_failed",
            ) from exc

        batch.status = ImportBatchStatus.PUBLISHED
        batch.published_by, batch.published_at = actor, datetime.now(UTC)
        self.session.flush()
        self._audit(
            batch,
            CatalogAuditAction.PUBLISHED,
            actor,
            {
                "system_user": _system_user(),
                "counts": counts,
                "rejected_records": sum(
                    r.review_status is RecordReviewStatus.REJECTED for r in batch.records
                ),
            },
        )
        logger.info(
            "Catalogue batch published",
            extra={"batch_reference": batch.batch_reference, **counts},
        )
        return PublishSummary(batch, counts)

    def _apply(
        self,
        approved: list[CatalogImportRecord],
        inputs: dict[int, RecordInput],
        analyses: dict[int, RecordAnalysis],
    ) -> dict[str, int]:
        new_medications: dict[tuple[str, str], Medication] = {}
        counts = Counter({result.value: 0 for result in RecordPublishResult})
        for row in approved:
            record = inputs[row.row_number]
            analysis = analyses[row.row_number]
            status = analysis.match_status
            if status in (RecordMatchStatus.NEW_MEDICATION, RecordMatchStatus.NEW_PRODUCT):
                medication_id = analysis.matched_medication_id
                if medication_id is None:
                    key = (record.normalized_brand_name, normalize_name(record.manufacturer or ""))
                    if key not in new_medications:
                        new_medications[key] = self.medications.create_medication(
                            MedicationCreate(
                                brand_name=record.brand_name, manufacturer=record.manufacturer
                            )
                        )
                    medication_id = new_medications[key].id
                product = self.medications.create_product(
                    medication_id,
                    MedicationProductCreate(
                        strength=record.strength,
                        pharmaceutical_form=record.pharmaceutical_form,
                        package_description=record.package_description,
                        status=record.marketing_status or ProductStatus.ACTIVE,
                        active_ingredients=self._ingredient_links(record),
                    ),
                )
                if record.gtin:
                    self._add_gtin(product, row, record)
                result = RecordPublishResult.CREATED
                product_id = product.id
            elif status is RecordMatchStatus.CHANGED:
                assert analysis.matched_product_id is not None
                product_id = analysis.matched_product_id
                existing = self.medications.get_product(product_id)
                assert existing is not None
                if "active_ingredients" in analysis.diff:
                    existing.active_ingredients.clear()
                    self.session.flush()  # remove old links before inserting the new set
                    existing.active_ingredients.extend(
                        self._link(product_id, item) for item in self._ingredient_links(record)
                    )
                if "marketing_status" in analysis.diff and record.marketing_status:
                    existing.status = record.marketing_status
                if "gtin" in analysis.diff:
                    self._add_gtin(existing, row, record)
                self.session.flush()
                result = RecordPublishResult.UPDATED
            elif status is RecordMatchStatus.IDENTICAL:
                assert analysis.matched_product_id is not None
                product_id = analysis.matched_product_id
                result = RecordPublishResult.UNCHANGED
            else:  # pragma: no cover - approval refuses blocking records
                raise CatalogWorkflowError(f"Record {row.row_number} cannot be published.")
            row.publish_result = result
            row.published_product_id = product_id
            counts[result.value] += 1
        self.session.flush()
        return dict(counts)

    def _ingredient_links(self, record: RecordInput) -> list[ProductIngredientCreate]:
        links = []
        for item in record.active_ingredients:
            ingredient = self.medications.get_active_ingredient_by_name(item.name)
            if ingredient is None:
                ingredient = self.medications.create_active_ingredient(
                    ActiveIngredientCreate(name=item.name)
                )
            links.append(
                ProductIngredientCreate(
                    active_ingredient_id=ingredient.id,
                    amount=item.amount,
                    unit=item.unit,
                    concentration_basis=item.concentration_basis,
                )
            )
        return links

    @staticmethod
    def _link(product_id: uuid.UUID, item: ProductIngredientCreate) -> ProductActiveIngredient:
        return ProductActiveIngredient(
            product_id=product_id,
            active_ingredient_id=item.active_ingredient_id,
            amount=item.amount,
            unit=item.unit,
            concentration_basis=item.concentration_basis,
        )

    def _add_gtin(
        self, product: MedicationProduct, row: CatalogImportRecord, record: RecordInput
    ) -> None:
        assert record.gtin and record.gtin_evidence  # guaranteed by matching + approval
        # Appended through the relationship so the in-session product reflects it as well.
        product.identifiers.append(
            ProductIdentifier(
                identifier_type=IdentifierType.GTIN,
                identifier_value=record.gtin,
                source_record_id=row.id,
                evidence_reference=record.gtin_evidence,
            )
        )
        self.session.flush()

    # --- Audit -----------------------------------------------------------------------------

    def _audit(
        self,
        batch: CatalogImportBatch,
        action: CatalogAuditAction,
        actor: str,
        details: dict[str, Any],
        *,
        record: CatalogImportRecord | None = None,
    ) -> CatalogAuditEvent:
        event = CatalogAuditEvent(
            batch_id=batch.id,
            record_id=record.id if record else None,
            action=action,
            actor=actor,
            details=details,
        )
        self.session.add(event)
        self.session.flush()
        return event
