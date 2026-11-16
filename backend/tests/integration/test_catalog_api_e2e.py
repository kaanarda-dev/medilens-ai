"""End-to-end: fictional import → approval → publication → existing public API endpoints.

Runs on its own disposable PostgreSQL database. The CLI commits through the real session
factory and the API reads through the real request-scoped sessions, exactly as in
production. The records are fictional and are labelled as such; they are not real medicines.
"""

import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cli.main import main
from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from tests.factories import make_settings
from tests.fixtures.catalog_files import DEMO_CSV, DEMO_MANIFEST, record, write_batch
from tests.fixtures.fictional_catalog import (
    FICTIONAL_GTIN_13,
    FictionalCatalog,
    seed_fictional_catalog,
)
from tests.integration.conftest import _temporary_database, alembic_config

ACTOR = "E2E İnceleyici (kurgusal)"
API = "/api/v1"


@dataclass
class Environment:
    client: TestClient
    catalog: FictionalCatalog
    run: object
    tmp: Path


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Environment]:
    with _temporary_database("catalog_e2e") as url:
        command.upgrade(alembic_config(url), "head")
        settings = make_settings(database_url=url, catalog_allow_fictional_publication=True)
        engine = create_db_engine(settings)
        with Session(engine, expire_on_commit=False) as session:
            catalog = seed_fictional_catalog(session)
            session.commit()
        factory = create_session_factory(engine)

        def run(*argv: str) -> tuple[int, str, str]:
            out, err = io.StringIO(), io.StringIO()
            code = main(list(argv), settings=settings, session_factory=factory, out=out, err=err)
            return code, out.getvalue(), err.getvalue()

        app = create_app(settings)
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                yield Environment(client, catalog, run, tmp_path_factory.mktemp("catalog_e2e"))
        finally:
            app.state.db_engine.dispose()
            engine.dispose()


def _publish(env: Environment, data: Path, manifest: Path, batch: str) -> None:
    for argv in (
        ("catalog", "import", str(data), "--manifest", str(manifest), "--actor", ACTOR),
        (
            "catalog",
            "approve",
            batch,
            "--actor",
            ACTOR,
            "--confirm-source-authenticity",
            "--confirm-usage-authorization",
        ),
        ("catalog", "publish", batch, "--actor", ACTOR, "--confirm"),
    ):
        code, out, err = env.run(*argv)
        assert code == 0, (argv[1], out, err)


def test_published_fictional_products_are_served_by_the_existing_api(env: Environment) -> None:
    client = env.client
    # Before publication: staged data is invisible.
    code, _, err = env.run(
        "catalog", "import", str(DEMO_CSV), "--manifest", str(DEMO_MANIFEST), "--actor", ACTOR
    )
    assert code == 0, err
    assert client.get(f"{API}/medicines", params={"query": "Pilotamin"}).json()["total"] == 0
    assert client.get(f"{API}/products/by-gtin/2000001000014").status_code == 404

    code, _, err = env.run(
        "catalog",
        "approve",
        "FICTIONAL-DEMO-001",
        "--actor",
        ACTOR,
        "--confirm-source-authenticity",
        "--confirm-usage-authorization",
    )
    assert code == 0, err
    assert client.get(f"{API}/medicines", params={"query": "Pilotamin"}).json()["total"] == 0
    code, _, err = env.run(
        "catalog", "publish", "FICTIONAL-DEMO-001", "--actor", ACTOR, "--confirm"
    )
    assert code == 0, err

    # 1-2. Search for the brand (Turkish folding works through the existing normalization).
    search = client.get(f"{API}/medicines", params={"query": "pilotamin"}).json()
    assert search["total"] == 1
    medication_id = search["items"][0]["id"]
    assert client.get(f"{API}/medicines", params={"query": "simdikombin"}).json()["total"] == 1

    # 3. Variants of the brand.
    detail = client.get(f"{API}/medicines/{medication_id}").json()
    assert detail["manufacturer"] == "Örnek Pilot İlaç A.Ş. (kurgusal)"
    assert [p["strength"] for p in detail["products"]] == ["10 mg", "20 mg"]

    # 4. Barcode lookup with EAN-13 and GTIN-14 spellings.
    by_ean = client.get(f"{API}/products/by-gtin/2000001000014")
    assert by_ean.status_code == 200
    product = by_ean.json()
    assert client.get(f"{API}/products/by-gtin/02000001000014").json()["id"] == product["id"]
    assert product["identifiers"] == [
        {"identifier_type": "gtin", "identifier_value": "02000001000014"}
    ]  # provenance fields are not exposed publicly

    # 5. Active ingredients (multi-ingredient product included).
    assert [(i["name"], i["amount"], i["unit"]) for i in product["active_ingredients"]] == [
        ("Pilotazol", "10", "mg")
    ]
    combo_id = client.get(f"{API}/medicines", params={"query": "Şimdikombin"}).json()["items"][0][
        "id"
    ]
    combo = client.get(f"{API}/medicines/{combo_id}").json()["products"][0]
    assert combo["strength"] == "250 mg + 125 mg"
    assert combo["active_ingredients"] == ["Demovit", "Kurgamid"]
    assert client.get(f"{API}/products/{product['id']}").json()["documents"] == []
    assert client.get(f"{API}/products/{product['id']}/documents").json()["items"] == []


def test_document_visibility_rules_are_unchanged(env: Environment) -> None:
    """Re-importing an existing product (identical) leaves its documents exactly as before."""
    product_id = env.catalog.kurgulin_500_tablet.id
    before = env.client.get(f"{API}/products/{product_id}/documents").json()["items"]
    files = write_batch(
        env.tmp,
        [
            record(
                "Kurgulin",
                "500 mg",
                manufacturer=env.catalog.kurgulin.manufacturer,
                pharmaceutical_form="film kaplı tablet",
                package_description="20 film kaplı tablet",
                active_ingredients=[
                    {
                        "name": "Fiktivol",
                        "amount": "500",
                        "unit": "mg",
                        "concentration_basis": "1 film kaplı tablet",
                    }
                ],
            )
        ],
        batch_id="E2E-DOCS-001",
    )
    _publish(env, files.data, files.manifest, "E2E-DOCS-001")
    after = env.client.get(f"{API}/products/{product_id}/documents").json()["items"]
    assert after == before
    # Only verified current/superseded versions are public; the draft KT stays hidden.
    assert {d["status"] for d in after} <= {"current", "superseded"}
    assert all(d["document_type"] == "KUB" for d in after)


def test_reimport_of_published_data_changes_nothing(env: Environment) -> None:
    code, out, _ = env.run(
        "catalog", "import", str(DEMO_CSV), "--manifest", str(DEMO_MANIFEST), "--actor", ACTOR
    )
    assert code == 0 and "nothing changed" in out
    copy = write_batch(
        env.tmp,
        [],
        batch_id="FICTIONAL-DEMO-REPEAT",
        raw=DEMO_CSV.read_bytes(),
        name="fictional_products.csv",
    )
    _publish(env, copy.data, copy.manifest, "FICTIONAL-DEMO-REPEAT")
    code, out, _ = env.run("catalog", "preview", "FICTIONAL-DEMO-REPEAT", "--json")
    assert [r["publish_result"] for r in json.loads(out)["records"]] == ["unchanged"] * 4
    assert env.client.get(f"{API}/medicines", params={"query": "pilotamin"}).json()["total"] == 1


def test_conflicting_gtin_mapping_is_rejected(env: Environment) -> None:
    files = write_batch(
        env.tmp,
        [record("Çakışankurgu", "1 mg", gtin=FICTIONAL_GTIN_13, gtin_evidence="Kurgusal kanıt")],
        batch_id="E2E-CONFLICT-001",
    )
    code, _, err = env.run(
        "catalog", "import", str(files.data), "--manifest", str(files.manifest), "--actor", ACTOR
    )
    assert code == 0, err
    code, _, err = env.run(
        "catalog",
        "approve",
        "E2E-CONFLICT-001",
        "--actor",
        ACTOR,
        "--confirm-source-authenticity",
        "--confirm-usage-authorization",
    )
    assert code == 1 and "unresolved_records" in err
    code, _, err = env.run("catalog", "publish", "E2E-CONFLICT-001", "--actor", ACTOR, "--confirm")
    assert code == 1 and "approval_required" in err
    owner = env.client.get(f"{API}/products/by-gtin/{FICTIONAL_GTIN_13}").json()
    assert owner["id"] == str(env.catalog.kurgulin_500_tablet.id)  # GTIN not moved
    assert env.client.get(f"{API}/medicines", params={"query": "Çakışankurgu"}).json()["total"] == 0
