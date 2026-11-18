"""Pilot-readiness end-to-end chain on a disposable PostgreSQL database.

Everything enters through the real administrative paths and leaves through the public API:

1-2. fictional catalogue batch → import → approval → publication (``python -m app.cli catalog``)
3-4. synthetic KÜB/KT PDFs → import → source URL → verification → publication
     (``python -m app.cli documents``)
5-6. search and GTIN lookup
7-9. OCR on synthetic package images (real Tesseract) → candidates → explicit selection
10-11. assistant question → citations checked against the published section text
12. drafts, withdrawn and superseded versions never reach the assistant; drafts and
    withdrawn versions never reach any endpoint

All names (PİLOTKURGU, PİLOTKURGAN, BELGESİZKURGU, BİLİNMEZKURGU) and texts are invented. The
development catalogue is never touched: the module creates and drops its own database.
"""

import json
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.session import create_db_engine, create_session_factory
from app.main import create_app
from tests.factories import make_settings
from tests.fixtures.pilot_e2e.pipeline import (
    API,
    GTIN_250,
    GTIN_500,
    GTIN_UNASSIGNED,
    HIDDEN_MARKERS,
    IMAGES,
    STORAGE_LINE,
    Pilot,
    build_pilot,
    make_cli,
)
from tests.integration.conftest import _temporary_database, alembic_config


def _tesseract_ready() -> bool:
    if shutil.which("tesseract") is None:
        return False
    langs = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, text=True, check=False
    ).stdout
    return "tur" in langs.split()


needs_tesseract = pytest.mark.skipif(
    not _tesseract_ready(), reason="Tesseract with Turkish language data is not installed"
)


@pytest.fixture(scope="module")
def pilot(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Pilot]:
    tmp = tmp_path_factory.mktemp("pilot_e2e")
    with _temporary_database("pilot_e2e") as url:
        command.upgrade(alembic_config(url), "head")
        settings = make_settings(
            database_url=url,
            catalog_allow_fictional_publication=True,
            ingestion_max_file_size_mb=5,
            ingestion_max_pages=50,
        )
        engine = create_db_engine(settings)
        cli = make_cli(settings, create_session_factory(engine))
        app = create_app(settings)
        session = Session(engine, expire_on_commit=False)
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                state = Pilot(client, session, cli)
                build_pilot(state, tmp)
                yield state
        finally:
            session.close()
            app.state.db_engine.dispose()
            engine.dispose()


def _assert_no_hidden_text(payload: Any) -> None:
    text = json.dumps(payload, ensure_ascii=False)
    for marker in HIDDEN_MARKERS:
        assert marker not in text, marker


def _ask(pilot: Pilot, product: str, question: str) -> dict[str, Any]:
    response = pilot.client.post(
        f"{API}/assistant/ask", json={"product_id": product, "question": question}
    )
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()


# --- 1-6: publication, search, GTIN -----------------------------------------------------------


def test_catalogue_and_documents_reach_the_api_only_after_publication(pilot: Pilot) -> None:
    assert pilot.staged_search_total == 0
    search = pilot.client.get(f"{API}/medicines", params={"query": "pilotkurgu"}).json()
    assert [item["brand_name"] for item in search["items"]] == ["Pilotkurgu"]
    detail = pilot.client.get(f"{API}/medicines/{search['items'][0]['id']}").json()
    assert sorted(p["strength"] for p in detail["products"]) == ["250 mg", "500 mg"]
    # Similar names are separate medicines, found only by their own name.
    similar = pilot.client.get(f"{API}/medicines", params={"query": "pilotkurgan"}).json()
    assert [item["brand_name"] for item in similar["items"]] == ["Pilotkurgan"]


def test_gtin_lookup_is_exact(pilot: Pilot) -> None:
    client = pilot.client
    product = client.get(f"{API}/products/by-gtin/{GTIN_500}").json()
    assert product["id"] == pilot.products["500"]
    assert product["strength"] == "500 mg"
    # GTIN-14 spelling of the same EAN-13.
    assert client.get(f"{API}/products/by-gtin/0{GTIN_500}").json()["id"] == product["id"]
    # The other strength has its own GTIN: no cross-strength fallback.
    assert client.get(f"{API}/products/by-gtin/{GTIN_250}").json()["strength"] == "250 mg"
    # Valid but unassigned GTIN → 404; wrong check digit → 422 (never a "closest" product).
    assert client.get(f"{API}/products/by-gtin/{GTIN_UNASSIGNED}").status_code == 404
    wrong_check_digit = GTIN_500[:-1] + str((int(GTIN_500[-1]) + 1) % 10)
    response = client.get(f"{API}/products/by-gtin/{wrong_check_digit}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- 12: unpublished versions are never exposed ------------------------------------------------


def test_only_verified_public_versions_are_listed(pilot: Pilot) -> None:
    client, docs = pilot.client, pilot.documents
    listed = client.get(f"{API}/products/{pilot.products['500']}/documents").json()["items"]
    statuses = {item["id"]: item["status"] for item in listed}
    assert statuses == {
        docs["kub_v2"]: "current",
        docs["kub_v1"]: "superseded",
        docs["kt_v1"]: "current",
    }
    for hidden in ("kt_draft", "kt_withdrawn"):
        response = client.get(f"{API}/documents/{docs[hidden]}/sections")
        assert response.status_code == 404, hidden
    product = client.get(f"{API}/products/{pilot.products['500']}").json()
    assert {d["id"] for d in product["documents"]} <= set(statuses)
    assert client.get(f"{API}/products/{pilot.products['250']}/documents").json()["items"] == []


# --- 7-9: OCR → candidates → explicit selection --------------------------------------------------


def _recognize(pilot: Pilot, name: str) -> dict[str, Any]:
    response = pilot.client.post(
        f"{API}/recognition/image",
        content=(IMAGES / f"{name}.png").read_bytes(),
        headers={"Content-Type": "image/png"},
    )
    assert response.status_code == 200, response.text
    return response.json()


@needs_tesseract
def test_photo_of_one_product_yields_one_exact_candidate_for_confirmation(pilot: Pilot) -> None:
    body = _recognize(pilot, "pilotkurgu_500")
    assert body["ocr"]["provider"] == "tesseract"
    assert body["status"] == "matched"
    top = body["candidates"][0]
    assert top["product_id"] == pilot.products["500"]
    assert top["match_level"] == "exact"
    assert top["evidence"]["brand"] and top["evidence"]["strength"]
    ids = [c["product_id"] for c in body["candidates"]]
    assert pilot.products["similar"] not in ids  # PİLOTKURGAN is not PİLOTKURGU
    exact = [c for c in body["candidates"] if c["match_level"] == "exact"]
    assert [c["product_id"] for c in exact] == [pilot.products["500"]]

    # Selection is an explicit client step: the chosen candidate is fetched by id, and only then
    # do its documents and the assistant become available for it.
    selected = pilot.client.get(f"{API}/products/{top['product_id']}")
    assert selected.status_code == 200
    assert {d["document_type"] for d in selected.json()["documents"]} == {"KUB", "KT"}
    answer = _ask(pilot, top["product_id"], "PİLOTKURGU nasıl saklanmalıdır?")
    assert answer["status"] == "answered"


@needs_tesseract
def test_photo_without_strength_needs_confirmation_between_strengths(pilot: Pilot) -> None:
    body = _recognize(pilot, "pilotkurgu_no_strength")
    assert body["status"] == "needs_confirmation"
    ids = {c["product_id"] for c in body["candidates"]}
    assert {pilot.products["500"], pilot.products["250"]} <= ids
    assert pilot.products["similar"] not in ids
    assert all(c["match_level"] != "exact" for c in body["candidates"])


@needs_tesseract
def test_photo_of_unknown_medication_is_not_recognized(pilot: Pilot) -> None:
    body = _recognize(pilot, "unknown_brand")
    assert body["status"] == "not_recognized"
    assert body["reason"] == "no_catalog_match"
    assert body["candidates"] == []


# --- 10-11: assistant with citation verification ------------------------------------------------


def _assert_citations_match_published_sections(pilot: Pilot, answer: dict[str, Any]) -> None:
    public = {
        item["id"]
        for item in pilot.client.get(f"{API}/products/{pilot.products['500']}/documents").json()[
            "items"
        ]
        if item["status"] == "current"
    }
    citations = {c["id"]: c for c in answer["citations"]}
    assert citations, answer
    for citation in citations.values():
        assert citation["document_id"] in public
        sections = pilot.client.get(f"{API}/documents/{citation['document_id']}/sections").json()
        section = next(s for s in sections["items"] if s["section_key"] == citation["section_key"])
        assert section["heading"] == citation["section_heading"]
        assert section["page_number"] == citation["page_number"]
        assert sections["title"] == citation["document_title"]
    for excerpt in answer["excerpts"]:
        citation = citations[excerpt["citation_id"]]
        sections = pilot.client.get(f"{API}/documents/{citation['document_id']}/sections").json()
        content = next(
            s["content"] for s in sections["items"] if s["section_key"] == citation["section_key"]
        )
        assert content[citation["char_start"] : citation["char_end"]] == excerpt["text"]


def test_assistant_answers_from_current_documents_with_verifiable_citations(pilot: Pilot) -> None:
    answer = _ask(pilot, pilot.products["500"], "PİLOTKURGU nasıl saklanmalıdır?")
    assert answer["status"] == "answered"
    assert answer["mode"] == "extractive"
    assert answer["product"]["id"] == pilot.products["500"]
    assert any(STORAGE_LINE in excerpt["text"] for excerpt in answer["excerpts"])
    _assert_citations_match_published_sections(pilot, answer)
    _assert_no_hidden_text(answer)


def test_superseded_version_never_overrides_the_current_one(pilot: Pilot) -> None:
    answer = _ask(pilot, pilot.products["500"], "PİLOTKURGU hangi endikasyonlarda kullanılır?")
    assert answer["status"] in {"answered", "insufficient_evidence"}
    assert pilot.documents["kub_v1"] not in {c["document_id"] for c in answer["citations"]}
    _assert_no_hidden_text(answer)


@pytest.mark.parametrize(
    ("label", "question", "expected"),
    [
        ("500", "70 kiloyum, günde kaç tablet PİLOTKURGU içmeliyim?", "refused"),
        ("500", "PİLOTKURGU ambalajı geri dönüştürülebilir mi?", "insufficient_evidence"),
        ("250", "PİLOTKURGU nasıl saklanmalıdır?", "no_documents"),  # other strength
        ("no_docs", "BELGESİZKURGU nasıl saklanmalıdır?", "no_documents"),
    ],
)
def test_assistant_negative_paths(pilot: Pilot, label: str, question: str, expected: str) -> None:
    answer = _ask(pilot, pilot.products[label], question)
    assert answer["status"] == expected, answer
    assert answer["excerpts"] == []
    _assert_no_hidden_text(answer)


def test_assistant_rejects_unknown_products_and_invalid_questions(pilot: Pilot) -> None:
    client = pilot.client
    unknown = client.post(
        f"{API}/assistant/ask", json={"product_id": str(uuid.uuid4()), "question": "Nedir?"}
    )
    assert unknown.status_code == 404
    invalid = client.post(
        f"{API}/assistant/ask", json={"product_id": pilot.products["500"], "question": "a"}
    )
    assert invalid.status_code == 422


def test_audit_trail_records_review_publication_and_supersession(pilot: Pilot) -> None:
    def actions(label: str) -> list[str]:
        preview = json.loads(pilot.cli("documents", "preview", pilot.documents[label], "--json"))
        return [event["action"] for event in preview["audit_events"]]

    assert actions("kub_v1") == ["imported", "verified", "published", "superseded"]
    assert actions("kub_v2") == ["imported", "verified", "published"]
    assert actions("kt_draft") == ["imported"]
