"""Unit tests (no database) for catalogue import parsing, manifests and report safety.

All data is fictional (see tests/fixtures/catalog_files.py).
"""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.models.enums import AuthorizationStatus, SourceType
from app.services.catalog_import.errors import (
    InvalidImportFileError,
    ManifestError,
    RecordValidationError,
)
from app.services.catalog_import.manifest import parse_manifest, publication_blockers
from app.services.catalog_import.parsing import load_file, parse_records, record_fingerprint
from app.services.catalog_import.report import csv_safe, write_report_csv
from tests.fixtures.catalog_files import (
    DEMO_CSV,
    DEMO_MANIFEST,
    fictional_gtin,
    manifest,
    record,
    to_csv,
    to_json,
)

LIMIT = 1024 * 1024


def _parse(tmp_path: Path, content: str | bytes, suffix: str = ".csv", max_records: int = 100):
    path = tmp_path / f"data{suffix}"
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return parse_records(
        load_file(path, max_bytes=LIMIT, import_root=None), max_records=max_records
    )


def _errors(
    tmp_path: Path, content: str | bytes, suffix: str = ".csv"
) -> list[tuple[int, str, str]]:
    with pytest.raises(RecordValidationError) as exc_info:
        _parse(tmp_path, content, suffix)
    return [(e.row, e.field, e.message) for e in exc_info.value.errors]


# --- Formats ---------------------------------------------------------------------------------


def test_demo_package_is_consistent_and_parses() -> None:
    data = DEMO_CSV.read_bytes()
    parsed_manifest = parse_manifest(DEMO_MANIFEST.read_bytes())
    assert parsed_manifest.source.sha256 == hashlib.sha256(data).hexdigest()
    assert parsed_manifest.is_fictional
    records = parse_records(load_file(DEMO_CSV, max_bytes=LIMIT, import_root=None), max_records=10)
    assert [r.record.brand_name for r in records] == [
        "Pilotamin",
        "Pilotamin",
        "Şimdikombin",
        "Örnekşurup",
    ]
    combination = records[2].record
    assert combination.strength == "250 mg + 125 mg"  # verbatim, never parsed
    assert [(i.name, i.amount) for i in combination.active_ingredients] == [
        ("Kurgamid", Decimal("250")),
        ("Demovit", Decimal("125")),
    ]
    assert records[0].record.gtin == "02000001000014"  # canonical GTIN-14


def test_csv_and_json_produce_identical_records(tmp_path: Path) -> None:
    items = [
        record(gtin=fictional_gtin(1), gtin_evidence="Kanıt 1"),
        record(
            "Çokluzin",
            "200 mg + 50 mg",
            active_ingredients=[
                {
                    "name": "Demozin",
                    "amount": "200",
                    "unit": "mg",
                    "concentration_basis": "1 tablet",
                },
                {
                    "name": "Örnekamid",
                    "amount": "50",
                    "unit": "mg",
                    "concentration_basis": "1 tablet",
                },
            ],
        ),
    ]
    from_csv = _parse(tmp_path, to_csv(items), ".csv")
    from_json = _parse(tmp_path, to_json(items), ".json")
    assert [r.sha256 for r in from_csv] == [r.sha256 for r in from_json]
    assert len(from_csv[1].record.active_ingredients) == 2


def test_turkish_characters_and_utf8_bom(tmp_path: Path) -> None:
    content = "﻿" + to_csv([record("İğneşüç", manufacturer="Çalışkan Öğe Ltd. (kurgusal)")])
    parsed = _parse(tmp_path, content)
    assert parsed[0].record.brand_name == "İğneşüç"
    assert parsed[0].record.normalized_brand_name == "ignesuc"  # existing normalize_name


def test_fingerprint_ignores_ingredient_order_but_not_values(tmp_path: Path) -> None:
    a = _parse(
        tmp_path,
        to_json(
            [
                record(
                    active_ingredients=[
                        {"name": "A-kurgu", "amount": "1", "unit": "mg"},
                        {"name": "B-kurgu", "amount": "2", "unit": "mg"},
                    ]
                )
            ]
        ),
        ".json",
    )[0]
    b = _parse(
        tmp_path,
        to_json(
            [
                record(
                    active_ingredients=[
                        {"name": "B-kurgu", "amount": "2.0", "unit": "mg"},
                        {"name": "A-kurgu", "amount": "1", "unit": "mg"},
                    ]
                )
            ]
        ),
        ".json",
    )[0]
    assert a.sha256 == b.sha256 == record_fingerprint(a.record)
    c = _parse(tmp_path, to_json([record(strength="6 mg")]), ".json")[0]
    assert c.sha256 != a.sha256


# --- Encoding and malformed input ---------------------------------------------------------------


def test_rejects_non_utf8_and_nul(tmp_path: Path) -> None:
    latin = to_csv([record("Şekerin")]).encode("cp1254")
    with pytest.raises(InvalidImportFileError, match="UTF-8"):
        _parse(tmp_path, latin)
    with pytest.raises(InvalidImportFileError, match="NUL"):
        _parse(tmp_path, to_csv([record()]).replace("Testamin", "Test\x00amin"))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty"),
        ("brand_name,strength\nX,1 mg\n", "pharmaceutical_form"),
        ("brand_name,strength,pharmaceutical_form,secret\nX,1,t,y\n", "Unknown CSV column"),
        ("brand_name,brand_name,strength,pharmaceutical_form\nX,X,1,t\n", "Duplicate CSV"),
        ("brand_name,strength,pharmaceutical_form\nX,1 mg\n", "expected 3 fields"),
        ('brand_name,strength,pharmaceutical_form\n"X,1 mg,t\n', "Malformed CSV"),
        ("brand_name,strength,pharmaceutical_form\n", "no records"),
    ],
)
def test_malformed_csv(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(InvalidImportFileError, match=message):
        _parse(tmp_path, content)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("[1, 2]", "exactly"),
        ('{"schema_version": 2, "records": []}', "schema_version"),
        ('{"schema_version": 1, "records": {}}', "array"),
        ('{"schema_version": 1, "records": [1]}', "not a JSON object"),
        ('{"schema_version": 1, "records": [], "x": 1}', "exactly"),
        ('{"schema_version": 1, "schema_version": 1, "records": []}', "Duplicate JSON key"),
        ('{"schema_version": 1, "records": [', "Malformed JSON"),
    ],
)
def test_malformed_json(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(InvalidImportFileError, match=message):
        _parse(tmp_path, content, ".json")


def test_size_and_record_limits(tmp_path: Path) -> None:
    path = tmp_path / "big.csv"
    path.write_text(to_csv([record(f"Kurgu{i}") for i in range(50)]), encoding="utf-8")
    with pytest.raises(InvalidImportFileError, match="maximum size"):
        load_file(path, max_bytes=100, import_root=None)
    with pytest.raises(InvalidImportFileError, match="more than 10 records"):
        parse_records(load_file(path, max_bytes=LIMIT, import_root=None), max_records=10)


def test_unsafe_paths(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.csv"
    outside.write_text(to_csv([record()]), encoding="utf-8")
    with pytest.raises(InvalidImportFileError, match="outside the configured import directory"):
        load_file(root / ".." / "outside.csv", max_bytes=LIMIT, import_root=root)
    other = tmp_path / "data.txt"
    other.write_text("x", encoding="utf-8")
    with pytest.raises(InvalidImportFileError, match=r"\.csv or \.json"):
        load_file(other, max_bytes=LIMIT, import_root=None)
    with pytest.raises(InvalidImportFileError, match="not found"):
        load_file(tmp_path / "missing.csv", max_bytes=LIMIT, import_root=None)


# --- Record validation --------------------------------------------------------------------------


def test_invalid_gtins_are_rejected_with_row_numbers(tmp_path: Path) -> None:
    bad_check = fictional_gtin(1)[:-1] + str((int(fictional_gtin(1)[-1]) + 1) % 10)
    errors = _errors(
        tmp_path,
        to_csv(
            [
                record(gtin=fictional_gtin(1), gtin_evidence="ok"),
                record("Kurgu2", gtin=bad_check),
                record("Kurgu3", gtin="20000-0001"),
                record("Kurgu4", gtin="123"),
            ]
        ),
    )
    assert [(row, field) for row, field, _ in errors] == [(2, "gtin"), (3, "gtin"), (4, "gtin")]
    assert "check digit" in errors[0][2]


def test_json_gtin_must_be_text(tmp_path: Path) -> None:
    errors = _errors(tmp_path, to_json([record(gtin=2000001000014)]), ".json")
    assert errors[0][1] == "gtin" and "text" in errors[0][2]


@pytest.mark.parametrize(
    ("ingredient", "message"),
    [
        ({"name": "X-kurgu", "amount": "2,5", "unit": "mg"}, "decimal separator"),
        ({"name": "X-kurgu", "amount": "5-10", "unit": "mg"}, "plain positive decimal"),
        ({"name": "X-kurgu", "amount": "0", "unit": "mg"}, "greater than zero"),
        ({"name": "X-kurgu", "amount": "5"}, "together"),
        ({"name": "", "amount": "5", "unit": "mg"}, "at least 1 character"),
    ],
)
def test_strict_ingredient_amounts(tmp_path: Path, ingredient: dict, message: str) -> None:
    errors = _errors(tmp_path, to_json([record(active_ingredients=[ingredient])]), ".json")
    assert any(message in text for _, _, text in errors), errors


def test_json_float_amount_is_converted_exactly(tmp_path: Path) -> None:
    content = (
        '{"schema_version": 1, "records": [{"brand_name": "Kurgu", "strength": "2.5 mg",'
        ' "pharmaceutical_form": "tablet", "active_ingredients": [{"name": "Kurgazol",'
        ' "amount": 2.5, "unit": "mg"}]}]}'
    )
    parsed = _parse(tmp_path, content, ".json")
    assert parsed[0].record.active_ingredients[0].amount == Decimal("2.5")


def test_record_level_rules(tmp_path: Path) -> None:
    errors = _errors(
        tmp_path,
        to_json(
            [
                record(active_ingredients=[{"name": "Aynı"}, {"name": "AYNI"}]),
                record("Kurgu2", strength=""),
                record("Kurgu3\x07"),
                record("Kurgu4", marketing_status="unknown"),
                {**record("Kurgu5"), "unexpected": "x"},
            ]
        ),
        ".json",
    )
    fields = {(row, field) for row, field, _ in errors}
    assert (1, "record") in fields or any(row == 1 for row, _, _ in errors)
    assert (2, "strength") in fields
    assert (3, "brand_name") in fields
    assert (4, "marketing_status") in fields
    assert (5, "unexpected") in fields


# --- Manifest ---------------------------------------------------------------------------------


def _manifest_bytes(**overrides) -> bytes:
    data = manifest(batch_id="TEST-001", filename="a.csv", sha256="a" * 64)
    for key, value in overrides.items():
        if key.startswith("source_"):
            data["source"][key.removeprefix("source_")] = value
        elif key.startswith("auth_"):
            data["authorization"][key.removeprefix("auth_")] = value
        else:
            data[key] = value
    return json.dumps(data).encode("utf-8")


def test_manifest_valid_and_sha_normalized() -> None:
    parsed = parse_manifest(_manifest_bytes(source_sha256="A" * 64))
    assert parsed.source.sha256 == "a" * 64


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"batch_id": "x"}, "batch_id"),
        ({"batch_id": "../etc"}, "batch_id"),
        ({"operator": ""}, "operator"),
        ({"source_organization": ""}, "organization"),
        ({"source_sha256": "zz"}, "sha256"),
        ({"source_url": "ftp://example.invalid/x"}, "url"),
        ({"source_acquired_on": "2999-01-01"}, "future"),
        ({"source_type": "scraped"}, "type"),
        ({"auth_status": "authorized"}, "not_applicable"),  # fictional must be not_applicable
        ({"schema_version": 2}, "schema_version"),
        ({"extra": 1}, "extra"),
    ],
)
def test_manifest_rejections(overrides: dict, message: str) -> None:
    with pytest.raises(ManifestError, match=message):
        parse_manifest(_manifest_bytes(**overrides))


def test_manifest_rejects_non_json_and_duplicates() -> None:
    with pytest.raises(ManifestError, match="UTF-8"):
        parse_manifest(b"\xff\xfe")
    with pytest.raises(ManifestError, match="Duplicate"):
        parse_manifest(b'{"schema_version": 1, "schema_version": 1}')


def test_publication_blockers() -> None:
    def codes(**kwargs) -> list[str]:
        defaults = {
            "source_type": SourceType.LICENSED_DATASET,
            "authorization_status": AuthorizationStatus.AUTHORIZED,
            "authorization_reference": "Lisans no. KURGU-1",
            "allow_fictional_publication": False,
        }
        return [b["code"] for b in publication_blockers(**{**defaults, **kwargs})]

    assert codes() == []
    assert codes(authorization_status=AuthorizationStatus.PENDING) == ["usage_not_authorized"]
    assert codes(authorization_reference=None) == ["authorization_reference_missing"]
    fictional = {
        "source_type": SourceType.FICTIONAL_TEST,
        "authorization_status": AuthorizationStatus.NOT_APPLICABLE,
    }
    assert codes(**fictional) == ["fictional_publication_disabled"]
    assert codes(**fictional, allow_fictional_publication=True) == []


# --- Report safety -----------------------------------------------------------------------------


FULLWIDTH_EQUALS = chr(0xFF1D)


@pytest.mark.parametrize(
    "value", ["=HYPERLINK(1)", "+1", "-1", "@SUM(A1)", "\tx", FULLWIDTH_EQUALS + "1"]
)
def test_csv_formula_injection_is_neutralized(value: str) -> None:
    assert csv_safe(value) == "'" + value


def test_report_csv_is_written_safely(tmp_path: Path) -> None:
    target = tmp_path / "report.csv"
    write_report_csv([{"row": 1, "brand_name": "=cmd|' /C calc'!A0"}], target, force=False)
    content = target.read_text(encoding="utf-8")
    assert "\"'=cmd" in content
    with pytest.raises(Exception, match="exists"):
        write_report_csv([], target, force=False)
    write_report_csv([], target, force=True)
