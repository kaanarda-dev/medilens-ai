"""MediLens administrative CLI.

Usage::

    python -m app.cli documents import FILE.pdf --actor "Ad Soyad" [options]
    python -m app.cli documents list | preview | export-sections | replace-sections
    python -m app.cli documents update | verify | publish
    python -m app.cli catalog validate | import | list-batches | preview | diff
    python -m app.cli catalog reject | approve | publish | evidence   (see app/cli/catalog.py)

Every command runs in a single database transaction: it is committed only if the command
succeeds and rolled back completely otherwise. Exit codes: 0 success, 1 the operation was
refused (stable error code printed), 2 invalid command-line usage.
"""

import argparse
import json
import logging
import sys
import uuid
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any, TextIO

from sqlalchemy.orm import Session, sessionmaker

from app.cli.catalog import add_catalog_commands
from app.core.config import Settings, get_settings
from app.db.session import create_db_engine, create_session_factory
from app.models import DocumentStatus, DocumentType, OfficialDocument
from app.services.catalog_import.errors import RecordValidationError
from app.services.catalog_import.service import CatalogImportService, CatalogLimits
from app.services.ingestion.errors import IngestionError
from app.services.ingestion.service import (
    DocumentIngestionService,
    ImportRequest,
    SourceMetadata,
)
from app.services.ingestion.validation import FileLimits

MAX_SECTIONS_FILE_BYTES = 5 * 1024 * 1024
Handler = Callable[[DocumentIngestionService, argparse.Namespace, TextIO], int]


class CliError(IngestionError):
    code = "cli_error"


# --- Argument types ------------------------------------------------------------------------


def _aware_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("a time zone is required, e.g. 2025-03-04T09:00:00+03:00")
    return parsed


def _document_type(value: str) -> DocumentType:
    try:
        return DocumentType(value.upper())
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected KUB or KT") from exc


def _status(value: str) -> DocumentStatus:
    try:
        return DocumentStatus(value.lower())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expected one of: " + ", ".join(s.value for s in DocumentStatus)
        ) from exc


# --- Output helpers ----------------------------------------------------------------------------


def _print_json(data: Any, out: TextIO) -> None:
    out.write(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


def _summary(document: OfficialDocument) -> dict[str, Any]:
    return {
        "id": str(document.id),
        "document_type": document.document_type.value,
        "status": document.status.value,
        "verified_at": document.verified_at.isoformat() if document.verified_at else None,
        "verified_by": document.verified_by,
        "product_id": str(document.product_id),
        "title": document.title,
        "document_version": document.document_version,
        "import_reference": document.import_reference,
    }


def _metadata_from_args(args: argparse.Namespace) -> dict[str, Any]:
    fields = ("title", "source_url", "document_version", "publication_date", "retrieved_at")
    return {name: getattr(args, name) for name in fields if getattr(args, name) is not None}


# --- Command handlers ---------------------------------------------------------------------------


def cmd_import(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    try:
        metadata = SourceMetadata(**_metadata_from_args(args))
    except ValueError as exc:
        raise CliError(f"Invalid metadata: {exc}", code="invalid_metadata") from exc
    result = service.import_document(
        ImportRequest(
            path=Path(args.file),
            actor=args.actor,
            document_type=args.document_type,
            product_id=args.product_id,
            override_reason=args.override_product_check,
            metadata=metadata,
        )
    )
    document = result.document
    if args.json:
        _print_json(
            {**_summary(document), "review_flags": [flag.to_dict() for flag in result.flags]}, out
        )
        return 0
    report = document.extraction_report or {}
    out.write("Imported as DRAFT (not public).\n")
    out.write(f"  document id      : {document.id}\n")
    out.write(f"  import reference : {document.import_reference}\n")
    out.write(f"  type             : {document.document_type.value} ")
    out.write(f"({report['classification']['method']})\n")
    out.write(f"  product          : {document.product_id} ({result.match_method})\n")
    out.write(f"  pages / sections : {document.page_count} / {len(document.sections)}\n")
    out.write(f"  SHA-256          : {document.checksum}\n")
    if result.flags:
        out.write("  review flags     :\n")
        for flag in result.flags:
            out.write(f"    - {flag.code}: {flag.message}\n")
    out.write(f"Next: python -m app.cli documents preview {document.id}\n")
    return 0


def cmd_list(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    documents = service.list_documents(
        product_id=args.product_id, status=args.status, limit=args.limit
    )
    if args.json:
        _print_json([_summary(document) for document in documents], out)
        return 0
    if not documents:
        out.write("No documents.\n")
        return 0
    for d in documents:
        verified = "verified" if d.verified_at else "unverified"
        out.write(
            f"{d.id}  {d.document_type.value:<3}  {d.status.value:<10}  {verified:<10}  "
            f"v={d.document_version or '-':<6}  {d.title[:60]}\n"
        )
    return 0


def cmd_preview(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    preview = service.preview(args.document_id)
    document = preview.document
    if args.section is not None:
        section = next((s for s in preview.sections if s.section_key == args.section), None)
        if section is None:
            raise CliError(f"Section {args.section!r} not found.", code="section_not_found")
        out.write(f"[{section.section_key}] {section.heading}\n\n{section.content}\n")
        return 0

    report = document.extraction_report or {}
    data = {
        **_summary(document),
        "source_provided": {
            "title": document.title,
            "source_url": document.source_url,
            "document_version": document.document_version,
            "publication_date": document.publication_date,
            "retrieved_at": document.retrieved_at,
        },
        "locally_assigned": {
            "import_reference": document.import_reference,
            "imported_at": document.created_at,
            "source_filename": document.source_filename,
            "checksum_sha256": document.checksum,
            "page_count": document.page_count,
            "title_source": report.get("title_source"),
        },
        "classification": report.get("classification"),
        "product_match": report.get("product_match"),
        "date_candidates": report.get("date_candidates", []),
        "review_flags": preview.review_flags,
        "sections": [
            {
                "order": s.section_order,
                "key": s.section_key,
                "page": s.page_number,
                "characters": len(s.content),
                "heading": s.heading,
            }
            for s in preview.sections
        ],
        "audit_events": [
            {"at": e.created_at, "action": e.action.value, "actor": e.actor} for e in preview.events
        ],
    }
    if args.json:
        _print_json(data, out)
        return 0
    out.write(
        f"Document {document.id}  [{document.document_type.value}, {document.status.value}]\n"
    )
    out.write("Source-provided metadata:\n")
    for key, value in data["source_provided"].items():
        out.write(f"  {key:<17}: {value if value is not None else '-'}\n")
    out.write("Locally assigned metadata:\n")
    for key, value in data["locally_assigned"].items():
        out.write(f"  {key:<17}: {value if value is not None else '-'}\n")
    out.write(f"Verification: {document.verified_by or '-'} at {document.verified_at or '-'}\n")
    match = data["product_match"] or {}
    out.write(f"Product: {document.product_id} (method: {match.get('method')})\n")
    out.write(f"  name line in document: {match.get('product_name_line')!r}\n")
    for check in match.get("checks", []):
        out.write(f"  check {check['product_id']}: {check}\n")
    if data["date_candidates"]:
        out.write(f"Dates found in text (not stored): {data['date_candidates']}\n")
    out.write("Review flags:\n" if preview.review_flags else "Review flags: none\n")
    for flag in preview.review_flags:
        out.write(f"  - {flag['code']}: {flag['message']}\n")
    out.write("Sections (order | key | page | chars | heading):\n")
    for s in data["sections"]:
        out.write(
            f"  {s['order']:>3} | {s['key']:<8} | {s['page'] or '-':>4} | "
            f"{s['characters']:>6} | {s['heading'][:70]}\n"
        )
    out.write("Audit log:\n")
    for e in data["audit_events"]:
        out.write(f"  {e['at']}  {e['action']:<17} {e['actor']}\n")
    out.write("Show a section's text: documents preview ID --section KEY\n")
    return 0


def cmd_export_sections(
    service: DocumentIngestionService, args: argparse.Namespace, out: TextIO
) -> int:
    preview = service.preview(args.document_id)
    payload = {
        "document_id": str(preview.document.id),
        "sections": [
            {
                "section_key": s.section_key,
                "heading": s.heading,
                "content": s.content,
                "page_number": s.page_number,
                "section_order": s.section_order,
            }
            for s in preview.sections
        ],
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.output == "-":
        out.write(text)
        return 0
    target = Path(args.output)
    if not target.parent.is_dir():
        raise CliError("The output directory does not exist.", code="invalid_output")
    try:
        with target.open("w" if args.force else "x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except FileExistsError as exc:
        raise CliError(
            "The output file exists; use --force to overwrite.", code="invalid_output"
        ) from exc
    out.write(f"Wrote {len(payload['sections'])} sections to {target}\n")
    return 0


def cmd_replace_sections(
    service: DocumentIngestionService, args: argparse.Namespace, out: TextIO
) -> int:
    source = Path(args.input)
    if not source.is_file() or source.is_symlink():
        raise CliError("The sections file was not found.", code="invalid_input")
    if source.stat().st_size > MAX_SECTIONS_FILE_BYTES:
        raise CliError("The sections file is too large.", code="invalid_input")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CliError("The sections file is not valid UTF-8 JSON.", code="invalid_input") from exc
    if not isinstance(payload, dict):
        raise CliError("The sections file must contain a JSON object.", code="invalid_input")
    payload.pop("document_id", None)
    document = service.replace_sections(args.document_id, args.actor, payload)
    out.write(f"Replaced sections of {document.id}: now {len(document.sections)} sections.\n")
    return 0


def cmd_update(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    changes = _metadata_from_args(args)
    if args.product_id is None and not changes:
        raise CliError("Nothing to update; give at least one option.", code="no_changes")
    document = None
    if changes:
        document = service.update_metadata(args.document_id, args.actor, changes)
    if args.product_id is not None:
        document = service.relink_product(
            args.document_id, args.actor, args.product_id, args.override_product_check
        )
    assert document is not None
    out.write(f"Updated draft {document.id}.\n")
    return 0


def cmd_verify(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    document = service.verify(
        args.document_id,
        args.actor,
        acknowledge_review_flags=args.acknowledge_review_flags,
        note=args.note,
    )
    out.write(
        f"Verified {document.id} by {document.verified_by} at {document.verified_at}. "
        "The document is still NOT public; publish it with documents publish.\n"
    )
    return 0


def cmd_publish(service: DocumentIngestionService, args: argparse.Namespace, out: TextIO) -> int:
    if not args.confirm:
        preview = service.preview(args.document_id)
        raise CliError(
            f"Publishing makes {preview.document.id} ({preview.document.document_type.value}, "
            f"{preview.document.title!r}) the current public version. Re-run with --confirm.",
            code="confirmation_required",
        )
    document = service.publish(args.document_id, args.actor)
    out.write(f"Published {document.id} as the current {document.document_type.value} version.\n")
    return 0


# --- Parser ----------------------------------------------------------------------------------


def _add_metadata_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("source-provided metadata (only if explicitly known)")
    group.add_argument("--title", help="Original document title.")
    group.add_argument("--source-url", help="Official page/URL the file was obtained from.")
    group.add_argument("--document-version", help="Official version label, if stated.")
    group.add_argument("--publication-date", type=date.fromisoformat, help="YYYY-MM-DD")
    group.add_argument(
        "--retrieved-at",
        type=_aware_datetime,
        help="When the file was downloaded (ISO 8601 + zone).",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="medilens-admin", description="MediLens administrative CLI."
    )
    groups = parser.add_subparsers(dest="group", required=True)
    documents = groups.add_parser(
        "documents", help="Official KÜB/KT document ingestion and review."
    )
    commands = documents.add_subparsers(dest="command", required=True)

    def command(name: str, handler: Handler, help_text: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(handler=handler)
        return sub

    imp = command("import", cmd_import, "Import a local PDF as a nonpublic draft.")
    imp.add_argument("file", help="Path to a local .pdf file.")
    imp.add_argument("--actor", required=True, help="Who performs the import.")
    imp.add_argument("--document-type", type=_document_type, help="Confirm KUB or KT explicitly.")
    imp.add_argument("--product-id", type=uuid.UUID, help="Link to this product explicitly.")
    imp.add_argument(
        "--override-product-check", metavar="REASON", help="Recorded reason for a failed check."
    )
    imp.add_argument("--json", action="store_true")
    _add_metadata_options(imp)

    lst = command("list", cmd_list, "List documents (all statuses).")
    lst.add_argument("--product-id", type=uuid.UUID)
    lst.add_argument("--status", type=_status)
    lst.add_argument("--limit", type=int, default=50, choices=range(1, 501), metavar="1-500")
    lst.add_argument("--json", action="store_true")

    pre = command("preview", cmd_preview, "Show metadata, flags, sections and audit log.")
    pre.add_argument("document_id", type=uuid.UUID)
    pre.add_argument("--section", metavar="KEY", help="Print the text of one section.")
    pre.add_argument("--json", action="store_true")

    exp = command("export-sections", cmd_export_sections, "Export sections as JSON for correction.")
    exp.add_argument("document_id", type=uuid.UUID)
    exp.add_argument("--output", required=True, help="Output file, or - for standard output.")
    exp.add_argument("--force", action="store_true", help="Overwrite an existing file.")

    rep = command(
        "replace-sections", cmd_replace_sections, "Replace sections of an unverified draft."
    )
    rep.add_argument("document_id", type=uuid.UUID)
    rep.add_argument("--input", required=True, help="JSON file produced by export-sections.")
    rep.add_argument("--actor", required=True)

    upd = command("update", cmd_update, "Correct metadata or the product of an unverified draft.")
    upd.add_argument("document_id", type=uuid.UUID)
    upd.add_argument("--actor", required=True)
    upd.add_argument("--product-id", type=uuid.UUID, help="Relink to another product.")
    upd.add_argument("--override-product-check", metavar="REASON")
    _add_metadata_options(upd)

    ver = command("verify", cmd_verify, "Record explicit human verification (does not publish).")
    ver.add_argument("document_id", type=uuid.UUID)
    ver.add_argument("--actor", required=True, help="Reviewer identity.")
    ver.add_argument("--acknowledge-review-flags", action="store_true")
    ver.add_argument("--note", help="Optional verification note (no medical content).")

    pub = command("publish", cmd_publish, "Publish a verified draft as the current version.")
    pub.add_argument("document_id", type=uuid.UUID)
    pub.add_argument("--actor", required=True)
    pub.add_argument("--confirm", action="store_true", help="Required: confirm publication.")

    add_catalog_commands(groups)
    return parser


def _limits(settings: Settings) -> FileLimits:
    return FileLimits(
        max_bytes=settings.ingestion_max_file_size_mb * 1024 * 1024,
        max_pages=settings.ingestion_max_pages,
        import_root=settings.ingestion_import_root,
    )


def _catalog_limits(settings: Settings) -> CatalogLimits:
    return CatalogLimits(
        max_bytes=settings.catalog_import_max_file_size_mb * 1024 * 1024,
        max_records=settings.catalog_import_max_records,
        import_root=settings.catalog_import_root,
        allow_fictional_publication=settings.catalog_allow_fictional_publication,
    )


MAX_PRINTED_ROW_ERRORS = 50


def _use_utf8_console() -> None:
    """Print Turkish text correctly on consoles whose default encoding is not UTF-8 (Windows)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    if out is None or err is None:
        _use_utf8_console()
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(stream=err, level=logging.WARNING, format="%(levelname)s %(message)s")

    settings = settings or get_settings()
    engine = None
    if session_factory is None:
        engine = create_db_engine(settings)
        session_factory = create_session_factory(engine)
    try:
        with session_factory() as session, session.begin():
            service: Any
            if args.group == "catalog":
                service = CatalogImportService(session, _catalog_limits(settings))
            else:
                service = DocumentIngestionService(session, _limits(settings))
            return args.handler(service, args, out)
    except RecordValidationError as exc:
        err.write(f"Error [{exc.code}]: {exc}\n")
        for row_error in exc.errors[:MAX_PRINTED_ROW_ERRORS]:
            err.write(f"  row {row_error.row}, {row_error.field}: {row_error.message}\n")
        if len(exc.errors) > MAX_PRINTED_ROW_ERRORS:
            err.write(f"  … and {len(exc.errors) - MAX_PRINTED_ROW_ERRORS} more\n")
        return 1
    except IngestionError as exc:
        err.write(f"Error [{exc.code}]: {exc}\n")
        return 1
    finally:
        if engine is not None:
            engine.dispose()
