"""Deterministic, synthetic PDF fixtures for ingestion tests.

The PDFs contain only:
- the structural headings of the KÜB / KT templates (section titles, no guidance), and
- obviously synthetic placeholder text ("Sentetik test metnidir; tıbbi bilgi içermez.").

They describe the fictional products of ``fictional_catalog.py`` and contain no real
medication information. Text uses the standard Helvetica font with a custom encoding so
that Turkish letters (ş, ğ, ı, İ, ...) are embedded as real glyphs and round-trip through
text extraction.
"""

import io
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

SYNTHETIC_BODY = "Sentetik test metnidir; tıbbi bilgi içermez."
TURKISH_SAMPLE = "Çağrı ışığı göğe ılık şekilde üşüdü: İĞÜŞÖÇ ığüşöç."
FICTIONAL_HOLDER = "Kurgusal İlaç Laboratuvarları (fictional)"

_GLYPHS = {
    "ş": "scedilla",
    "Ş": "Scedilla",
    "ğ": "gbreve",
    "Ğ": "Gbreve",
    "ı": "dotlessi",
    "İ": "Idotaccent",
    "ç": "ccedilla",
    "Ç": "Ccedilla",
    "ö": "odieresis",
    "Ö": "Odieresis",
    "ü": "udieresis",
    "Ü": "Udieresis",
    "—": "emdash",
}
_CODES = {char: 128 + index for index, char in enumerate(_GLYPHS)}
_FONT = DictionaryObject(
    {
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Encoding"),
                NameObject("/BaseEncoding"): NameObject("/WinAnsiEncoding"),
                NameObject("/Differences"): ArrayObject(
                    [NumberObject(128)] + [NameObject(f"/{name}") for name in _GLYPHS.values()]
                ),
            }
        ),
    }
)


def _encode(text: str) -> bytes:
    out = bytearray()
    for char in text:
        if char in _CODES:
            out.append(_CODES[char])
        elif char in "()\\":
            out += b"\\" + char.encode("ascii")
        elif 32 <= ord(char) < 127:
            out += char.encode("ascii")
        else:
            raise ValueError(f"Character {char!r} is not supported by the PDF test factory.")
    return bytes(out)


def build_pdf(pages: list[list[str]], *, encrypt_password: str | None = None) -> bytes:
    """One PDF page per list of lines (an empty list gives a page without any text)."""
    writer = PdfWriter()
    for lines in pages:
        page = writer.add_blank_page(width=595, height=842)
        if not lines:
            continue
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): _FONT})}
        )
        operations = b" ".join(b"(" + _encode(line) + b") Tj T*" for line in lines)
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 10 Tf 13 TL 50 800 Td " + operations + b" ET")
        page.replace_contents(stream)
    if encrypt_password is not None:
        writer.encrypt(user_password=encrypt_password, algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def write_pdf(path: Path, pages: list[list[str]], *, encrypt_password: str | None = None) -> Path:
    path.write_bytes(build_pdf(pages, encrypt_password=encrypt_password))
    return path


# --- Synthetic KÜB / KT layouts ------------------------------------------------------------


def kub_pages(
    *,
    brand: str = "KURGULİN",
    strength: str = "500 mg",
    form: str = "film kaplı tablet",
    holder: str = FICTIONAL_HOLDER,
    omit: tuple[str, ...] = (),
    title: str = "KISA ÜRÜN BİLGİSİ",
) -> list[list[str]]:
    """A two-page synthetic KÜB. ``omit`` drops whole numbered sections (e.g. ("3",))."""
    blocks: list[tuple[str, list[str]]] = [
        ("1", ["1. BEŞERİ TIBBİ ÜRÜNÜN ADI", f"{brand} {strength} {form}"]),
        ("2", ["2. KALİTATİF VE KANTİTATİF BİLEŞİM", "Etkin madde: Fiktivol (sentetik)"]),
        ("3", ["3. FARMASÖTİK FORM", f"{form[0].upper()}{form[1:]}.", SYNTHETIC_BODY]),
        ("4", ["4. KLİNİK ÖZELLİKLER"]),
        ("4.1", ["4.1 Terapötik endikasyonlar", SYNTHETIC_BODY, TURKISH_SAMPLE]),
        ("4.2", ["4.2 Pozoloji ve uygulama şekli", SYNTHETIC_BODY]),
        ("page-break", []),
        ("4.3", ["4.3 Kontrendikasyonlar", SYNTHETIC_BODY]),
        ("5", ["5. FARMAKOLOJİK ÖZELLİKLER", SYNTHETIC_BODY]),
        ("6", ["6. FARMASÖTİK ÖZELLİKLER", SYNTHETIC_BODY]),
        ("7", ["7. RUHSAT SAHİBİ", holder]),
        ("8", ["8. RUHSAT NUMARASI", "000/00 (sentetik)"]),
        ("9", ["9. İLK RUHSAT TARİHİ/RUHSAT YENİLEME TARİHİ", "İlk ruhsat: 01.01.2020"]),
        ("10", ["10. KÜB'ÜN YENİLENME TARİHİ", "15.03.2025"]),
    ]
    pages: list[list[str]] = [[title, ""]] if title else [[]]
    for key, lines in blocks:
        if key == "page-break":
            pages[-1].append("1/2")  # footer page number (removed by extraction)
            pages.append([])
            continue
        if key in omit or key.split(".")[0] in omit:
            continue
        pages[-1].extend(lines)
    pages[-1].append("2/2")
    return pages


def kt_pages(
    *,
    brand: str = "KURGULİN",
    strength: str = "500 mg",
    form: str = "film kaplı tablet",
    holder: str = FICTIONAL_HOLDER,
    with_toc: bool = True,
    omit: tuple[str, ...] = (),
) -> list[list[str]]:
    """A two-page synthetic KT with the five standard headings (and a table of contents)."""
    headings = {
        "1": f"1. {brand} nedir ve ne için kullanılır?",
        "2": f"2. {brand}'i kullanmadan önce dikkat edilmesi gerekenler",
        "3": f"3. {brand} nasıl kullanılır?",
        "4": "4. Olası yan etkiler nelerdir?",
        "5": f"5. {brand}'in saklanması",
    }
    first = ["KULLANMA TALİMATI", f"{brand} {strength} {form}", "Etkin madde: Fiktivol (sentetik)"]
    if with_toc:
        first += ["Bu Kullanma Talimatında:", *headings.values(), "başlıkları yer almaktadır."]
    body = {key: [heading, SYNTHETIC_BODY] for key, heading in headings.items()}
    body["2"].append(TURKISH_SAMPLE)
    page_one = first + [line for key in ("1",) if key not in omit for line in body[key]]
    page_two = [line for key in ("2", "3", "4", "5") if key not in omit for line in body[key]]
    page_two += [
        f"Ruhsat sahibi: {holder}",
        "Bu kullanma talimatı 15.03.2025 tarihinde onaylanmıştır.",
    ]
    return [page_one, page_two]


def neutral_pages() -> list[list[str]]:
    """Text without KÜB/KT titles or template headings (ambiguous classification)."""
    return [["Sentetik belge", "KURGULİN 500 mg film kaplı tablet", SYNTHETIC_BODY * 6]]
