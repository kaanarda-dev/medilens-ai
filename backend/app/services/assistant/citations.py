"""Stage 9 - structured citations and their validation.

Citations are built only from passages that were actually retrieved from the eligible
corpus; ids are positional ("S1", "S2", ...). ``validate_citations`` re-checks every cited
passage against the corpus (same section, same offsets, identical text) before a response
leaves the service, so a fabricated or altered reference can never be returned. No URLs or
page numbers are produced that the stored documents do not contain.
"""

from dataclasses import dataclass

from app.services.assistant.errors import AssistantError
from app.services.assistant.passages import Passage


class CitationError(AssistantError):
    code = "citation_invalid"
    status_code = 500


@dataclass(frozen=True)
class Citation:
    id: str
    passage: Passage


def assign_citations(passages: list[Passage]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[str] = set()
    for passage in passages:
        if passage.key in seen:
            continue
        seen.add(passage.key)
        citations.append(Citation(f"S{len(citations) + 1}", passage))
    return citations


def validate_citations(citations: list[Citation], corpus: list[Passage]) -> None:
    index = {passage.key: passage for passage in corpus}
    for citation in citations:
        original = index.get(citation.passage.key)
        if original is None or original != citation.passage:
            raise CitationError("A citation does not match the retrieved evidence.")
