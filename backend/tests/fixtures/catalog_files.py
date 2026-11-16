"""Deterministic, EXPLICITLY FICTIONAL catalogue import files for tests.

All brands, manufacturers, ingredients and references are invented. GTINs use the GS1
restricted-circulation prefix "20" (never assigned to products in open trade) and are
computed with valid check digits only so that the syntax checks pass.
"""

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.medications.identifiers import gtin_check_digit

FIXTURE_DIR = Path(__file__).parent / "catalog_import"
DEMO_CSV = FIXTURE_DIR / "fictional_products.csv"
DEMO_MANIFEST = FIXTURE_DIR / "fictional_products.manifest.json"
FICTIONAL_ORGANIZATION = "Kurgusal Kaynak Kurumu (fictional — not a real organization)"
MAKER = "Test Kurgu Laboratuvarı (kurgusal)"


def fictional_gtin(serial: int) -> str:
    """A syntactically valid, fictional EAN-13 with the restricted prefix 20."""
    body = f"20000099{serial:04d}"
    return body + str(gtin_check_digit(body))


def record(brand: str = "Testamin", strength: str = "5 mg", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "brand_name": brand,
        "strength": strength,
        "pharmaceutical_form": "tablet",
        "package_description": "30 tablet",
        "manufacturer": MAKER,
        "marketing_status": "active",
        "active_ingredients": [
            {
                "name": "Testazol",
                "amount": (strength.split() or ["1"])[0],
                "unit": "mg",
                "concentration_basis": "1 tablet",
            }
        ],
    }
    base.update(overrides)
    return {key: value for key, value in base.items() if value is not None}


def to_csv(records: list[dict[str, Any]]) -> str:
    columns = [
        "brand_name",
        "strength",
        "pharmaceutical_form",
        "package_description",
        "manufacturer",
        "marketing_status",
        "gtin",
        "gtin_evidence",
        "source_product_reference",
        "source_document_reference",
    ]
    max_ingredients = max((len(r.get("active_ingredients", [])) for r in records), default=0)
    for index in range(1, max_ingredients + 1):
        columns += [f"ingredient_{index}_{field}" for field in ("name", "amount", "unit", "basis")]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for item in records:
        row = {key: item.get(key, "") for key in columns[:10]}
        for index, ingredient in enumerate(item.get("active_ingredients", []), start=1):
            row[f"ingredient_{index}_name"] = ingredient.get("name") or ""
            row[f"ingredient_{index}_amount"] = ingredient.get("amount") or ""
            row[f"ingredient_{index}_unit"] = ingredient.get("unit") or ""
            row[f"ingredient_{index}_basis"] = ingredient.get("concentration_basis") or ""
        writer.writerow([row.get(column, "") for column in columns])
    return buffer.getvalue()


def to_json(records: list[dict[str, Any]]) -> str:
    return json.dumps({"schema_version": 1, "records": records}, ensure_ascii=False, indent=2)


def manifest(
    *,
    batch_id: str,
    filename: str,
    sha256: str,
    source_type: str = "fictional_test",
    authorization_status: str = "not_applicable",
    authorization_reference: str | None = "Kurgusal veri (test).",
    organization: str = FICTIONAL_ORGANIZATION,
    **overrides: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "batch_id": batch_id,
        "operator": "Test Operatörü (kurgusal)",
        "source": {
            "organization": organization,
            "title": "Kurgusal test listesi",
            "url": "https://example.invalid/kurgusal/liste",
            "publication_date": "2026-01-15",
            "type": source_type,
            "acquired_on": "2026-11-16",
            "original_filename": filename,
            "sha256": sha256,
        },
        "authorization": {"status": authorization_status, "reference": authorization_reference},
        "notes": "Kurgusal test verisi.",
    }
    data.update(overrides)
    return data


@dataclass(frozen=True)
class BatchFiles:
    data: Path
    manifest: Path
    sha256: str


def write_batch(
    directory: Path,
    records: list[dict[str, Any]] | None = None,
    *,
    batch_id: str = "TEST-BATCH-001",
    fmt: str = "csv",
    raw: bytes | None = None,
    name: str | None = None,
    **manifest_options: Any,
) -> BatchFiles:
    """Write a data file and a matching manifest (checksum computed automatically)."""
    filename = name or f"{batch_id.lower()}.{fmt}"
    if raw is None:
        text = to_csv(records or []) if fmt == "csv" else to_json(records or [])
        raw = text.encode("utf-8")
    data_path = directory / filename
    data_path.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    manifest_path = directory / f"{filename}.manifest.json"
    manifest_path.write_text(
        json.dumps(
            manifest(batch_id=batch_id, filename=filename, sha256=sha, **manifest_options),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return BatchFiles(data_path, manifest_path, sha)
