"""Load and parse catalogue import files (CSV or JSON) into validated records.

Security and integrity rules:
- Only regular local ``.csv`` / ``.json`` files (no symlinks; inside the configured import
  root when set), size-checked before reading and read with a hard byte limit.
- Strict UTF-8 (an optional BOM is removed); NUL and other control characters are refused.
- CSV: comma-separated, header row required, only documented columns, no duplicates.
- JSON: ``{"schema_version": 1, "records": [...]}``; duplicate keys are refused.
- Values are kept verbatim (trimmed). Strength and pharmaceutical form text is never
  parsed; ingredient amounts must be explicit decimal numbers with a dot separator.
- GTINs are validated and canonicalized with the existing ``normalize_gtin``; search keys
  use the existing ``normalize_name``.

Errors are collected for every row and reported together, without echoing whole records.
"""

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BeforeValidator, Field, ValidationError, field_validator, model_validator

from app.models.enums import ProductStatus
from app.schemas.common import InputModel, Text32, Text100, Text255, Text500
from app.services.catalog_import.errors import (
    InvalidImportFileError,
    RecordValidationError,
    RowError,
)
from app.services.ingestion.errors import InvalidFileError
from app.services.ingestion.validation import resolve_input_path, safe_filename
from app.services.medications.identifiers import InvalidGTINError, normalize_gtin
from app.services.medications.normalization import normalize_name

ALLOWED_SUFFIXES = (".csv", ".json")
MAX_INGREDIENTS = 10
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_DECIMAL = re.compile(r"^[0-9]{1,14}(\.[0-9]{1,6})?$")

BASE_COLUMNS = (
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
)
REQUIRED_COLUMNS = ("brand_name", "strength", "pharmaceutical_form")
INGREDIENT_FIELDS = ("name", "amount", "unit", "basis")
INGREDIENT_COLUMNS = tuple(
    f"ingredient_{index}_{field}"
    for index in range(1, MAX_INGREDIENTS + 1)
    for field in INGREDIENT_FIELDS
)
ALLOWED_COLUMNS = frozenset(BASE_COLUMNS + INGREDIENT_COLUMNS)


@dataclass(frozen=True)
class LoadedFile:
    data: bytes
    sha256: str
    filename: str
    file_format: Literal["csv", "json"]


def load_file(path: Path, *, max_bytes: int, import_root: Path | None) -> LoadedFile:
    """Read a local import file safely (path rules shared with document ingestion)."""
    try:
        resolved = resolve_input_path(path, import_root, ALLOWED_SUFFIXES)
    except InvalidFileError as exc:
        raise InvalidImportFileError(str(exc)) from exc
    size = resolved.stat().st_size
    if size == 0:
        raise InvalidImportFileError("The file is empty.")
    if size > max_bytes:
        raise InvalidImportFileError(f"The file exceeds the maximum size of {max_bytes} bytes.")
    with resolved.open("rb") as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InvalidImportFileError(f"The file exceeds the maximum size of {max_bytes} bytes.")
    file_format: Literal["csv", "json"] = "csv" if resolved.suffix.lower() == ".csv" else "json"
    return LoadedFile(
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        filename=safe_filename(resolved.name),
        file_format=file_format,
    )


def load_manifest_bytes(path: Path, *, import_root: Path | None, max_bytes: int) -> bytes:
    try:
        resolved = resolve_input_path(path, import_root, (".json",))
    except InvalidFileError as exc:
        raise InvalidImportFileError(f"Manifest: {exc}") from exc
    if resolved.stat().st_size > max_bytes:
        raise InvalidImportFileError("The manifest file is too large.")
    with resolved.open("rb") as handle:
        return handle.read(max_bytes + 1)


def decode_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidImportFileError(
            f"The file is not valid UTF-8 (byte offset {exc.start}). Save it as UTF-8."
        ) from exc
    if "\x00" in text:
        raise InvalidImportFileError("The file contains NUL characters.")
    return text


# --- Record schema ---------------------------------------------------------------------------


def _blank_to_none(value: Any) -> Any:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _no_control_chars(value: Any) -> Any:
    if isinstance(value, str) and _CONTROL_CHARS.search(value):
        raise ValueError("control characters are not allowed")
    return value


Clean = BeforeValidator(_no_control_chars)
BlankAsNone = BeforeValidator(_blank_to_none)


class IngredientInput(InputModel):
    name: Annotated[Text255, Clean]
    # Explicit decimal number ("500", "2.5"); dot separator only, no expressions.
    amount: Annotated[Decimal | None, BlankAsNone] = None
    unit: Annotated[Text32 | None, BlankAsNone, Clean] = None
    concentration_basis: Annotated[Text100 | None, BlankAsNone, Clean] = None

    @field_validator("amount", mode="before")
    @classmethod
    def _strict_decimal(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, bool | float):
            raise ValueError('amount must be given as a decimal string, e.g. "2.5"')
        text = str(value).strip()
        if "," in text:
            raise ValueError("use '.' as the decimal separator (no thousands separators)")
        if not _DECIMAL.fullmatch(text):
            raise ValueError("amount must be a plain positive decimal number")
        try:
            amount = Decimal(text)
        except InvalidOperation as exc:  # pragma: no cover - guarded by the pattern
            raise ValueError("amount is not a number") from exc
        if amount <= 0:
            raise ValueError("amount must be greater than zero")
        return amount

    @model_validator(mode="after")
    def _amount_and_unit_together(self) -> Self:
        if (self.amount is None) != (self.unit is None):
            raise ValueError("amount and unit must be provided together")
        return self


class RecordInput(InputModel):
    brand_name: Annotated[Text255, Clean]
    strength: Annotated[Text255, Clean]
    pharmaceutical_form: Annotated[Text255, Clean]
    package_description: Annotated[Text500 | None, BlankAsNone, Clean] = None
    manufacturer: Annotated[Text255 | None, BlankAsNone, Clean] = None
    marketing_status: Annotated[ProductStatus | None, BlankAsNone] = None
    active_ingredients: list[IngredientInput] = Field(
        default_factory=list, max_length=MAX_INGREDIENTS
    )
    gtin: Annotated[str | None, BlankAsNone] = None
    gtin_evidence: Annotated[Text500 | None, BlankAsNone, Clean] = None
    source_product_reference: Annotated[Text255 | None, BlankAsNone, Clean] = None
    source_document_reference: Annotated[Text255 | None, BlankAsNone, Clean] = None

    @field_validator("gtin", mode="before")
    @classmethod
    def _canonical_gtin(cls, value: Any) -> Any:
        # Runs before the Annotated validators, so blank cells are handled here too.
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if not isinstance(value, str):
            raise ValueError("GTIN must be given as text (keep leading zeros)")
        try:
            return normalize_gtin(value)
        except InvalidGTINError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def _unique_ingredients(self) -> Self:
        keys = [normalize_name(item.name) for item in self.active_ingredients]
        if len(keys) != len(set(keys)):
            raise ValueError("an active ingredient may only be listed once per record")
        return self

    @property
    def normalized_brand_name(self) -> str:
        return normalize_name(self.brand_name)


@dataclass(frozen=True)
class ParsedRecord:
    row_number: int
    record: RecordInput
    sha256: str


def _amount_text(amount: Decimal | None) -> str | None:
    if amount is None:
        return None
    return format(amount.normalize(), "f")


def ingredients_payload(record: RecordInput) -> list[dict[str, Any]]:
    """JSON-serializable ingredient list (amounts as normalized decimal strings)."""
    return [
        {
            "name": item.name,
            "amount": _amount_text(item.amount),
            "unit": item.unit,
            "concentration_basis": item.concentration_basis,
        }
        for item in record.active_ingredients
    ]


def record_fingerprint(record: RecordInput) -> str:
    """SHA-256 of the normalized record; identical source data → identical fingerprint."""
    canonical = {
        "brand_name": record.brand_name,
        "manufacturer": record.manufacturer,
        "strength": record.strength,
        "pharmaceutical_form": record.pharmaceutical_form,
        "package_description": record.package_description,
        "marketing_status": record.marketing_status.value if record.marketing_status else None,
        "gtin": record.gtin,
        "gtin_evidence": record.gtin_evidence,
        "source_product_reference": record.source_product_reference,
        "source_document_reference": record.source_document_reference,
        "active_ingredients": sorted(
            ingredients_payload(record), key=lambda item: normalize_name(item["name"])
        ),
    }
    encoded = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# --- Format readers ----------------------------------------------------------------------------


def _csv_rows(text: str, max_records: int) -> list[tuple[int, dict[str, Any]]]:
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=",", strict=True)
    try:
        header = next(reader, None)
        if not header:
            raise InvalidImportFileError("The CSV file has no header row.")
        columns = [column.strip() for column in header]
        unknown = sorted(set(columns) - ALLOWED_COLUMNS)
        if unknown:
            shown = ", ".join(repr(column[:40]) for column in unknown[:5])
            raise InvalidImportFileError(f"Unknown CSV column(s): {shown}.")
        if len(columns) != len(set(columns)):
            raise InvalidImportFileError("Duplicate CSV column names.")
        missing = [column for column in REQUIRED_COLUMNS if column not in columns]
        if missing:
            raise InvalidImportFileError(f"Missing required CSV column(s): {', '.join(missing)}.")

        rows: list[tuple[int, dict[str, Any]]] = []
        for values in reader:
            if not values or all(not value.strip() for value in values):
                continue  # blank line
            if len(values) != len(columns):
                raise InvalidImportFileError(
                    f"CSV line {reader.line_num}: expected {len(columns)} fields, "
                    f"found {len(values)}."
                )
            if len(rows) >= max_records:
                raise InvalidImportFileError(f"The file has more than {max_records} records.")
            rows.append((len(rows) + 1, _csv_record(dict(zip(columns, values, strict=True)))))
    except csv.Error as exc:
        raise InvalidImportFileError(f"Malformed CSV (line {reader.line_num}): {exc}") from exc
    return rows


def _csv_record(row: dict[str, str]) -> dict[str, Any]:
    record: dict[str, Any] = {name: row.get(name) for name in BASE_COLUMNS if name in row}
    ingredients: list[dict[str, Any]] = []
    for index in range(1, MAX_INGREDIENTS + 1):
        cells = {
            field: (row.get(f"ingredient_{index}_{field}") or "").strip()
            for field in INGREDIENT_FIELDS
        }
        if not any(cells.values()):
            continue
        ingredients.append(
            {
                "name": cells["name"],
                "amount": cells["amount"] or None,
                "unit": cells["unit"] or None,
                "concentration_basis": cells["basis"] or None,
            }
        )
    record["active_ingredients"] = ingredients
    return record


def _json_rows(text: str, max_records: int) -> list[tuple[int, dict[str, Any]]]:
    try:
        payload = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise InvalidImportFileError(f"Malformed JSON (line {exc.lineno}).") from exc
    except ValueError as exc:
        raise InvalidImportFileError(str(exc)) from exc
    if not isinstance(payload, dict) or set(payload) != {"schema_version", "records"}:
        raise InvalidImportFileError(
            'The JSON file must be an object with exactly "schema_version" and "records".'
        )
    if payload["schema_version"] != 1:
        raise InvalidImportFileError("Unsupported JSON schema_version (expected 1).")
    records = payload["records"]
    if not isinstance(records, list):
        raise InvalidImportFileError('"records" must be a JSON array.')
    if len(records) > max_records:
        raise InvalidImportFileError(f"The file has more than {max_records} records.")
    rows: list[tuple[int, dict[str, Any]]] = []
    for index, item in enumerate(records, start=1):
        if not isinstance(item, dict):
            raise InvalidImportFileError(f"Record {index} is not a JSON object.")
        rows.append((index, _json_amounts_as_text(item)))
    return rows


def _json_amounts_as_text(item: dict[str, Any]) -> dict[str, Any]:
    ingredients = item.get("active_ingredients")
    if isinstance(ingredients, list):
        converted = []
        for ingredient in ingredients:
            # JSON numbers (parsed as Decimal / int) are converted to text so that the strict
            # decimal validator applies; booleans stay as they are and are rejected later.
            amount = ingredient.get("amount") if isinstance(ingredient, dict) else None
            if isinstance(amount, Decimal | int) and not isinstance(amount, bool):
                ingredient = {**ingredient, "amount": str(amount)}
            converted.append(ingredient)
        item = {**item, "active_ingredients": converted}
    return item


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def parse_records(loaded: LoadedFile, *, max_records: int) -> list[ParsedRecord]:
    """Parse and validate every record; raise RecordValidationError listing all problems."""
    text = decode_text(loaded.data)
    rows = (
        _csv_rows(text, max_records)
        if loaded.file_format == "csv"
        else _json_rows(text, max_records)
    )
    if not rows:
        raise InvalidImportFileError("The file contains no records.")

    parsed: list[ParsedRecord] = []
    errors: list[RowError] = []
    for row_number, raw in rows:
        try:
            record = RecordInput.model_validate(raw)
        except ValidationError as exc:
            for error in exc.errors():
                field = ".".join(str(part) for part in error["loc"]) or "record"
                errors.append(RowError(row_number, field, error["msg"]))
            continue
        parsed.append(ParsedRecord(row_number, record, record_fingerprint(record)))

    # One GTIN can identify only one product: a file assigning it twice is refused outright.
    first_row: dict[str, int] = {}
    for item in parsed:
        gtin = item.record.gtin
        if gtin is None:
            continue
        if gtin in first_row:
            errors.append(
                RowError(item.row_number, "gtin", f"duplicate GTIN (also in row {first_row[gtin]})")
            )
        else:
            first_row[gtin] = item.row_number
    if errors:
        raise RecordValidationError(sorted(errors, key=lambda error: error.row))
    return parsed
