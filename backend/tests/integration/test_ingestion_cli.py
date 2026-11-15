"""PostgreSQL integration tests for the administrative CLI (python -m app.cli documents ...)."""

import io
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.main import main
from app.models import DocumentStatus, OfficialDocument
from app.services.medications.catalog import MedicationCatalog
from tests.factories import make_settings
from tests.fixtures.fictional_catalog import FictionalCatalog, seed_fictional_catalog
from tests.fixtures.pdf_factory import SYNTHETIC_BODY, TURKISH_SAMPLE, kub_pages, write_pdf

SOURCE_URL = "https://example.invalid/kurgusal/kurgulin-500-kub-v3.pdf"


@dataclass
class CliResult:
    code: int
    out: str
    err: str


Runner = Callable[..., CliResult]


@pytest.fixture
def catalog(db_session: Session) -> FictionalCatalog:
    return seed_fictional_catalog(db_session)


@pytest.fixture
def run(db_session: Session, catalog: FictionalCatalog) -> Runner:
    """Run the CLI inside the test transaction (each command uses its own SAVEPOINT)."""
    db_session.flush()
    factory = sessionmaker(
        bind=db_session.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    settings = make_settings(ingestion_max_file_size_mb=5, ingestion_max_pages=50)

    def _run(*argv: str) -> CliResult:
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), settings=settings, session_factory=factory, out=out, err=err)
        db_session.expire_all()
        return CliResult(code, out.getvalue(), err.getvalue())

    return _run


@pytest.fixture
def kub_file(tmp_path: Path) -> Path:
    return write_pdf(tmp_path / "kurgulin.pdf", kub_pages())


def _imported_id(result: CliResult) -> uuid.UUID:
    assert result.code == 0, result.err
    return uuid.UUID(json.loads(result.out)["id"])


def _count(db_session: Session) -> int:
    return db_session.scalar(select(func.count()).select_from(OfficialDocument)) or 0


def test_import_prints_draft_summary(run: Runner, kub_file: Path) -> None:
    result = run("documents", "import", str(kub_file), "--actor", "Operatör")
    assert result.code == 0, result.err
    assert "Imported as DRAFT (not public)." in result.out
    assert "exact_unique_match" in result.out
    assert SYNTHETIC_BODY not in result.out  # no document text in the summary


def test_full_review_and_publication_flow(
    run: Runner,
    kub_file: Path,
    db_session: Session,
    catalog: FictionalCatalog,
) -> None:
    document_id = _imported_id(
        run("documents", "import", str(kub_file), "--actor", "Operatör", "--json")
    )
    doc = str(document_id)

    assert run("documents", "verify", doc, "--actor", "Gözden Geçiren").code == 1  # no source URL
    assert (
        run(
            "documents", "update", doc, "--actor", "Gözden Geçiren", "--source-url", SOURCE_URL
        ).code
        == 0
    )
    verify = run(
        "documents", "verify", doc, "--actor", "Dr. Gözden Geçiren", "--note", "Kontrol edildi"
    )
    assert verify.code == 0, verify.err
    assert "still NOT public" in verify.out

    not_confirmed = run("documents", "publish", doc, "--actor", "Yayıncı")
    assert not_confirmed.code == 1
    assert "confirmation_required" in not_confirmed.err
    assert db_session.get(OfficialDocument, document_id).status is DocumentStatus.DRAFT

    published = run("documents", "publish", doc, "--actor", "Yayıncı", "--confirm")
    assert published.code == 0, published.err
    document = db_session.get(OfficialDocument, document_id)
    assert document.status is DocumentStatus.CURRENT
    public = MedicationCatalog(db_session).list_public_documents(catalog.kurgulin_500_tablet.id)
    assert public[0].id == document_id

    actions = [
        e["action"]
        for e in json.loads(run("documents", "preview", doc, "--json").out)["audit_events"]
    ]
    assert actions == ["imported", "metadata_updated", "verified", "published"]


def test_preview_shows_structure_without_content_unless_requested(
    run: Runner, kub_file: Path
) -> None:
    doc = str(
        _imported_id(run("documents", "import", str(kub_file), "--actor", "Operatör", "--json"))
    )

    text = run("documents", "preview", doc)
    assert text.code == 0
    assert "Source-provided metadata:" in text.out and "Locally assigned metadata:" in text.out
    assert "4.1 Terapötik endikasyonlar" in text.out
    assert TURKISH_SAMPLE not in text.out

    data = json.loads(run("documents", "preview", doc, "--json").out)
    assert data["status"] == "draft"
    assert data["source_provided"]["publication_date"] is None
    assert data["locally_assigned"]["checksum_sha256"]
    assert all("content" not in section for section in data["sections"])

    section = run("documents", "preview", doc, "--section", "4.1")
    assert TURKISH_SAMPLE in section.out
    missing = run("documents", "preview", doc, "--section", "99")
    assert missing.code == 1 and "section_not_found" in missing.err


def test_list_shows_documents_of_all_statuses(
    run: Runner, kub_file: Path, catalog: FictionalCatalog
) -> None:
    run("documents", "import", str(kub_file), "--actor", "Operatör")
    drafts = json.loads(run("documents", "list", "--status", "draft", "--json").out)
    assert {d["status"] for d in drafts} == {"draft"}
    everything = json.loads(
        run("documents", "list", "--product-id", str(catalog.kurgulin_500_tablet.id), "--json").out
    )
    assert {d["status"] for d in everything} == {"draft", "current", "superseded"}


def test_export_and_replace_sections(run: Runner, kub_file: Path, tmp_path: Path) -> None:
    doc = str(
        _imported_id(run("documents", "import", str(kub_file), "--actor", "Operatör", "--json"))
    )
    exported = tmp_path / "sections.json"
    assert run("documents", "export-sections", doc, "--output", str(exported)).code == 0

    again = run("documents", "export-sections", doc, "--output", str(exported))
    assert again.code == 1 and "--force" in again.err

    payload = json.loads(exported.read_text(encoding="utf-8"))
    payload["sections"] = payload["sections"][:3]
    payload["sections"][1]["content"] = "Elle düzeltilmiş içerik (kurgusal)."
    exported.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    replaced = run(
        "documents", "replace-sections", doc, "--input", str(exported), "--actor", "Gözden Geçiren"
    )
    assert replaced.code == 0, replaced.err
    assert "now 3 sections" in replaced.out


def test_invalid_sections_file_is_refused(run: Runner, kub_file: Path, tmp_path: Path) -> None:
    doc = str(
        _imported_id(run("documents", "import", str(kub_file), "--actor", "Operatör", "--json"))
    )
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    result = run("documents", "replace-sections", doc, "--input", str(broken), "--actor", "X")
    assert result.code == 1 and "invalid_input" in result.err


def test_verify_requires_acknowledging_review_flags(
    run: Runner, tmp_path: Path, catalog: FictionalCatalog
) -> None:
    path = write_pdf(tmp_path / "x.pdf", kub_pages(omit=("3",)))
    doc = str(
        _imported_id(
            run(
                "documents",
                "import",
                str(path),
                "--actor",
                "Operatör",
                "--json",
                "--product-id",
                str(catalog.kurgulin_500_tablet.id),
                "--override-product-check",
                "Bölüm 3 eksik (test)",
                "--source-url",
                SOURCE_URL,
            )
        )
    )
    refused = run("documents", "verify", doc, "--actor", "Gözden Geçiren")
    assert refused.code == 1 and "review_flags_unacknowledged" in refused.err
    accepted = run(
        "documents", "verify", doc, "--actor", "Gözden Geçiren", "--acknowledge-review-flags"
    )
    assert accepted.code == 0, accepted.err


def test_publishing_unverified_document_is_refused(
    run: Runner, kub_file: Path, db_session: Session
) -> None:
    doc = _imported_id(
        run(
            "documents",
            "import",
            str(kub_file),
            "--actor",
            "O",
            "--json",
            "--source-url",
            SOURCE_URL,
        )
    )
    result = run("documents", "publish", str(doc), "--actor", "Yayıncı", "--confirm")
    assert result.code == 1 and "verification_required" in result.err
    assert db_session.get(OfficialDocument, doc).status is DocumentStatus.DRAFT


@pytest.mark.parametrize(
    ("content", "code"),
    [(b"not a pdf at all", "invalid_file"), (b"", "invalid_file")],
)
def test_invalid_files_give_clear_errors(
    run: Runner, tmp_path: Path, content: bytes, code: str, db_session: Session
) -> None:
    before = _count(db_session)
    path = tmp_path / "bad.pdf"
    path.write_bytes(content)
    result = run("documents", "import", str(path), "--actor", "Operatör")
    assert result.code == 1
    assert result.err.startswith(f"Error [{code}]:")
    assert _count(db_session) == before


def test_encrypted_and_oversized_files_are_refused(run: Runner, tmp_path: Path) -> None:
    encrypted = write_pdf(tmp_path / "enc.pdf", kub_pages(), encrypt_password="gizli")
    assert "Encrypted" in run("documents", "import", str(encrypted), "--actor", "O").err
    big = tmp_path / "big.pdf"
    big.write_bytes(b"%PDF-1.7\n" + b"0" * (6 * 1024 * 1024) + b"\n%%EOF")
    assert "maximum size" in run("documents", "import", str(big), "--actor", "O").err


def test_duplicate_import_is_refused(run: Runner, kub_file: Path, db_session: Session) -> None:
    assert run("documents", "import", str(kub_file), "--actor", "O").code == 0
    before = _count(db_session)
    again = run("documents", "import", str(kub_file), "--actor", "O")
    assert again.code == 1 and "duplicate_document" in again.err
    assert _count(db_session) == before


@pytest.mark.parametrize(
    "argv",
    [
        ["documents", "import", "x.pdf"],  # --actor missing
        ["documents", "preview", "not-a-uuid"],
        ["documents", "import", "x.pdf", "--actor", "O", "--document-type", "PDF"],
        ["documents", "import", "x.pdf", "--actor", "O", "--retrieved-at", "2025-01-01T10:00:00"],
        ["documents", "unknown-command"],
    ],
)
def test_usage_errors_exit_with_code_2(run: Runner, argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        run(*argv)
    assert exc_info.value.code == 2


def test_unknown_document_is_reported(run: Runner) -> None:
    result = run("documents", "preview", str(uuid.uuid4()))
    assert result.code == 1 and "not_found" in result.err


def test_cli_rolls_back_the_whole_command_on_unexpected_failure(
    run: Runner,
    kub_file: Path,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.medications.repository import OfficialDocumentRepository

    def fail(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated crash")

    before = _count(db_session)
    monkeypatch.setattr(OfficialDocumentRepository, "add_audit_event", fail)
    with pytest.raises(RuntimeError):
        run("documents", "import", str(kub_file), "--actor", "Operatör")
    assert _count(db_session) == before
