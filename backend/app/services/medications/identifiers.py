"""GS1 GTIN validation and normalization.

Accepted inputs: GTIN-8, GTIN-12 (UPC-A), GTIN-13 (EAN-13) and GTIN-14, digits only.
Values are normalized to 14 digits by left-padding with zeros, which is the canonical
GS1 representation used in DataMatrix codes (AI 01). The check digit is verified.
"""

import re

_DIGITS = re.compile(r"^[0-9]+$")
_VALID_LENGTHS = frozenset({8, 12, 13, 14})


class InvalidGTINError(ValueError):
    """Raised when a value is not a well-formed GTIN."""


def gtin_check_digit(body: str) -> int:
    """GS1 mod-10 check digit for the digits preceding the check digit."""
    total = sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(body[::-1]))
    return (10 - total % 10) % 10


def normalize_gtin(value: str) -> str:
    """Validate a GTIN and return it as GTIN-14.

    >>> normalize_gtin("2000000000008")
    '02000000000008'
    """
    candidate = value.strip()
    if not _DIGITS.fullmatch(candidate):
        raise InvalidGTINError("GTIN must contain digits only.")
    if len(candidate) not in _VALID_LENGTHS:
        raise InvalidGTINError("GTIN must have 8, 12, 13 or 14 digits.")
    if gtin_check_digit(candidate[:-1]) != int(candidate[-1]):
        raise InvalidGTINError("GTIN check digit is invalid.")
    return candidate.zfill(14)
