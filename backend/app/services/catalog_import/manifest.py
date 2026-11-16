"""Import batch manifest (machine-readable provenance).

A manifest is a small UTF-8 JSON file supplied with every data file::

    {
      "schema_version": 1,
      "batch_id": "PILOT-2026-001",
      "operator": "Ad Soyad",
      "source": {
        "organization": "...", "title": "...", "url": "https://...",
        "publication_date": "2026-01-15", "type": "official_registry_export",
        "acquired_on": "2026-11-16", "original_filename": "products.csv",
        "sha256": "<64 hex>"
      },
      "authorization": {"status": "authorized", "reference": "..."},
      "notes": "..."
    }

Structural problems (missing mandatory fields, checksum or filename mismatch) refuse staging.
Missing *approval* information (e.g. usage not yet authorized) allows staging but blocks
publication — see ``publication_blockers``. The organization name records where the data
came from; it never implies endorsement by that organization.
"""

import json
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import StringConstraints, ValidationError, model_validator

from app.models.catalog_import import BATCH_REFERENCE_PATTERN
from app.models.enums import AuthorizationStatus, SourceType
from app.schemas.common import InputModel, Text255, Text500
from app.schemas.documents import Sha256Hex, SourceUrl
from app.services.catalog_import.errors import ManifestError

MAX_MANIFEST_BYTES = 64 * 1024

BatchReference = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=BATCH_REFERENCE_PATTERN)
]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ManifestSource(InputModel):
    organization: Text255
    title: Text500
    url: SourceUrl | None = None
    publication_date: date | None = None
    type: SourceType
    acquired_on: date
    original_filename: Text255
    sha256: Sha256Hex


class ManifestAuthorization(InputModel):
    status: AuthorizationStatus
    # Licence, agreement, written permission or other supporting reference.
    reference: Text500 | None = None


class ImportManifest(InputModel):
    schema_version: Literal[1]
    batch_id: BatchReference
    operator: Text255
    source: ManifestSource
    authorization: ManifestAuthorization
    notes: Notes | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        today = date.today()
        if self.source.acquired_on > today:
            raise ValueError("source.acquired_on cannot be in the future")
        if self.source.publication_date and self.source.publication_date > today:
            raise ValueError("source.publication_date cannot be in the future")
        fictional = self.source.type is SourceType.FICTIONAL_TEST
        not_applicable = self.authorization.status is AuthorizationStatus.NOT_APPLICABLE
        if fictional != not_applicable:
            raise ValueError(
                "authorization.status 'not_applicable' is used exactly for source.type "
                "'fictional_test'"
            )
        return self

    @property
    def is_fictional(self) -> bool:
        return self.source.type is SourceType.FICTIONAL_TEST


def parse_manifest(data: bytes) -> ImportManifest:
    if len(data) > MAX_MANIFEST_BYTES:
        raise ManifestError("The manifest file is too large.")
    try:
        text = data.decode("utf-8-sig")
        payload = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except UnicodeDecodeError as exc:
        raise ManifestError("The manifest is not valid UTF-8.") from exc
    except json.JSONDecodeError as exc:
        raise ManifestError(f"The manifest is not valid JSON (line {exc.lineno}).") from exc
    except ValueError as exc:  # duplicate keys
        raise ManifestError(str(exc)) from exc
    if not isinstance(payload, dict):
        raise ManifestError("The manifest must be a JSON object.")
    try:
        return ImportManifest.model_validate(payload)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'manifest'}: {error['msg']}"
            for error in exc.errors()
        )
        raise ManifestError(f"Invalid manifest — {problems}") from exc


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def publication_blockers(
    *,
    source_type: SourceType,
    authorization_status: AuthorizationStatus,
    authorization_reference: str | None,
    allow_fictional_publication: bool,
) -> list[dict[str, str]]:
    """Manifest-level reasons why a staged batch may not be approved or published."""
    blockers: list[dict[str, str]] = []
    if source_type is SourceType.FICTIONAL_TEST:
        if not allow_fictional_publication:
            blockers.append(
                {
                    "code": "fictional_publication_disabled",
                    "message": "Fictional test data cannot be published to this catalogue "
                    "(CATALOG_ALLOW_FICTIONAL_PUBLICATION is false).",
                }
            )
        return blockers
    if authorization_status is not AuthorizationStatus.AUTHORIZED:
        blockers.append(
            {
                "code": "usage_not_authorized",
                "message": f"Usage authorization is '{authorization_status.value}'; only "
                "'authorized' sources can be published.",
            }
        )
    elif not authorization_reference:
        blockers.append(
            {
                "code": "authorization_reference_missing",
                "message": "The manifest gives no supporting reference for the usage "
                "authorization.",
            }
        )
    return blockers


__all__ = ["ImportManifest", "parse_manifest", "publication_blockers"]
