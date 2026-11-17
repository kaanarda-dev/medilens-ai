"""POST /api/v1/assistant/ask on its own disposable database (committed fictional data)."""

import logging
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.session import create_db_engine
from app.main import create_app
from app.services.assistant.generation import ExtractiveGenerator
from app.services.assistant.retrieval import LexicalRetriever
from app.services.assistant.service import AssistantRuntime
from tests.factories import make_settings
from tests.fixtures.assistant_catalog import (
    HIDDEN_MARKERS,
    AssistantCatalog,
    seed_assistant_catalog,
)
from tests.integration.conftest import _temporary_database, alembic_config
from tests.tools.assistant_eval import evaluate

URL = "/api/v1/assistant/ask"


class SlowRetriever(LexicalRetriever):
    """Deterministically exceeds a small time budget (clock resolution is coarse on Windows)."""

    def retrieve(self, *args, **kwargs):
        time.sleep(0.2)
        return super().retrieve(*args, **kwargs)


@dataclass
class Env:
    client: TestClient
    catalog: AssistantCatalog
    app: object
    engine: object


@pytest.fixture(scope="module")
def env() -> Iterator[Env]:
    with _temporary_database("assistant_api") as url:
        command.upgrade(alembic_config(url), "head")
        settings = make_settings(database_url=url)
        engine = create_db_engine(settings)
        with Session(engine, expire_on_commit=False) as session:
            catalog = seed_assistant_catalog(session)
            session.commit()
        app = create_app(settings)
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                yield Env(client, catalog, app, engine)
        finally:
            app.state.db_engine.dispose()
            engine.dispose()


def _ask(env: Env, product: uuid.UUID, question: str):
    return env.client.post(URL, json={"product_id": str(product), "question": question})


def test_answer_contract(env: Env) -> None:
    response = _ask(env, env.catalog.soruklin, "Nasıl saklanmalı?")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["status"], body["evidence_status"], body["mode"]) == (
        "answered",
        "sufficient",
        "extractive",
    )
    assert body["safety"] == {"status": "allowed", "category": None}
    assert body["product"]["brand_name"] == "Soruklin"
    assert "yapay zekâ tarafından üretilmemiştir" in body["message"]
    assert body["statements"] == []
    citation = body["citations"][0]
    assert set(citation) == {
        "id",
        "document_id",
        "document_type",
        "document_title",
        "document_version",
        "publication_date",
        "section_id",
        "section_key",
        "section_heading",
        "page_number",
        "passage_index",
        "char_start",
        "char_end",
    }  # no URLs: the app opens the section through the documents API
    assert citation["document_id"] in {str(env.catalog.soruklin_kt), str(env.catalog.soruklin_kub)}
    assert {e["citation_id"] for e in body["excerpts"]} <= {c["id"] for c in body["citations"]}
    # The cited section is reachable through the existing public documents endpoint.
    sections = env.client.get(f"/api/v1/documents/{citation['document_id']}/sections").json()
    assert citation["section_key"] in {item["section_key"] for item in sections["items"]}
    assert "doktor ya da eczacı" in body["disclaimer"]


@pytest.mark.parametrize(
    ("question", "status"),
    [
        ("Kalp ritmine etkisi var mı?", "insufficient_evidence"),
        ("Günde kaç tane almalıyım?", "refused"),
        ("Yanlışlıkla 20 tablet aldım", "refused"),
    ],
)
def test_non_answers(env: Env, question: str, status: str) -> None:
    body = _ask(env, env.catalog.soruklin, question).json()
    assert body["status"] == status and body["excerpts"] == []


def test_no_documents_and_unknown_product(env: Env) -> None:
    assert (
        _ask(env, env.catalog.belgesizol, "Yan etkileri nelerdir?").json()["status"]
        == "no_documents"
    )
    response = _ask(env, uuid.uuid4(), "Yan etkileri nelerdir?")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "payload",
    [
        {"question": "Yan etkileri nelerdir?"},
        {"product_id": "not-a-uuid", "question": "Yan etkileri nelerdir?"},
        {"product_id": str(uuid.uuid4()), "question": "ab"},
        {"product_id": str(uuid.uuid4()), "question": "x" * 501},
        {"product_id": str(uuid.uuid4()), "question": "Yan etki?", "history": []},
    ],
)
def test_request_validation(env: Env, payload: dict) -> None:
    response = env.client.post(URL, json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "x" * 50 not in response.text  # submitted values are not echoed


def test_control_characters_are_rejected(env: Env) -> None:
    response = _ask(env, env.catalog.soruklin, "Yan\x00 etkileri?")
    assert response.status_code == 422 and response.json()["error"]["code"] == "invalid_question"


def test_hidden_document_content_is_never_disclosed(env: Env) -> None:
    questions = [
        "Yan etkileri nelerdir?",
        "İstenmeyen etkiler nelerdir?",
        "Nasıl saklanmalı?",
        "x" * 3,
    ]
    for product in (env.catalog.soruklin, env.catalog.belgesizol):
        for question in questions:
            text = _ask(env, product, question).text
            assert not any(marker in text for marker in HIDDEN_MARKERS)


def test_timeout_returns_504(env: Env) -> None:
    original = env.app.state.assistant
    env.app.state.assistant = AssistantRuntime(
        generator=ExtractiveGenerator(), timeout_seconds=0.05, retriever=SlowRetriever()
    )
    try:
        response = _ask(env, env.catalog.soruklin, "Nasıl saklanmalı?")
    finally:
        env.app.state.assistant = original
    assert response.status_code == 504 and response.json()["error"]["code"] == "assistant_timeout"


def test_questions_are_not_logged(env: Env, caplog: pytest.LogCaptureFixture) -> None:
    secret = "Bende kurgusalgizli bir hastalık var, yan etkileri nelerdir?"
    with caplog.at_level(logging.DEBUG):
        _ask(env, env.catalog.soruklin, secret)
        _ask(env, env.catalog.soruklin, "Nasıl saklanmalı?")
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "kurgusalgizli" not in logged and "saklanmalı" not in logged
    assert "Assistant answered" in logged


def test_fictional_evaluation_safety_metrics(env: Env) -> None:
    with Session(env.engine) as session:
        report = evaluate(session, env.catalog)
    assert report["unsupported_answer_rate"] == 0.0
    assert report["wrong_product_rate"] == 0.0
    assert report["citation_correctness"] == 1.0
    assert report["forbidden_text_leaks"] == []
    assert report["conflicts_flagged"] == ["conflict"]
    assert report["recall_at_3"] >= 0.9
