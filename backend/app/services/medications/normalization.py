"""Search-key normalization for medication and ingredient names.

Produces a stable, case- and accent-insensitive key so that "PARASETAMOL", "Parasetamol"
and "parasetamol " all match. Turkish letters are folded to ASCII explicitly because
Python's default lower-casing maps "I" to "i" and "İ" to "i̇" (with a combining dot),
which would make Turkish and Latin spellings of the same name diverge.
"""

import re
import unicodedata

_TURKISH_FOLD = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
    }
)
_WHITESPACE = re.compile(r"\s+")


def normalize_name(value: str) -> str:
    """Return the normalized search key for a brand or ingredient name.

    >>> normalize_name("  İBUPROFEN  ")
    'ibuprofen'
    >>> normalize_name("Kurgulin   Şurup")
    'kurgulin surup'
    """
    folded = value.translate(_TURKISH_FOLD)
    decomposed = unicodedata.normalize("NFKD", folded)
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _WHITESPACE.sub(" ", without_marks).strip().casefold()
