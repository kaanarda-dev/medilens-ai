"""Unit tests for name normalization and GTIN validation (no database)."""

import pytest

from app.services.medications.identifiers import InvalidGTINError, gtin_check_digit, normalize_gtin
from app.services.medications.normalization import normalize_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Parasetamol", "parasetamol"),
        ("  PARASETAMOL  ", "parasetamol"),
        ("İBUPROFEN", "ibuprofen"),
        ("IBUPROFEN", "ibuprofen"),
        ("ıbuprofen", "ibuprofen"),
        ("Kurgulin   Şurup", "kurgulin surup"),
        ("ÇĞÖŞÜ çğöşü", "cgosu cgosu"),
        ("Café", "cafe"),
    ],
)
def test_normalize_name(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_turkish_and_latin_spellings_share_a_key() -> None:
    assert normalize_name("Örnekamid") == normalize_name("ORNEKAMID") == normalize_name("örnekamid")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2000000000008", "02000000000008"),  # GTIN-13 (EAN-13)
        ("02000000000008", "02000000000008"),  # GTIN-14
        ("20000004", "00000020000004"),  # GTIN-8
        ("036000291452", "00036000291452"),  # GTIN-12 (UPC-A, GS1 documentation example)
        (" 2000000000008 ", "02000000000008"),  # surrounding whitespace
    ],
)
def test_normalize_gtin_accepts_valid_values(raw: str, expected: str) -> None:
    assert normalize_gtin(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("2000000000009", "check digit"),
        ("200000000000", "check digit"),  # 12 digits, wrong check digit
        ("12345", "8, 12, 13 or 14"),
        ("200000000000000", "8, 12, 13 or 14"),
        ("20000000000A8", "digits only"),
        ("2000-0000-0008", "digits only"),
        ("٢٠٠٠٠٠٠٠٠٠٠٠٨", "digits only"),  # non-ASCII digits are rejected
        ("", "digits only"),
    ],
)
def test_normalize_gtin_rejects_invalid_values(raw: str, message: str) -> None:
    with pytest.raises(InvalidGTINError, match=message):
        normalize_gtin(raw)


def test_gtin_check_digit_matches_gs1_example() -> None:
    # GS1 published example: 629104150021 + check digit 3
    assert gtin_check_digit("629104150021") == 3
