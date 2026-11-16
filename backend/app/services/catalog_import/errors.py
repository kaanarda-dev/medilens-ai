"""Catalogue import errors. All derive from ``IngestionError`` so the CLI reports them
uniformly (stable ``code``, exit status 1)."""

from dataclasses import asdict, dataclass
from typing import Any

from app.services.ingestion.errors import IngestionError


class CatalogImportError(IngestionError):
    code = "catalog_error"


class InvalidImportFileError(CatalogImportError):
    code = "invalid_import_file"


class ManifestError(CatalogImportError):
    code = "invalid_manifest"


class BatchNotFoundError(CatalogImportError):
    code = "not_found"


class CatalogWorkflowError(CatalogImportError):
    """A review, approval or publication rule was violated."""

    code = "invalid_state"


@dataclass(frozen=True)
class RowError:
    """A validation problem in one source record. Never contains complete source records."""

    row: int
    field: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RecordValidationError(CatalogImportError):
    code = "invalid_records"

    def __init__(self, errors: list[RowError]) -> None:
        super().__init__(f"{len(errors)} validation error(s) in the source records.")
        self.errors = errors
