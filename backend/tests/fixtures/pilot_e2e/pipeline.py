"""The pilot end-to-end chain: fictional catalogue + synthetic KÜB/KT through the real CLIs.

Shared by ``tests/integration/test_pilot_e2e.py`` (disposable database) and
``python -m tests.tools.device_test_db`` (a separate, named database for Android device tests).
All names and texts are invented; nothing here describes a real medicine.
"""

import io
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.cli.main import main
from app.core.config import Settings
from app.models import DocumentStatus, OfficialDocument
from tests.fixtures.catalog_files import MAKER, fictional_gtin, record, write_batch
from tests.fixtures.pdf_factory import kt_pages, kub_pages, write_pdf

IMAGES = Path(__file__).parent
Cli = Callable[..., str]

API = "/api/v1"
ACTOR = "Pilot E2E İnceleyici (kurgusal)"
BATCH = "PILOT-E2E-001"

GTIN_500 = fictional_gtin(901)
GTIN_250 = fictional_gtin(902)
GTIN_SIMILAR = fictional_gtin(903)
GTIN_NO_DOCS = fictional_gtin(904)
GTIN_UNASSIGNED = fictional_gtin(999)

# Marker words that exist only in versions that must never be used as evidence.
SUPERSEDED_MARKER = "ESKISURUMPILOT"
DRAFT_MARKER = "TASLAKPILOTGIZLI"
WITHDRAWN_MARKER = "GERICEKILMISPILOT"
OTHER_PRODUCT_MARKER = "PILOTKURGANBELGESI"
HIDDEN_MARKERS = (SUPERSEDED_MARKER, DRAFT_MARKER, WITHDRAWN_MARKER, OTHER_PRODUCT_MARKER)
STORAGE_LINE = "Oda sıcaklığında, ışıktan koruyarak saklayınız (kurgusal)."


def film_tablet(brand: str, strength: str, gtin: str) -> dict[str, Any]:
    amount = strength.split()[0]
    return record(
        brand,
        strength,
        pharmaceutical_form="film kaplı tablet",
        package_description="20 film kaplı tablet",
        gtin=gtin,
        gtin_evidence="Kurgusal GTIN kanıtı (test)",
        active_ingredients=[
            {
                "name": "Pilotazol",
                "amount": amount,
                "unit": "mg",
                "concentration_basis": "1 film kaplı tablet",
            }
        ],
    )


def insert_after(pages: list[list[str]], heading_start: str, line: str) -> list[list[str]]:
    """Add a body line right after the heading that starts with ``heading_start``."""
    for page in pages:
        for index, text in enumerate(page):
            if text.startswith(heading_start):
                page.insert(index + 1, line)
                return pages
    raise AssertionError(f"heading not found: {heading_start}")


@dataclass
class Pilot:
    client: TestClient
    session: Session
    cli: Cli
    products: dict[str, str] = field(default_factory=dict)  # label -> product id
    documents: dict[str, str] = field(default_factory=dict)  # label -> document id
    staged_search_total: int | None = None


def make_cli(settings: Settings, factory: sessionmaker[Session]) -> Cli:
    """Run ``python -m app.cli`` in-process; any non-zero exit code raises."""

    def cli(*argv: str) -> str:
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), settings=settings, session_factory=factory, out=out, err=err)
        if code != 0:
            raise RuntimeError(f"{argv[:2]} failed ({code}): {err.getvalue()}{out.getvalue()}")
        return out.getvalue()

    return cli


def build_pilot(state: "Pilot", tmp: Path) -> None:
    """Publish the fictional catalogue and documents (steps 1-4 of the chain)."""
    build_catalogue(state, state.cli, tmp)
    build_documents(state, state.cli, tmp)


def build_catalogue(state: Pilot, cli: Cli, tmp: Path) -> None:
    files = write_batch(
        tmp,
        [
            film_tablet("Pilotkurgu", "500 mg", GTIN_500),
            film_tablet("Pilotkurgu", "250 mg", GTIN_250),  # same brand, other strength
            film_tablet("Pilotkurgan", "500 mg", GTIN_SIMILAR),  # similar brand name
            film_tablet("Belgesizkurgu", "10 mg", GTIN_NO_DOCS),  # never gets documents
        ],
        batch_id=BATCH,
    )
    cli("catalog", "import", str(files.data), "--manifest", str(files.manifest), "--actor", ACTOR)
    # Staged (and later approved) records are invisible to the public API.
    state.staged_search_total = state.client.get(
        f"{API}/medicines", params={"query": "pilotkurgu"}
    ).json()["total"]
    cli(
        "catalog",
        "approve",
        BATCH,
        "--actor",
        ACTOR,
        "--confirm-source-authenticity",
        "--confirm-usage-authorization",
    )
    cli("catalog", "publish", BATCH, "--actor", ACTOR, "--confirm")
    for label, gtin in (
        ("500", GTIN_500),
        ("250", GTIN_250),
        ("similar", GTIN_SIMILAR),
        ("no_docs", GTIN_NO_DOCS),
    ):
        response = state.client.get(f"{API}/products/by-gtin/{gtin}")
        if response.status_code != 200:
            raise RuntimeError(f"published product {gtin} not served: {response.text}")
        state.products[label] = response.json()["id"]


def _import(cli: Cli, path: Path, *, version: str, product: str | None = None) -> str:
    argv = [
        "documents",
        "import",
        str(path),
        "--actor",
        ACTOR,
        "--json",
        "--source-url",
        f"https://example.invalid/kurgusal/{path.stem}.pdf",
        "--document-version",
        version,
        "--publication-date",
        "2026-01-15",
    ]
    if product:
        argv += ["--product-id", product]
    return json.loads(cli(*argv))["id"]


def _verify_and_publish(cli: Cli, document_id: str) -> None:
    cli("documents", "verify", document_id, "--actor", ACTOR, "--acknowledge-review-flags")
    cli("documents", "publish", document_id, "--actor", ACTOR, "--confirm")


def build_documents(state: Pilot, cli: Cli, tmp: Path) -> None:
    brand = "PİLOTKURGU"
    # KÜB v1 → published, then superseded by KÜB v2.
    kub_v1 = write_pdf(
        tmp / "pilotkurgu-kub-v1.pdf",
        insert_after(
            kub_pages(brand=brand, holder=MAKER), "4.1 ", f"{SUPERSEDED_MARKER} eski endikasyon."
        ),
    )
    state.documents["kub_v1"] = _import(cli, kub_v1, version="1")
    _verify_and_publish(cli, state.documents["kub_v1"])
    kub_v2 = write_pdf(tmp / "pilotkurgu-kub-v2.pdf", kub_pages(brand=brand, holder=MAKER))
    state.documents["kub_v2"] = _import(cli, kub_v2, version="2")
    _verify_and_publish(cli, state.documents["kub_v2"])

    # Current KT with a (fictional) storage instruction.
    kt = write_pdf(
        tmp / "pilotkurgu-kt-v1.pdf",
        insert_after(kt_pages(brand=brand, holder=MAKER), f"5. {brand}", STORAGE_LINE),
    )
    state.documents["kt_v1"] = _import(cli, kt, version="1")
    _verify_and_publish(cli, state.documents["kt_v1"])

    # A newer KT that stays a draft (never verified).
    draft = write_pdf(
        tmp / "pilotkurgu-kt-v2-draft.pdf",
        insert_after(
            kt_pages(brand=brand, holder=MAKER), f"5. {brand}", f"{DRAFT_MARKER} saklama."
        ),
    )
    state.documents["kt_draft"] = _import(cli, draft, version="2")

    # A verified KT that was withdrawn. The CLI has no withdraw command (withdrawal is a
    # database-level administrative action today), so the status is set directly.
    withdrawn = write_pdf(
        tmp / "pilotkurgu-kt-v0-withdrawn.pdf",
        insert_after(
            kt_pages(brand=brand, holder=MAKER), f"5. {brand}", f"{WITHDRAWN_MARKER} saklama."
        ),
    )
    state.documents["kt_withdrawn"] = _import(cli, withdrawn, version="0")
    cli(
        "documents",
        "verify",
        state.documents["kt_withdrawn"],
        "--actor",
        ACTOR,
        "--acknowledge-review-flags",
    )
    document = state.session.get(OfficialDocument, uuid.UUID(state.documents["kt_withdrawn"]))
    if document is None or document.verified_at is None:
        raise RuntimeError("withdrawn fixture document was not verified")
    document.status = DocumentStatus.WITHDRAWN
    state.session.commit()

    # The similar-named product has its own current KT.
    other = write_pdf(
        tmp / "pilotkurgan-kt-v1.pdf",
        insert_after(
            kt_pages(brand="PİLOTKURGAN", holder=MAKER),
            "5. PİLOTKURGAN",
            f"{OTHER_PRODUCT_MARKER} saklama.",
        ),
    )
    state.documents["similar_kt"] = _import(cli, other, version="1")
    _verify_and_publish(cli, state.documents["similar_kt"])
