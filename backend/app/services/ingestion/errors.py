"""Ingestion errors and review flags."""

from dataclasses import asdict, dataclass
from typing import Any


class IngestionError(Exception):
    """Base class: an operation was refused. ``code`` is stable and machine-readable."""

    code = "ingestion_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code

    @property
    def message(self) -> str:
        return str(self)


class InvalidFileError(IngestionError):
    code = "invalid_file"


class ClassificationError(IngestionError):
    code = "classification_required"


class ProductMatchError(IngestionError):
    code = "product_match_required"


class DuplicateDocumentError(IngestionError):
    code = "duplicate_document"


class WorkflowError(IngestionError):
    """A review / verification / publication rule was violated."""

    code = "invalid_state"


class DocumentNotFoundError(IngestionError):
    code = "not_found"


@dataclass(frozen=True)
class ReviewFlag:
    """Something a human reviewer must look at before verification."""

    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
