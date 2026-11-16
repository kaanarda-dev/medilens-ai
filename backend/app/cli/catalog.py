"""``catalog`` command group: controlled medication data onboarding.

    python -m app.cli catalog validate DATA --manifest MANIFEST
    python -m app.cli catalog import DATA --manifest MANIFEST --actor "Ad Soyad"
    python -m app.cli catalog list-batches | preview BATCH | diff BATCH
    python -m app.cli catalog reject BATCH --actor A --reason R [--record N ...]
    python -m app.cli catalog approve BATCH --actor A --confirm-source-authenticity
                                         --confirm-usage-authorization [--accept-changes]
    python -m app.cli catalog publish BATCH --actor A --confirm
    python -m app.cli catalog evidence PRODUCT_ID

BATCH is the batch id from the manifest (or the batch UUID). Approval and publication are
separate commands. Actor values are recorded but NOT authenticated.
"""

import argparse
import json
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, TextIO

from app.models import CatalogImportBatch, CatalogImportRecord, ImportBatchStatus
from app.services.catalog_import.errors import CatalogImportError
from app.services.catalog_import.report import write_report_csv
from app.services.catalog_import.service import CatalogImportService


def _print_json(data: Any, out: TextIO) -> None:
    out.write(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


def _batch_summary(batch: CatalogImportBatch) -> dict[str, Any]:
    return {
        "id": str(batch.id),
        "batch_id": batch.batch_reference,
        "status": batch.status.value,
        "source_type": batch.source_type.value,
        "fictional": batch.is_fictional,
        "source_organization": batch.source_organization,
        "source_title": batch.source_title,
        "authorization_status": batch.authorization_status.value,
        "record_count": batch.record_count,
        "imported_by": batch.imported_by,
        "imported_at": batch.created_at,
        "approved_by": batch.approved_by,
        "published_by": batch.published_by,
        "published_at": batch.published_at,
    }


def _record_summary(record: CatalogImportRecord) -> dict[str, Any]:
    return {
        "row": record.row_number,
        "brand_name": record.brand_name,
        "strength": record.strength,
        "pharmaceutical_form": record.pharmaceutical_form,
        "package_description": record.package_description,
        "manufacturer": record.manufacturer,
        "gtin": record.gtin,
        "match_status": record.match_status.value,
        "review_status": record.review_status.value,
        "issues": record.issues,
        "changed_fields": sorted(record.diff),
        "matched_product_id": record.matched_product_id,
        "published_product_id": record.published_product_id,
        "publish_result": record.publish_result.value if record.publish_result else None,
    }


def _record_line(row: int, status: str, review: str, label: str, codes: list[str]) -> str:
    flags = ", ".join(codes) if codes else "-"
    return f"  {row:>4} | {status:<14} | {review:<8} | {label[:60]:<60} | {flags}\n"


def _label(brand: str, strength: str, form: str, package: str | None) -> str:
    return f"{brand} {strength} {form}" + (f" ({package})" if package else "")


def _blockers_text(blockers: list[dict[str, str]], out: TextIO) -> None:
    if blockers:
        out.write("Publication blockers:\n")
        for blocker in blockers:
            out.write(f"  - {blocker['code']}: {blocker['message']}\n")
    else:
        out.write("Publication blockers: none\n")


# --- Handlers ----------------------------------------------------------------------------------


def cmd_validate(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    report = service.validate(Path(args.file), Path(args.manifest))
    summary = Counter(analysis.match_status.value for _, analysis in report.analyses)
    if args.json:
        _print_json(
            {
                "batch_id": report.manifest.batch_id,
                "file_sha256": report.loaded.sha256,
                "records": len(report.analyses),
                "match_summary": dict(summary),
                "publication_blockers": report.publication_blockers,
                "already_staged_as": report.existing_batch.batch_reference
                if report.existing_batch
                else None,
                "rows": [
                    {
                        "row": item.row_number,
                        "match_status": analysis.match_status.value,
                        "issues": analysis.issues,
                        "changed_fields": sorted(analysis.diff),
                    }
                    for item, analysis in report.analyses
                ],
            },
            out,
        )
        return 0
    out.write("Validation only — nothing was written.\n")
    out.write(f"  batch id   : {report.manifest.batch_id}\n")
    out.write(f"  source     : {report.manifest.source.organization} — ")
    out.write(f"{report.manifest.source.title} ({report.manifest.source.type.value})\n")
    out.write(f"  records    : {len(report.analyses)}  {dict(summary)}\n")
    if report.existing_batch is not None:
        out.write(
            f"  note       : batch id already staged ({report.existing_batch.status.value})\n"
        )
    _blockers_text(report.publication_blockers, out)
    out.write("  row  | match          | review   | product" + " " * 53 + " | issues\n")
    for item, analysis in report.analyses:
        record = item.record
        out.write(
            _record_line(
                item.row_number,
                analysis.match_status.value,
                "-",
                _label(
                    record.brand_name,
                    record.strength,
                    record.pharmaceutical_form,
                    record.package_description,
                ),
                [issue["code"] for issue in analysis.issues],
            )
        )
    return 0


def cmd_import(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    outcome = service.import_batch(Path(args.file), Path(args.manifest), args.actor)
    batch = outcome.batch
    if args.json:
        _print_json({**_batch_summary(batch), "created": outcome.created}, out)
        return 0
    if not outcome.created:
        out.write(
            f"Batch {batch.batch_reference} was already imported with identical files "
            f"(status: {batch.status.value}); nothing changed.\n"
        )
        return 0
    summary = Counter(record.match_status.value for record in batch.records)
    out.write("Staged (NOT public). Review, approve and publish explicitly.\n")
    out.write(f"  batch id : {batch.batch_reference}  ({batch.id})\n")
    out.write(f"  records  : {batch.record_count}  {dict(summary)}\n")
    _blockers_text(service.batch_blockers(batch), out)
    out.write(f"Next: python -m app.cli catalog preview {batch.batch_reference}\n")
    return 0


def cmd_list_batches(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    batches = service.list_batches(status=args.status, limit=args.limit)
    if args.json:
        _print_json([_batch_summary(batch) for batch in batches], out)
        return 0
    if not batches:
        out.write("No import batches.\n")
        return 0
    for batch in batches:
        fictional = "FICTIONAL" if batch.is_fictional else batch.source_type.value
        out.write(
            f"{batch.batch_reference:<24} {batch.status.value:<10} {batch.record_count:>5} rec  "
            f"{fictional:<26} {batch.created_at:%Y-%m-%d %H:%M}  {batch.source_title[:50]}\n"
        )
    return 0


def cmd_preview(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    preview = service.preview(args.batch)
    batch = preview.batch
    records = [_record_summary(record) for record in preview.records]
    if args.report_csv:
        rows = [
            {
                **record,
                "issues": "; ".join(issue["code"] for issue in record["issues"]),
                "changed_fields": ", ".join(record["changed_fields"]),
            }
            for record in records
        ]
        write_report_csv(rows, Path(args.report_csv), force=args.force)
    data = {
        **_batch_summary(batch),
        "provenance": {
            "source_organization": batch.source_organization,
            "source_title": batch.source_title,
            "source_url": batch.source_url,
            "source_publication_date": batch.source_publication_date,
            "acquired_on": batch.acquired_on,
            "original_filename": batch.original_filename,
            "file_sha256": batch.file_sha256,
            "manifest_sha256": batch.manifest_sha256,
            "operator": batch.operator,
            "authorization_reference": batch.authorization_reference,
            "notes": batch.notes,
        },
        "decisions": {
            "source_authenticity": [
                batch.source_authenticity_confirmed_by,
                batch.source_authenticity_confirmed_at,
            ],
            "usage_authorization": [
                batch.usage_authorization_confirmed_by,
                batch.usage_authorization_confirmed_at,
            ],
            "approved": [batch.approved_by, batch.approved_at],
            "published": [batch.published_by, batch.published_at],
            "rejected": [batch.rejected_by, batch.rejected_at, batch.rejection_reason],
        },
        "publication_blockers": preview.publication_blockers,
        "records": records,
        "audit_events": [
            {
                "at": event.created_at,
                "action": event.action.value,
                "actor": event.actor,
                "details": event.details,
            }
            for event in preview.events
        ],
    }
    if args.json:
        _print_json(data, out)
        return 0
    out.write(f"Batch {batch.batch_reference}  [{batch.status.value}]")
    out.write("  — FICTIONAL TEST DATA\n" if batch.is_fictional else "\n")
    out.write("Provenance (as stated in the manifest; not an endorsement by the source):\n")
    for key, value in data["provenance"].items():
        out.write(f"  {key:<24}: {value if value is not None else '-'}\n")
    out.write(f"  authorization status    : {batch.authorization_status.value}\n")
    _blockers_text(preview.publication_blockers, out)
    out.write("Records (row | match | review | product | issues):\n")
    for record in preview.records:
        out.write(
            _record_line(
                record.row_number,
                record.match_status.value,
                record.review_status.value,
                _label(
                    record.brand_name,
                    record.strength,
                    record.pharmaceutical_form,
                    record.package_description,
                ),
                [issue["code"] for issue in record.issues],
            )
        )
    out.write("Audit log:\n")
    for event in preview.events:
        out.write(f"  {event.created_at}  {event.action.value:<30} {event.actor}\n")
    if args.report_csv:
        out.write(f"Report written to {args.report_csv}\n")
    return 0


def cmd_diff(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    preview = service.preview(args.batch)
    changes = [record for record in preview.records if record.diff]
    if args.json:
        _print_json(
            [
                {"row": r.row_number, "matched_product_id": r.matched_product_id, "diff": r.diff}
                for r in changes
            ],
            out,
        )
        return 0
    if not changes:
        out.write("No changes to existing catalogue products in this batch.\n")
        return 0
    for record in changes:
        out.write(f"Row {record.row_number} → product {record.matched_product_id}\n")
        for name, change in sorted(record.diff.items()):
            out.write(f"  {name}:\n")
            out.write(f"    current : {json.dumps(change['current'], ensure_ascii=False)}\n")
            out.write(f"    incoming: {json.dumps(change['incoming'], ensure_ascii=False)}\n")
    return 0


def cmd_reject(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    if args.record:
        rejected = service.reject_records(args.batch, args.record, args.actor, args.reason)
        out.write(
            f"Rejected record(s) {[r.row_number for r in rejected]} of {args.batch}. "
            "Their review history is kept.\n"
        )
        return 0
    batch = service.reject_batch(args.batch, args.actor, args.reason)
    out.write(f"Rejected batch {batch.batch_reference}. Staged data and history are kept.\n")
    return 0


def cmd_approve(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    batch = service.approve(
        args.batch,
        args.actor,
        source_authenticity_confirmed=args.confirm_source_authenticity,
        usage_authorization_confirmed=args.confirm_usage_authorization,
        accept_changes=args.accept_changes,
        note=args.note,
    )
    approved = sum(record.review_status.value == "approved" for record in batch.records)
    out.write(
        f"Approved batch {batch.batch_reference} ({approved} record(s)) by {batch.approved_by}. "
        "Nothing is public yet; publish it with 'catalog publish'.\n"
    )
    return 0


def cmd_publish(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    if not args.confirm:
        preview = service.preview(args.batch)
        raise CatalogImportError(
            f"Publishing writes the approved records of {preview.batch.batch_reference} to the "
            "public catalogue. Re-run with --confirm.",
            code="confirmation_required",
        )
    summary = service.publish(args.batch, args.actor)
    out.write(f"Published batch {summary.batch.batch_reference}: {summary.counts}\n")
    return 0


def cmd_evidence(service: CatalogImportService, args: argparse.Namespace, out: TextIO) -> int:
    records = service.records_for_product(args.product_id)
    data = [
        {
            "batch_id": record.batch.batch_reference,
            "batch_status": record.batch.status.value,
            "source_organization": record.batch.source_organization,
            "source_title": record.batch.source_title,
            "file_sha256": record.batch.file_sha256,
            "row": record.row_number,
            "publish_result": record.publish_result.value if record.publish_result else None,
            "gtin": record.gtin,
            "gtin_evidence": record.gtin_evidence,
            "source_product_reference": record.source_product_reference,
            "source_document_reference": record.source_document_reference,
            "reviewed_by": record.reviewed_by,
        }
        for record in records
    ]
    if args.json:
        _print_json(data, out)
        return 0
    if not data:
        out.write("No import records reference this product.\n")
        return 0
    for item in data:
        out.write(
            f"{item['batch_id']} row {item['row']} ({item['publish_result']}): "
            f"{item['source_organization']} — {item['source_title']}; "
            f"GTIN evidence: {item['gtin_evidence'] or '-'}\n"
        )
    return 0


# --- Parser ------------------------------------------------------------------------------------


def _status(value: str) -> ImportBatchStatus:
    try:
        return ImportBatchStatus(value.lower())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expected one of: " + ", ".join(s.value for s in ImportBatchStatus)
        ) from exc


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive record number")
    return number


def add_catalog_commands(groups: Any) -> None:
    catalog = groups.add_parser("catalog", help="Controlled medication data onboarding.")
    commands = catalog.add_subparsers(dest="command", required=True)

    def command(name: str, handler: Any, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(handler=handler)
        return sub

    val = command("validate", cmd_validate, "Validate files and preview matches (no writes).")
    val.add_argument("file", help="Local .csv or .json data file.")
    val.add_argument("--manifest", required=True, help="Batch manifest (.json).")
    val.add_argument("--json", action="store_true")

    imp = command("import", cmd_import, "Stage a batch for review (never public).")
    imp.add_argument("file", help="Local .csv or .json data file.")
    imp.add_argument("--manifest", required=True, help="Batch manifest (.json).")
    imp.add_argument("--actor", required=True, help="Who stages the batch.")
    imp.add_argument("--json", action="store_true")

    lst = command("list-batches", cmd_list_batches, "List import batches.")
    lst.add_argument("--status", type=_status)
    lst.add_argument("--limit", type=int, default=50, choices=range(1, 501), metavar="1-500")
    lst.add_argument("--json", action="store_true")

    pre = command("preview", cmd_preview, "Show provenance, records, issues and audit log.")
    pre.add_argument("batch", help="Batch id from the manifest (or batch UUID).")
    pre.add_argument("--json", action="store_true")
    pre.add_argument("--report-csv", metavar="PATH", help="Also write a CSV review report.")
    pre.add_argument("--force", action="store_true", help="Overwrite an existing report file.")

    dif = command("diff", cmd_diff, "Show changes to existing catalogue products.")
    dif.add_argument("batch")
    dif.add_argument("--json", action="store_true")

    rej = command("reject", cmd_reject, "Reject records (--record) or the whole batch.")
    rej.add_argument("batch")
    rej.add_argument("--actor", required=True)
    rej.add_argument("--reason", required=True)
    rej.add_argument("--record", type=_positive_int, action="append", metavar="ROW")

    app_ = command("approve", cmd_approve, "Record explicit approval (does not publish).")
    app_.add_argument("batch")
    app_.add_argument("--actor", required=True, help="Reviewer identity.")
    app_.add_argument(
        "--confirm-source-authenticity",
        action="store_true",
        help="I checked that the source file is the authentic document/dataset it claims to be.",
    )
    app_.add_argument(
        "--confirm-usage-authorization",
        action="store_true",
        help="I checked that reuse of this source is authorized (manifest reference).",
    )
    app_.add_argument(
        "--accept-changes",
        action="store_true",
        help="Accept reviewed changes to existing products.",
    )
    app_.add_argument("--note", help="Optional review note.")

    pub = command("publish", cmd_publish, "Publish an approved batch to the catalogue.")
    pub.add_argument("batch")
    pub.add_argument("--actor", required=True)
    pub.add_argument("--confirm", action="store_true", help="Required: confirm publication.")

    evi = command("evidence", cmd_evidence, "Show source evidence history of a product.")
    evi.add_argument("product_id", type=uuid.UUID)
    evi.add_argument("--json", action="store_true")
