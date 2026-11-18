"""Request and response schemas for POST /api/v1/assistant/ask.

The response separates the answer status, evidence status, safety decision, generation
mode, verbatim excerpts / generated statements and structured citations. Citations only
point at retrieved passages of public (current, verified) documents of the selected
product; there are no URLs - clients open the cited section through the documents API.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.models import DocumentType
from app.schemas.common import InputModel
from app.services.assistant.citations import Citation as CitationModel
from app.services.assistant.questions import MAX_QUESTION_LENGTH, MIN_QUESTION_LENGTH
from app.services.assistant.service import AssistantAnswer

DISCLAIMER = (
    "Bilgiler yalnızca resmî ürün belgelerinden alınır; teşhis, tedavi veya kişisel doz önerisi "
    "değildir ve doktor ya da eczacı önerisinin yerine geçmez."
)

Question = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=MIN_QUESTION_LENGTH, max_length=MAX_QUESTION_LENGTH
    ),
]


class AskRequest(InputModel):
    product_id: uuid.UUID = Field(description="The explicitly selected product (required).")
    question: Question


class AssistantCitation(BaseModel):
    id: str = Field(description='Reference id used by excerpts/statements, e.g. "S1".')
    document_id: uuid.UUID
    document_type: DocumentType
    document_title: str
    document_version: str | None
    publication_date: date | None
    section_id: uuid.UUID
    section_key: str
    section_heading: str
    page_number: int | None
    passage_index: int
    char_start: int = Field(description="Start offset of the passage in the section text.")
    char_end: int

    @classmethod
    def from_citation(cls, citation: CitationModel) -> "AssistantCitation":
        passage = citation.passage
        document = passage.document
        return cls(
            id=citation.id,
            document_id=document.document_id,
            document_type=document.document_type,
            document_title=document.title,
            document_version=document.version,
            publication_date=document.publication_date,
            section_id=passage.section_id,
            section_key=passage.section_key,
            section_heading=passage.heading,
            page_number=passage.page_number,
            passage_index=passage.passage_index,
            char_start=passage.char_start,
            char_end=passage.char_end,
        )


class Excerpt(BaseModel):
    citation_id: str
    text: str = Field(description="Verbatim passage of the official document.")


class Statement(BaseModel):
    text: str = Field(description="Generated (llm mode only); every statement cites sources.")
    citation_ids: list[str]


class SafetyResult(BaseModel):
    status: Literal["allowed", "refused", "emergency"]
    category: str | None = None


class ProductContext(BaseModel):
    id: uuid.UUID
    brand_name: str
    strength: str
    pharmaceutical_form: str


class AskResponse(BaseModel):
    status: Literal["answered", "insufficient_evidence", "no_documents", "refused"]
    evidence_status: Literal["sufficient", "insufficient", "conflicting", "none", "not_evaluated"]
    mode: Literal["extractive", "llm"] = Field(
        description="extractive: verbatim document passages (no generative AI); llm: short "
        "statements generated only from the cited passages."
    )
    message: str
    excerpts: list[Excerpt]
    statements: list[Statement]
    citations: list[AssistantCitation]
    safety: SafetyResult
    product: ProductContext
    notices: list[str]
    processing_ms: int
    disclaimer: str = DISCLAIMER

    @classmethod
    def from_answer(cls, answer: AssistantAnswer) -> "AskResponse":
        product = answer.product
        return cls(
            status=answer.status,
            evidence_status=answer.evidence_status,
            mode=answer.mode,
            message=answer.message,
            excerpts=[Excerpt(citation_id=c.id, text=c.passage.text) for c in answer.excerpts],
            statements=[
                Statement(text=s.text, citation_ids=s.citation_ids) for s in answer.statements
            ],
            citations=[AssistantCitation.from_citation(c) for c in answer.citations],
            safety=SafetyResult(status=answer.safety.status, category=answer.safety.category),
            product=ProductContext(
                id=product.id,
                brand_name=product.medication.brand_name,
                strength=product.strength,
                pharmaceutical_form=product.pharmaceutical_form,
            ),
            notices=answer.notices,
            processing_ms=answer.processing_ms,
        )
