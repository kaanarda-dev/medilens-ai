"""PostgreSQL integration tests for ``python -m app.cli catalog ...`` (fictional data only)."""

import io
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli.main import main
from app.models import CatalogImportBatch, ImportBatchStatus, Medication
from tests.factories import make_settings
from tests.fixtures.catalog_files import DEMO_CSV, DEMO_MANIFEST, record, write_batch

ACTOR = "CLI İnceleyici (kurgusal)"


@dataclass
class CliResult:
    code: int
    out: str
    err: str


Runner = Callable[..., CliResult]


@pytest.fixture
def run(db_session: Session) -> Runner:
    """Run the CLI inside the test transaction (each command uses its own SAVEPOINT)."""
    factory = sessionmaker(
        bind=db_session.connection(),
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    settings = make_settings(
        catalog_import_max_file_size_mb=1,
        catalog_import_max_records=50,
        catalog_allow_fictional_publication=True,
    )

    def _run(*argv: str, settings_override=None) -> CliResult:
        out, err = io.StringIO(), io.StringIO()
        code = main(
            list(argv),
            settings=settings_override or settings,
            session_factory=factory,
            out=out,
            err=err,
        )
        db_session.expire_all()
        return CliResult(code, out.getvalue(), err.getvalue())

    return _run


def _batches(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(CatalogImportBatch)) or 0


def test_full_cli_workflow(run: Runner, db_session: Session, tmp_path: Path) -> None:
    validated = run("catalog", "validate", str(DEMO_CSV), "--manifest", str(DEMO_MANIFEST))
    assert validated.code == 0, validated.err
    assert "nothing was written" in validated.out
    assert _batches(db_session) == 0

    imported = run(
        "catalog", "import", str(DEMO_CSV), "--manifest", str(DEMO_MANIFEST), "--actor", ACTOR
    )
    assert imported.code == 0, imported.err
    assert "Staged (NOT public)" in imported.out

    listed = run("catalog", "list-batches", "--json")
    assert json.loads(listed.out)[0]["batch_id"] == "FICTIONAL-DEMO-001"
    assert json.loads(listed.out)[0]["fictional"] is True

    report = tmp_path / "review.csv"
    preview = run("catalog", "preview", "FICTIONAL-DEMO-001", "--report-csv", str(report))
    assert preview.code == 0, preview.err
    assert "FICTIONAL TEST DATA" in preview.out
    assert "not an endorsement" in preview.out
    assert report.read_text(encoding="utf-8").count("\n") == 5  # header + 4 records

    publish_early = run("catalog", "publish", "FICTIONAL-DEMO-001", "--actor", ACTOR, "--confirm")
    assert publish_early.code == 1 and "approval_required" in publish_early.err

    no_decisions = run("catalog", "approve", "FICTIONAL-DEMO-001", "--actor", ACTOR)
    assert no_decisions.code == 1 and "decision_required" in no_decisions.err

    approved = run(
        "catalog",
        "approve",
        "FICTIONAL-DEMO-001",
        "--actor",
        ACTOR,
        "--confirm-source-authenticity",
        "--confirm-usage-authorization",
    )
    assert approved.code == 0, approved.err
    assert "Nothing is public yet" in approved.out

    unconfirmed = run("catalog", "publish", "FICTIONAL-DEMO-001", "--actor", ACTOR)
    assert unconfirmed.code == 1 and "confirmation_required" in unconfirmed.err

    published = run("catalog", "publish", "FICTIONAL-DEMO-001", "--actor", ACTOR, "--confirm")
    assert published.code == 0, published.err
    assert "'created': 4" in published.out
    assert db_session.scalar(select(func.count()).select_from(Medication)) == 3

    details = json.loads(run("catalog", "preview", "FICTIONAL-DEMO-001", "--json").out)
    assert details["status"] == "published"
    assert [e["action"] for e in details["audit_events"]][-1] == "published"
    product_id = details["records"][0]["published_product_id"]
    evidence = json.loads(run("catalog", "evidence", product_id, "--json").out)
    assert evidence[0]["gtin_evidence"].startswith("KURGUSAL-LISTE-2026")

    again = run(
        "catalog", "import", str(DEMO_CSV), "--manifest", str(DEMO_MANIFEST), "--actor", ACTOR
    )
    assert again.code == 0 and "nothing changed" in again.out


def test_row_errors_are_reported_without_staging(
    run: Runner, db_session: Session, tmp_path: Path
) -> None:
    files = write_batch(
        tmp_path, [record(), record("Kurgu2", gtin="2000001000015")], batch_id="CLI-ERR-001"
    )
    result = run(
        "catalog", "import", str(files.data), "--manifest", str(files.manifest), "--actor", ACTOR
    )
    assert result.code == 1
    assert "invalid_records" in result.err
    assert "row 2, gtin: Value error, GTIN check digit is invalid." in result.err
    assert _batches(db_session) == 0


def test_reject_and_diff_commands(run: Runner, db_session: Session, tmp_path: Path) -> None:
    files = write_batch(tmp_path, [record(), record("Kurgu2")], batch_id="CLI-REJ-001")
    assert (
        run(
            "catalog",
            "import",
            str(files.data),
            "--manifest",
            str(files.manifest),
            "--actor",
            ACTOR,
        ).code
        == 0
    )
    assert "No changes" in run("catalog", "diff", "CLI-REJ-001").out
    missing_reason = run(
        "catalog", "reject", "CLI-REJ-001", "--actor", ACTOR, "--reason", " ", "--record", "2"
    )
    assert missing_reason.code == 1 and "reason_required" in missing_reason.err
    rejected = run(
        "catalog",
        "reject",
        "CLI-REJ-001",
        "--actor",
        ACTOR,
        "--reason",
        "Kaynakta yok (kurgusal).",
        "--record",
        "2",
    )
    assert rejected.code == 0, rejected.err
    whole = run("catalog", "reject", "CLI-REJ-001", "--actor", ACTOR, "--reason", "Vazgeçildi.")
    assert whole.code == 0
    batch = db_session.scalars(select(CatalogImportBatch)).one()
    assert batch.status is ImportBatchStatus.REJECTED


def test_fictional_publication_is_blocked_by_default(run: Runner, tmp_path: Path) -> None:
    strict = make_settings(catalog_allow_fictional_publication=False)
    assert (
        run(
            "catalog",
            "import",
            str(DEMO_CSV),
            "--manifest",
            str(DEMO_MANIFEST),
            "--actor",
            ACTOR,
            settings_override=strict,
        ).code
        == 0
    )
    result = run(
        "catalog",
        "approve",
        "FICTIONAL-DEMO-001",
        "--actor",
        ACTOR,
        "--confirm-source-authenticity",
        "--confirm-usage-authorization",
        settings_override=strict,
    )
    assert result.code == 1 and "fictional_publication_disabled" in result.err


def test_import_root_is_enforced(run: Runner, tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    settings = make_settings(catalog_import_root=str(root))
    result = run(
        "catalog",
        "validate",
        str(DEMO_CSV),
        "--manifest",
        str(DEMO_MANIFEST),
        settings_override=settings,
    )
    assert result.code == 1 and "outside the configured import directory" in result.err


def test_unknown_batch_and_missing_actor(run: Runner) -> None:
    assert "not_found" in run("catalog", "preview", "NO-SUCH-BATCH").err
    with pytest.raises(SystemExit):
        run("catalog", "approve", "X-1")  # --actor is required (argparse exit 2)
