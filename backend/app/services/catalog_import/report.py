"""Review report export (CSV) with spreadsheet formula-injection protection."""

import csv
from pathlib import Path
from typing import Any

from app.services.catalog_import.errors import CatalogImportError

# Cells starting with these characters may be executed as formulas by spreadsheet software
# (ASCII = + - @, tab, carriage return, line feed and their full-width variants).
_FORMULA_PREFIXES = tuple(
    chr(code) for code in (0x3D, 0x2B, 0x2D, 0x40, 0x09, 0x0D, 0x0A, 0xFF1D, 0xFF0B, 0xFF0D, 0xFF20)
)

REPORT_COLUMNS = (
    "row",
    "brand_name",
    "strength",
    "pharmaceutical_form",
    "package_description",
    "manufacturer",
    "gtin",
    "match_status",
    "review_status",
    "issues",
    "changed_fields",
    "matched_product_id",
    "published_product_id",
)


def csv_safe(value: Any) -> str:
    """Render a cell value; neutralize anything a spreadsheet could treat as a formula."""
    text = "" if value is None else str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def write_report_csv(rows: list[dict[str, Any]], target: Path, *, force: bool) -> None:
    if target.is_symlink():
        raise CatalogImportError(
            "The report path must not be a symbolic link.", code="invalid_output"
        )
    if not target.parent.is_dir():
        raise CatalogImportError("The output directory does not exist.", code="invalid_output")
    try:
        with target.open("w" if force else "x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, quoting=csv.QUOTE_ALL, lineterminator="\n")
            writer.writerow(REPORT_COLUMNS)
            for row in rows:
                writer.writerow([csv_safe(row.get(column)) for column in REPORT_COLUMNS])
    except FileExistsError as exc:
        raise CatalogImportError(
            "The output file exists; use --force to overwrite.", code="invalid_output"
        ) from exc
