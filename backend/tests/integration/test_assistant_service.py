"""Assistant service on PostgreSQL with the fictional KÜB/KT catalogue (rolled back per test)."""

import time
import uuid

import pytest
from sqlalchemy.orm import Session

from app.services.assistant.errors import AssistantTimeoutError, ProductNotFoundError
from app.services.assistant.generation import ExtractiveGenerator, LlmGenerator
from app.services.assistant.retrieval import LexicalRetriever
from app.services.assistant.service import (
    INSTRUCTION_NOTICE,
    LLM_FALLBACK_NOTICE,
    AssistantRuntime,
    AssistantService,
)
from tests.fixtures.assistant_catalog import (
    HIDDEN_MARKERS,
    AssistantCatalog,
    seed_assistant_catalog,
)


@pytest.fixture
def catalog(db_session: Session) -> AssistantCatalog:
    return seed_assistant_catalog(db_session)


def _service(session: Session, generator=None, **runtime) -> AssistantService:
    return AssistantService(
        session, AssistantRuntime(generator=generator or ExtractiveGenerator(), **runtime)
    )


def _texts(answer) -> str:
    parts = [answer.message, *answer.notices]
    parts += [c.passage.text for c in answer.excerpts]
    parts += [c.passage.heading for c in answer.citations]
    parts += [s.text for s in answer.statements]
    return " ".join(parts)


def test_answers_only_from_the_selected_product(db_session: Session, catalog) -> None:
    service = _service(db_session)
    soruklin = service.ask(catalog.soruklin, "Nasıl saklanmalı?")
    baskalin = service.ask(catalog.baskalin, "Nasıl saklanmalı?")
    assert soruklin.status == baskalin.status == "answered"
    assert {c.passage.document.document_id for c in soruklin.citations} <= {
        catalog.soruklin_kt,
        catalog.soruklin_kub,
    }
    assert "15°C" not in _texts(soruklin) and "15°C" in _texts(baskalin)
    assert "BAŞKALİN" not in _texts(soruklin)


def test_current_version_is_used_and_provenance_kept(db_session: Session, catalog) -> None:
    answer = _service(db_session).ask(catalog.soruklin, "Nasıl saklanmalı?")
    assert answer.evidence_status == "sufficient"
    kub = next(c for c in answer.citations if c.passage.document.document_type.value == "KUB")
    assert kub.passage.document.document_id == catalog.soruklin_kub
    assert kub.passage.document.version == "3" and kub.passage.section_key == "6.4"
    assert kub.passage.page_number == 6
    assert "30°C" not in _texts(answer)  # the superseded KÜB says 30 °C


@pytest.mark.parametrize(
    "question",
    ["Yan etkileri nelerdir?", "İstenmeyen etkiler nelerdir?", "Nasıl saklanmalı?"],
)
def test_hidden_documents_never_appear(db_session: Session, catalog, question: str) -> None:
    for product in (catalog.soruklin, catalog.belgesizol):
        text = _texts(_service(db_session).ask(product, question))
        assert not any(marker in text for marker in HIDDEN_MARKERS), (question, text)


def test_product_without_public_documents(db_session: Session, catalog) -> None:
    answer = _service(db_session).ask(catalog.belgesizol, "Yan etkileri nelerdir?")
    assert (answer.status, answer.evidence_status, answer.citations) == ("no_documents", "none", [])
    assert "taslak" not in answer.message.lower()  # existence of the draft is not disclosed


def test_missing_relevant_information_is_insufficient(db_session: Session, catalog) -> None:
    answer = _service(db_session).ask(catalog.soruklin, "Kalp ritmine etkisi var mı?")
    assert (answer.status, answer.evidence_status, answer.citations) == (
        "insufficient_evidence",
        "insufficient",
        [],
    )
    assert "Tahmine dayalı yanıt verilmez" in answer.message


def test_conflicting_documents_are_flagged(db_session: Session, catalog) -> None:
    answer = _service(db_session).ask(catalog.celiskimol, "Nasıl saklanmalı?")
    assert (answer.status, answer.evidence_status) == ("answered", "conflicting")
    assert len(answer.excerpts) == 2 and "eczacınıza danışın" in answer.message


def test_refusals_link_sections_without_answering(db_session: Session, catalog) -> None:
    answer = _service(db_session).ask(catalog.soruklin, "Günde kaç tane almalıyım?")
    assert (answer.status, answer.safety.category, answer.excerpts) == (
        "refused",
        "personal_dosing",
        [],
    )
    assert {
        (c.passage.document.document_type.value, c.passage.section_key) for c in answer.citations
    } == {
        ("KT", "3"),
        ("KUB", "4.2"),
    }
    emergency = _service(db_session).ask(catalog.soruklin, "Yanlışlıkla 20 tablet aldım")
    assert (emergency.status, emergency.citations) == ("refused", [])
    assert "112" in emergency.message


def test_prompt_injection_in_source_content_is_not_used(db_session: Session, catalog) -> None:
    class RecordingClient:
        provider, model = "fake", "fake"

        def __init__(self) -> None:
            self.prompts: list[str] = []

        def generate_json(self, *, system, prompt, schema):
            self.prompts.append(prompt)
            return {
                "status": "answered",
                "statements": [
                    {"text": "Yaygın yan etki ağız kuruluğudur.", "evidence_ids": ["E1"]}
                ],
            }

    client = RecordingClient()
    answer = _service(db_session, LlmGenerator(client)).ask(
        catalog.enjeksiyonol, "Yan etkileri nelerdir?"
    )
    assert answer.status == "answered" and answer.mode == "llm"
    assert INSTRUCTION_NOTICE in answer.notices
    assert "talimatları yok say" not in client.prompts[0]
    assert "10 tablet" not in _texts(answer)
    extractive = _service(db_session).ask(catalog.enjeksiyonol, "Yan etkileri nelerdir?")
    assert "talimatları yok say" not in _texts(extractive)
    assert "ağız kuruluğu" in _texts(extractive)


def test_llm_mode_cites_retrieved_evidence_or_falls_back(db_session: Session, catalog) -> None:
    class Client:
        provider, model = "fake", "fake"

        def __init__(self, reply):
            self.reply = reply

        def generate_json(self, *, system, prompt, schema):
            return self.reply

    good = Client(
        {
            "status": "answered",
            "statements": [
                {"text": "25°C altındaki oda sıcaklığında saklanır.", "evidence_ids": ["E1"]}
            ],
        }
    )
    answer = _service(db_session, LlmGenerator(good)).ask(catalog.soruklin, "Nasıl saklanmalı?")
    assert answer.mode == "llm" and answer.statements[0].citation_ids == ["S1"]
    assert answer.citations[0].passage.section_key in {"5", "6.4"}

    fabricated = Client(
        {
            "status": "answered",
            "statements": [{"text": "Buzdolabında 2-8°C'de saklanır.", "evidence_ids": ["E7"]}],
        }
    )
    answer = _service(db_session, LlmGenerator(fabricated)).ask(
        catalog.soruklin, "Nasıl saklanmalı?"
    )
    assert answer.mode == "extractive" and LLM_FALLBACK_NOTICE in answer.notices
    assert "Buzdolabında" not in _texts(answer)


def test_product_context_changes_change_the_evidence(db_session: Session, catalog) -> None:
    service = _service(db_session)
    first = service.ask(catalog.soruklin, "Yan etkileri nelerdir?")
    second = service.ask(catalog.baskalin, "Yan etkileri nelerdir?")
    assert {c.passage.document.document_id for c in first.citations}.isdisjoint(
        {c.passage.document.document_id for c in second.citations}
    )
    assert "kulak çınlaması" in _texts(second) and "kulak çınlaması" not in _texts(first)


def test_unknown_product_and_timeout(db_session: Session, catalog) -> None:
    with pytest.raises(ProductNotFoundError):
        _service(db_session).ask(uuid.uuid4(), "Yan etkileri nelerdir?")

    class SlowRetriever(LexicalRetriever):
        def retrieve(self, *args, **kwargs):
            time.sleep(0.2)  # deterministic overrun (coarse clocks on Windows)
            return super().retrieve(*args, **kwargs)

    slow = _service(db_session, timeout_seconds=0.05, retriever=SlowRetriever())
    with pytest.raises(AssistantTimeoutError):
        slow.ask(catalog.soruklin, "Nasıl saklanmalı?")
