"""Stage 2/4b - product context and eligible evidence documents.

Eligibility reuses the public visibility policy (``is_publicly_visible``: current or
superseded **and** verified) and narrows it further for answering:

- only documents of the selected product (other products are never searched);
- only the **current** version of each document type - superseded versions are historical
  and can never override or mix with the version in force;
- draft, withdrawn and unverified documents are excluded by the query itself;
- staged catalogue records (``catalog_import_*``) are never read.

Citations carry the document version and publication date for provenance.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocumentSection, DocumentStatus, MedicationProduct, OfficialDocument
from app.services.assistant.passages import DocumentRef, Passage, split_section
from app.services.medications.repository import MedicationRepository
from app.services.medications.visibility import is_publicly_visible

MAX_SECTIONS = 400  # bound per request (a KÜB + KT pair has well under 100 sections)


@dataclass(frozen=True)
class EvidenceCorpus:
    product: MedicationProduct
    documents: list[OfficialDocument]
    passages: list[Passage]


def load_product(session: Session, product_id: uuid.UUID) -> MedicationProduct | None:
    return MedicationRepository(session).get_product(product_id)


def eligible_documents(session: Session, product_id: uuid.UUID) -> list[OfficialDocument]:
    statement = (
        select(OfficialDocument)
        .where(
            OfficialDocument.product_id == product_id,
            OfficialDocument.status == DocumentStatus.CURRENT,
            OfficialDocument.verified_at.is_not(None),
        )
        .order_by(OfficialDocument.document_type, OfficialDocument.id)
    )
    # Defence in depth: the shared public policy must agree with the query above.
    return [d for d in session.scalars(statement) if is_publicly_visible(d)]


def build_corpus(session: Session, product: MedicationProduct) -> EvidenceCorpus:
    documents = eligible_documents(session, product.id)
    passages: list[Passage] = []
    if documents:
        by_id = {document.id: document for document in documents}
        sections = session.scalars(
            select(DocumentSection)
            .where(DocumentSection.document_id.in_(list(by_id)))
            .order_by(DocumentSection.document_id, DocumentSection.section_order)
            .limit(MAX_SECTIONS)
        )
        refs = {
            document.id: DocumentRef(
                document_id=document.id,
                document_type=document.document_type,
                title=document.title,
                version=document.document_version,
                publication_date=document.publication_date,
            )
            for document in documents
        }
        for section in sections:
            if not section.content.strip():
                continue
            passages.extend(
                split_section(
                    refs[section.document_id],
                    section_id=section.id,
                    section_key=section.section_key,
                    heading=section.heading,
                    content=section.content,
                    page_number=section.page_number,
                    section_order=section.section_order,
                )
            )
    return EvidenceCorpus(product=product, documents=documents, passages=passages)
