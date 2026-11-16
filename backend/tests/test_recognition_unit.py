"""Unit tests for photo recognition (no database, no OCR engine).

Images are generated in memory; product records are transient, fictional ORM objects.
"""

import io
import struct
import zlib

import pytest
from PIL import Image

from app.models import (
    ActiveIngredient,
    Medication,
    MedicationProduct,
    ProductActiveIngredient,
    ProductStatus,
)
from app.services.recognition.errors import (
    ImageTooLargeError,
    InvalidImageError,
    UnsupportedImageError,
)
from app.services.recognition.images import ImageLimits, prepare_image
from app.services.recognition.ocr import OcrLine, OcrWord, parse_tsv, text_score
from app.services.recognition.ranking import assess, classify, rank
from app.services.recognition.text import (
    candidate_phrases,
    contains_name,
    contains_strength,
    normalize_lines,
    strengths_found,
)

LIMITS = ImageLimits(max_bytes=200_000, max_pixels=4_000_000, max_side=1600, min_side=32)


def _png(width: int = 400, height: int = 300, colour: int = 255, mode: str = "L") -> bytes:
    image = Image.new(mode, (width, height), colour)
    if mode == "L" and colour == 255:
        image.paste(0, (50, 50, 150, 100))  # some contrast
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg(width: int = 400, height: int = 300, exif_orientation: int | None = None) -> bytes:
    image = Image.new("RGB", (width, height), (255, 255, 255))
    image.paste((0, 0, 0), (10, 10, 60, 40))
    exif = Image.Exif()
    if exif_orientation:
        exif[0x0112] = exif_orientation
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


# --- Image validation --------------------------------------------------------------------------


def test_accepts_png_and_jpeg_and_produces_greyscale_png() -> None:
    prepared = prepare_image(_png(), "image/png", LIMITS)
    assert prepared.source_format == "PNG" and not prepared.blank
    assert prepared.png.startswith(b"\x89PNG")
    with Image.open(io.BytesIO(prepared.png)) as decoded:
        assert decoded.mode == "L"
    assert prepare_image(_jpeg(), "image/jpeg; charset=binary", LIMITS).source_format == "JPEG"


@pytest.mark.parametrize("content_type", [None, "", "image/gif", "application/pdf", "text/plain"])
def test_rejects_unsupported_declared_types(content_type: str | None) -> None:
    with pytest.raises(UnsupportedImageError):
        prepare_image(_png(), content_type, LIMITS)


def test_rejects_signature_mismatch() -> None:
    with pytest.raises(UnsupportedImageError):
        prepare_image(_png(), "image/jpeg", LIMITS)
    gif = b"GIF89a" + b"\x00" * 100
    with pytest.raises(UnsupportedImageError):
        prepare_image(gif, "image/png", LIMITS)


def test_rejects_empty_and_oversized_files() -> None:
    with pytest.raises(InvalidImageError) as exc_info:
        prepare_image(b"", "image/png", LIMITS)
    assert exc_info.value.code == "empty_image"
    with pytest.raises(ImageTooLargeError):
        prepare_image(b"\x89PNG\r\n\x1a\n" + b"\x00" * 300_000, "image/png", LIMITS)


def test_rejects_corrupted_and_truncated_images() -> None:
    data = _png()
    with pytest.raises(InvalidImageError):
        prepare_image(data[: len(data) // 2], "image/png", LIMITS)
    with pytest.raises(InvalidImageError):
        prepare_image(b"\x89PNG\r\n\x1a\n" + b"garbage" * 50, "image/png", LIMITS)
    jpeg = _jpeg()
    with pytest.raises(InvalidImageError):
        prepare_image(jpeg[:200], "image/jpeg", LIMITS)


def test_rejects_too_small_images() -> None:
    with pytest.raises(InvalidImageError) as exc_info:
        prepare_image(_png(20, 20), "image/png", LIMITS)
    assert exc_info.value.code == "image_too_small"


def _png_header_only(width: int, height: int) -> bytes:
    """A tiny PNG whose header claims huge dimensions (decompression-bomb shape)."""

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    data = zlib.compress(b"\x00" * 16)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data) + chunk(b"IEND", b"")
    )


def test_refuses_decompression_bombs_before_decoding() -> None:
    bomb = _png_header_only(30_000, 30_000)
    assert len(bomb) < 200
    with pytest.raises(InvalidImageError) as exc_info:
        prepare_image(bomb, "image/png", LIMITS)
    assert exc_info.value.code == "image_dimensions_too_large"


def test_downscales_large_and_upscales_small_images() -> None:
    limits = ImageLimits(max_bytes=5_000_000, max_pixels=40_000_000, max_side=1600, min_side=32)
    large = prepare_image(_png(3200, 1600), "image/png", limits)
    assert (large.width, large.height) == (1600, 800)
    assert (large.original_width, large.original_height) == (3200, 1600)
    small = prepare_image(_png(400, 300), "image/png", limits)
    assert max(small.width, small.height) == 800  # at most 2x


def test_applies_exif_orientation() -> None:
    rotated = prepare_image(_jpeg(400, 300, exif_orientation=6), "image/jpeg", LIMITS)
    assert rotated.width < rotated.height  # 90° rotation applied


def test_detects_blank_images() -> None:
    assert prepare_image(_png(colour=200), "image/png", LIMITS).blank


# --- OCR output parsing -------------------------------------------------------------------------

TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    "1\t1\t0\t0\t0\t0\t0\t0\t800\t600\t-1\t\n"
    "5\t1\t1\t1\t1\t1\t10\t20\t200\t40\t91.5\tKURGULİN\n"
    "5\t1\t1\t1\t2\t1\t10\t80\t60\t30\t96.2\t500\n"
    "5\t1\t1\t1\t2\t2\t80\t80\t50\t30\t93.0\tmg\n"
    "5\t1\t2\t1\t1\t1\t10\t200\t30\t30\t12.0\t~\n"
    "5\t1\t2\t1\t1\t2\t50\t200\t30\t30\t88.0\t+\n"
)


def test_parse_tsv_groups_words_into_lines_with_genuine_confidences() -> None:
    lines = parse_tsv(TSV)
    assert [line.text for line in lines] == ["KURGULİN", "500 mg", "~ +"]
    assert lines[1].words[0].confidence == pytest.approx(96.2)
    assert lines[1].bbox is not None and lines[1].bbox.width == 120
    # Low-confidence noise is kept for transparency but not used as evidence; "+" is usable.
    assert [word.usable for word in lines[2].words] == [False, True]


def test_text_score_prefers_confident_text() -> None:
    good = [OcrLine("KURGULİN", None, [OcrWord("KURGULİN", 95.0, None)])]
    noisy = [OcrLine("x y", None, [OcrWord("xy", 50.0, None)])]
    assert text_score(good) > text_score(noisy)


# --- Text normalization ------------------------------------------------------------------


def test_normalization_folds_turkish_and_uses_whole_words() -> None:
    text = normalize_lines(["ŞİMDİKURGU®", "Film Kaplı Tablet"])
    assert text.lines == ["simdikurgu®", "film kapli tablet"]
    assert contains_name(text, "Şimdikurgu")
    assert contains_name(text, "film kaplı tablet")
    assert not contains_name(text, "Şimdi")  # not a whole word
    assert not contains_name(normalize_lines(["Kurgulim"]), "Kurgulin")  # no fuzzy matching
    assert not contains_name(normalize_lines(["abc tablet"]), "abc")  # too short to be evidence


@pytest.mark.parametrize(
    ("lines", "strength", "expected"),
    [
        (["500 mg"], "500 mg", True),
        (["500mg"], "500 mg", True),
        (["1500 mg"], "500 mg", False),
        (["250 mg"], "50 mg", False),
        (["500 mg/5 ml"], "500 mg", False),
        (["500 mg/5 ml"], "500 mg/5 ml", True),
        (["250 mg + 125 mg"], "125 mg", False),
        (["250 mg + 125 mg"], "250 mg + 125 mg", True),
        (["200 mg * 50 mg"], "200 mg + 50 mg", True),  # "+" read as "*"
        (["200 mg * 50 mg"], "200 mg", False),
        (["2,5 mg"], "2.5 mg", True),
        (["Kurgulin"], "500 mg", False),
    ],
)
def test_strength_boundaries(lines: list[str], strength: str, expected: bool) -> None:
    assert contains_strength(normalize_lines(lines), strength) is expected


def test_strengths_found_and_phrases() -> None:
    text = normalize_lines(["KURGULİN 500 mg", "125 mg/5 ml şurup", "Demo Kombin Plus Forte Ek"])
    assert strengths_found(text) == ["500 mg", "125 mg/5 ml"]
    phrases = candidate_phrases(text)
    assert {"kurgulin", "kurgulin 500 mg", "demo kombin", "demo kombin plus forte"} <= phrases
    assert "demo kombin plus forte ek" not in phrases  # at most 4 words


# --- Evidence and classification ----------------------------------------------------------


def _product(brand: str, strength: str, form: str, ingredients: list[str], maker=None):
    medication = Medication(
        brand_name=brand, normalized_brand_name=brand.lower(), manufacturer=maker
    )
    return MedicationProduct(
        medication=medication,
        strength=strength,
        pharmaceutical_form=form,
        package_description=None,
        status=ProductStatus.ACTIVE,
        active_ingredients=[
            ProductActiveIngredient(active_ingredient=ActiveIngredient(name=name))
            for name in ingredients
        ],
    )


K250 = _product("Kurgulin", "250 mg", "film kaplı tablet", ["Fiktivol"])
K500 = _product("Kurgulin", "500 mg", "film kaplı tablet", ["Fiktivol"])
KSYR = _product("Kurgulin", "125 mg/5 ml", "şurup", ["Fiktivol"])
ALL = [K250, K500, KSYR]


def _run(lines: list[str]):
    text = normalize_lines(lines)
    ranked = rank([c for p in ALL if (c := assess(p, text)) is not None])
    return classify(ranked), ranked


def test_single_exact_candidate_is_matched_but_alternatives_remain() -> None:
    status, ranked = _run(["KURGULİN", "500 mg", "Film Kaplı Tablet"])
    assert status == "matched"
    assert ranked[0].product is K500 and ranked[0].level == "exact"
    assert {c.level for c in ranked[1:]} <= {"partial", "weak"}


def test_missing_strength_is_never_inferred() -> None:
    status, ranked = _run(["KURGULİN", "Film Kaplı Tablet"])
    assert status == "needs_confirmation"
    assert not any(c.evidence.strength for c in ranked)
    assert {c.product for c in ranked[:2]} == {K250, K500}  # form evidence ranks them first


def test_conflicting_strengths_need_confirmation() -> None:
    status, ranked = _run(["KURGULİN", "250 mg", "500 mg", "Film Kaplı Tablet"])
    assert status == "needs_confirmation"
    assert [c.level for c in ranked[:2]] == ["exact", "exact"]


def test_form_distinguishes_products() -> None:
    status, ranked = _run(["KURGULİN", "125 mg/5 ml", "Şurup"])
    assert status == "matched" and ranked[0].product is KSYR


def test_ingredient_only_evidence_is_partial_at_best() -> None:
    status, ranked = _run(["Fiktivol 500 mg", "Film Kaplı Tablet"])
    assert status == "needs_confirmation"
    assert ranked[0].product is K500 and ranked[0].level == "partial"
    assert not ranked[0].evidence.brand


def test_unrelated_text_gives_no_candidates() -> None:
    assert _run(["Bilinmezol 10 mg tablet"]) == ("not_recognized", [])
    assert _run([]) == ("not_recognized", [])
