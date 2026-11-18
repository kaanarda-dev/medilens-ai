"""Assistant orchestration: question -> product -> safety -> eligible evidence -> retrieval ->
sufficiency -> generation -> citation validation -> response.

Nothing is stored: questions and answers are not persisted, and logs contain only the
outcome (status, mode, counts, timings) - never the question or document text.

``AssistantRuntime`` (one per API process) holds the generator chosen from configuration:
extractive unless an LLM provider is explicitly configured with credentials.
"""

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import MedicationProduct
from app.services.assistant.citations import Citation, validate_citations
from app.services.assistant.documents import build_corpus, load_product
from app.services.assistant.errors import (
    AssistantTimeoutError,
    GenerationError,
    ProductNotFoundError,
)
from app.services.assistant.evidence import EvidenceAssessment, assess
from app.services.assistant.generation import (
    AnswerGenerator,
    ExtractiveGenerator,
    GeneratedAnswer,
    LlmGenerator,
    looks_like_instructions,
)
from app.services.assistant.passages import Passage
from app.services.assistant.questions import Query, parse_question
from app.services.assistant.retrieval import LexicalRetriever, Retriever, passage_terms
from app.services.assistant.safety import SafetyDecision, classify_request
from app.services.assistant.topics import TOPICS, Topic, detect_topics, section_matches

logger = logging.getLogger(__name__)

RETRIEVAL_LIMIT = 20
AnswerStatus = Literal["answered", "insufficient_evidence", "no_documents", "refused"]
EvidenceState = Literal["sufficient", "insufficient", "conflicting", "none", "not_evaluated"]

NO_DOCUMENTS_MESSAGE = (
    "Bu ürün için doğrulanmış ve yayımlanmış resmî belge bulunmuyor. Bu nedenle soru "
    "yanıtlanamıyor."
)
INSUFFICIENT_MESSAGE = (
    "Resmî belgelerde bu soruyu güvenilir şekilde yanıtlayacak bir bölüm bulunamadı. Tahmine "
    "dayalı yanıt verilmez; eczacınıza veya doktorunuza danışabilirsiniz."
)
LLM_FALLBACK_NOTICE = (
    "Otomatik özet doğrulamadan geçmediği için yalnızca belge alıntıları gösteriliyor."
)
INSTRUCTION_NOTICE = (
    "Belgedeki bir paragraf talimat benzeri içerik taşıdığı için güvenlik nedeniyle kullanılmadı."
)
LLM_UNAVAILABLE_NOTICE = (
    "Üretken yanıt modu yapılandırıldı ancak etkinleştirilemedi; çıkarımsal mod kullanılıyor."
)


@dataclass
class AssistantAnswer:
    status: AnswerStatus
    evidence_status: EvidenceState
    mode: Literal["extractive", "llm"]
    product: MedicationProduct
    message: str
    safety: SafetyDecision
    citations: list[Citation] = field(default_factory=list)
    excerpts: list[Citation] = field(default_factory=list)
    statements: list = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    processing_ms: int = 0


@dataclass
class AssistantRuntime:
    generator: AnswerGenerator
    timeout_seconds: float = 20.0
    startup_notice: str | None = None
    retriever: Retriever = field(default_factory=LexicalRetriever)

    @classmethod
    def from_settings(cls, settings: Settings) -> "AssistantRuntime":
        generator: AnswerGenerator = ExtractiveGenerator()
        notice = None
        if settings.assistant_generation_mode == "llm":
            key = settings.assistant_llm_api_key
            if settings.assistant_llm_provider == "anthropic" and key is not None:
                try:
                    from app.services.assistant.llm_anthropic import (
                        AnthropicLlmClient,
                        LlmConfigurationError,
                    )

                    generator = LlmGenerator(
                        AnthropicLlmClient(
                            api_key=key.get_secret_value(),
                            model=settings.assistant_llm_model,
                            timeout_seconds=settings.assistant_llm_timeout_seconds,
                        )
                    )
                except LlmConfigurationError as exc:
                    logger.warning("LLM generation unavailable", extra={"error": str(exc)})
                    notice = LLM_UNAVAILABLE_NOTICE
            else:
                logger.warning("LLM mode requested without provider and API key; extractive")
                notice = LLM_UNAVAILABLE_NOTICE
        return cls(
            generator=generator,
            timeout_seconds=settings.assistant_timeout_seconds,
            startup_notice=notice,
        )


def navigation_citations(corpus: list[Passage], topics: list[Topic]) -> list[Citation]:
    """First passage of each regulatory section for the topics (links only, no excerpt)."""
    picked: list[Passage] = []
    sections: set[uuid.UUID] = set()
    for passage in corpus:
        if passage.section_id in sections:
            continue
        if section_matches(topics, passage.document.document_type, passage.section_key):
            picked.append(passage)
            sections.add(passage.section_id)
    return [Citation(f"S{index}", passage) for index, passage in enumerate(picked, start=1)]


class AssistantService:
    def __init__(self, session: Session, runtime: AssistantRuntime) -> None:
        self.session = session
        self.runtime = runtime

    def _check_deadline(self, deadline: float) -> None:
        if time.monotonic() > deadline:
            raise AssistantTimeoutError("The assistant did not finish within the time limit.")

    def ask(self, product_id: uuid.UUID, question: str) -> AssistantAnswer:
        started = time.monotonic()
        deadline = started + self.runtime.timeout_seconds
        if self.session.get_bind().dialect.name == "postgresql":
            budget_ms = max(1, int(self.runtime.timeout_seconds * 1000))
            self.session.execute(text(f"SET LOCAL statement_timeout = {budget_ms}"))

        query = parse_question(question)
        product = load_product(self.session, product_id)
        if product is None:
            raise ProductNotFoundError("Product not found.")
        safety = classify_request(query)
        corpus = build_corpus(self.session, product)
        self._check_deadline(deadline)
        notices = [self.runtime.startup_notice] if self.runtime.startup_notice else []

        def finish(answer: AssistantAnswer) -> AssistantAnswer:
            answer.processing_ms = round((time.monotonic() - started) * 1000)
            answer.notices = notices + answer.notices
            logger.info(
                "Assistant answered",
                extra={
                    "status": answer.status,
                    "evidence_status": answer.evidence_status,
                    "mode": answer.mode,
                    "safety": answer.safety.category or answer.safety.status,
                    "citations": len(answer.citations),
                    "processing_ms": answer.processing_ms,
                },
            )
            return answer

        if safety.blocked:
            citations: list[Citation] = []
            if safety.status == "refused" and safety.category in ("personal_dosing", "start_stop"):
                topics = detect_topics(query) or [t for t in TOPICS if t.key == "usage"]
                citations = navigation_citations(corpus.passages, topics)
            validate_citations(citations, corpus.passages)
            return finish(
                AssistantAnswer(
                    status="refused",
                    evidence_status="not_evaluated",
                    mode="extractive",
                    product=product,
                    message=safety.message or "",
                    safety=safety,
                    citations=citations,
                )
            )
        if not corpus.documents:
            return finish(
                AssistantAnswer(
                    status="no_documents",
                    evidence_status="none",
                    mode="extractive",
                    product=product,
                    message=NO_DOCUMENTS_MESSAGE,
                    safety=safety,
                )
            )

        # Paragraphs that read like instructions (possible prompt injection) are never used as
        # evidence in any mode; the user is told when one was relevant to the question.
        usable = [p for p in corpus.passages if not looks_like_instructions(p.text)]
        if any(
            set(query.stems) & set(passage_terms(f"{p.heading} {p.text}"))
            for p in corpus.passages
            if looks_like_instructions(p.text)
        ):
            notices.append(INSTRUCTION_NOTICE)
        topics = detect_topics(query)
        ranked = self.runtime.retriever.retrieve(query, topics, usable, limit=RETRIEVAL_LIMIT)
        assessment = assess(query, ranked)
        self._check_deadline(deadline)
        if assessment.status == "insufficient":
            return finish(
                AssistantAnswer(
                    status="insufficient_evidence",
                    evidence_status="insufficient",
                    mode="extractive",
                    product=product,
                    message=INSUFFICIENT_MESSAGE,
                    safety=safety,
                )
            )

        generated = self._generate(query, assessment)
        self._check_deadline(deadline)
        validate_citations(generated.citations, corpus.passages)
        return finish(
            AssistantAnswer(
                status="answered",
                evidence_status=assessment.status,
                mode=generated.mode,
                product=product,
                message=generated.message,
                safety=safety,
                citations=generated.citations,
                excerpts=generated.excerpts,
                statements=generated.statements,
                notices=generated.notices,
            )
        )

    def _generate(self, query: Query, assessment: EvidenceAssessment) -> GeneratedAnswer:
        generator = self.runtime.generator
        extractive = ExtractiveGenerator()
        if generator.mode == "extractive" or assessment.status != "sufficient":
            return extractive.generate(query, assessment)
        try:
            return generator.generate(query, assessment)
        except GenerationError as exc:
            logger.warning("LLM answer rejected; extractive fallback", extra={"error": str(exc)})
            answer = extractive.generate(query, assessment)
            answer.notices.append(LLM_FALLBACK_NOTICE)
            return answer
