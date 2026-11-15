"""Unit tests for ingestion stages A-E (no database). Synthetic PDFs only."""

import hashlib
import os
import uuid
from pathlib import Path

import pytest

from app.models import DocumentType, Medication, MedicationProduct, ProductStatus
from app.services.ingestion.classification import classify, resolve_document_type
from app.services.ingestion.errors import ClassificationError, InvalidFileError
from app.services.ingestion.extraction import Line, extract_text
from app.services.ingestion.matching import ProductEvidence, check_product, extract_evidence
from app.services.ingestion.sections import extract_sections
from app.services.ingestion.validation import (
    FileLimits,
    read_pdf_file,
    safe_filename,
    validate_pdf_bytes,
)
from tests.fixtures.pdf_factory import (
    FICTIONAL_HOLDER,
    SYNTHETIC_BODY,
    TURKISH_SAMPLE,
    build_pdf,
    kt_pages,
    kub_pages,
    neutral_pages,
    write_pdf,
)

LIMITS = FileLimits(max_bytes=5 * 1024 * 1024, max_pages=50)


def _extract(pages: list[list[str]]):
    return extract_text(validate_pdf_bytes(build_pdf(pages), filename="t.pdf", limits=LIMITS))


# --- Stage A: validation --------------------------------------------------------------------


def test_valid_pdf_is_accepted_with_checksum_and_page_count(tmp_path: Path) -> None:
    path = write_pdf(tmp_path / "kurgulin.pdf", kub_pages())
    pdf = read_pdf_file(path, LIMITS)
    assert pdf.page_count == 2
    assert pdf.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert pdf.filename == "kurgulin.pdf"


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "empty"),
        (b"Hello, this is plain text, not a PDF.", "signature"),
        (b"%PDF-1.7\nthis is not a real pdf body", "end-of-file"),
        (b"%PDF-1.7\n1 0 obj << /Broken >>\n%%EOF", "could not be parsed"),
    ],
)
def test_invalid_pdf_bytes_are_rejected(data: bytes, message: str) -> None:
    with pytest.raises(InvalidFileError, match=message):
        validate_pdf_bytes(data, filename="x.pdf", limits=LIMITS)


def test_truncated_pdf_is_rejected() -> None:
    data = build_pdf(kub_pages())
    with pytest.raises(InvalidFileError):
        validate_pdf_bytes(data[: len(data) // 2], filename="x.pdf", limits=LIMITS)


def test_encrypted_pdf_is_rejected() -> None:
    data = build_pdf(kub_pages(), encrypt_password="gizli")
    with pytest.raises(InvalidFileError, match="Encrypted"):
        validate_pdf_bytes(data, filename="x.pdf", limits=LIMITS)


def test_oversized_file_is_rejected_before_reading(tmp_path: Path) -> None:
    path = write_pdf(tmp_path / "big.pdf", kub_pages())
    with pytest.raises(InvalidFileError, match="maximum size"):
        read_pdf_file(path, FileLimits(max_bytes=100, max_pages=50))


def test_too_many_pages_are_rejected() -> None:
    data = build_pdf(kub_pages())
    with pytest.raises(InvalidFileError, match="limit is 1"):
        validate_pdf_bytes(data, filename="x.pdf", limits=FileLimits(max_bytes=10**7, max_pages=1))


def test_empty_file_on_disk_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")
    with pytest.raises(InvalidFileError, match="empty"):
        read_pdf_file(path, LIMITS)


def test_non_pdf_extension_and_directories_are_rejected(tmp_path: Path) -> None:
    text_file = tmp_path / "notes.txt"
    text_file.write_bytes(build_pdf(kub_pages()))
    with pytest.raises(InvalidFileError, match=r"\.pdf"):
        read_pdf_file(text_file, LIMITS)
    folder = tmp_path / "folder.pdf"
    folder.mkdir()
    with pytest.raises(InvalidFileError, match="regular file"):
        read_pdf_file(folder, LIMITS)
    with pytest.raises(InvalidFileError, match="not found"):
        read_pdf_file(tmp_path / "missing.pdf", LIMITS)


def test_files_outside_import_root_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    root.mkdir()
    inside = write_pdf(root / "ok.pdf", kub_pages())
    outside = write_pdf(tmp_path / "outside.pdf", kub_pages())
    limits = FileLimits(max_bytes=10**7, max_pages=50, import_root=root)

    assert read_pdf_file(inside, limits).page_count == 2
    with pytest.raises(InvalidFileError, match="outside the configured import directory"):
        read_pdf_file(outside, limits)
    with pytest.raises(InvalidFileError, match="outside the configured import directory"):
        read_pdf_file(root / ".." / "outside.pdf", limits)  # path traversal


def test_symbolic_links_are_rejected(tmp_path: Path) -> None:
    target = write_pdf(tmp_path / "real.pdf", kub_pages())
    link = tmp_path / "link.pdf"
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("creating symbolic links is not permitted on this system")
    with pytest.raises(InvalidFileError, match="Symbolic links"):
        read_pdf_file(link, LIMITS)


def test_safe_filename_strips_directories_and_control_characters() -> None:
    assert safe_filename("../../etc/pass\x00wd.pdf") == "passwd.pdf"


# --- Stage B: extraction --------------------------------------------------------------------


def test_turkish_characters_are_preserved() -> None:
    text = "\n".join(line.text for line in _extract(kub_pages()).lines)
    assert TURKISH_SAMPLE in text
    assert "BEŞERİ TIBBİ ÜRÜNÜN ADI" in text
    assert "KURGULİN 500 mg film kaplı tablet" in text


def test_page_numbers_and_footer_page_counters() -> None:
    result = _extract(kub_pages())
    assert {line.page for line in result.lines} == {1, 2}
    assert not any(line.text.strip() in {"1/2", "2/2"} for line in result.lines)
    assert result.flags == []


def test_page_without_text_is_flagged_for_manual_review() -> None:
    result = _extract([kub_pages()[0], []])
    low_text = [flag for flag in result.flags if flag.code == "low_text_pages"]
    assert len(low_text) == 1
    assert "[2]" in low_text[0].message


def test_document_without_any_text_is_flagged() -> None:
    result = _extract([[], []])
    assert {"low_text_pages", "insufficient_text"} <= {flag.code for flag in result.flags}
    assert result.lines == []


# --- Stage C: classification ----------------------------------------------------------------


def test_kub_is_classified_structurally() -> None:
    classification = classify(_extract(kub_pages()).lines)
    assert classification.detected is DocumentType.KUB
    assert "title" in classification.kub_evidence


def test_kt_is_classified_structurally() -> None:
    classification = classify(_extract(kt_pages()).lines)
    assert classification.detected is DocumentType.KT
    assert len(classification.kt_evidence) >= 3


def test_document_without_titles_is_ambiguous() -> None:
    classification = classify(_extract(neutral_pages()).lines)
    assert classification.detected is None
    with pytest.raises(ClassificationError, match="--document-type"):
        resolve_document_type(classification, None)


def test_document_with_both_titles_is_ambiguous() -> None:
    pages = kub_pages()
    pages[0].insert(1, "KULLANMA TALİMATI")
    assert classify(_extract(pages).lines).detected is None


def test_title_without_template_headings_is_ambiguous() -> None:
    assert classify(_extract([["KISA ÜRÜN BİLGİSİ", SYNTHETIC_BODY * 6]]).lines).detected is None


def test_operator_confirmation_resolves_ambiguity_with_review_flag() -> None:
    resolved = resolve_document_type(classify(_extract(neutral_pages()).lines), DocumentType.KT)
    assert resolved.document_type is DocumentType.KT
    assert resolved.method == "operator_confirmed"
    assert [flag.code for flag in resolved.flags] == ["classification_operator_confirmed"]


def test_operator_type_contradicting_structure_is_refused() -> None:
    classification = classify(_extract(kub_pages()).lines)
    with pytest.raises(ClassificationError) as exc_info:
        resolve_document_type(classification, DocumentType.KT)
    assert exc_info.value.code == "classification_conflict"


def test_filename_is_not_used_for_classification(tmp_path: Path) -> None:
    # A KT whose file name claims to be a KÜB from TİTCK is still a KT.
    path = write_pdf(tmp_path / "TITCK_resmi_KUB.pdf", kt_pages())
    classification = classify(extract_text(read_pdf_file(path, LIMITS)).lines)
    assert classification.detected is DocumentType.KT


# --- Stage D: sections ------------------------------------------------------------------------


def test_kub_sections_keep_original_headings_order_and_pages() -> None:
    result = extract_sections(_extract(kub_pages()).lines, DocumentType.KUB)
    keys = [section.key for section in result.sections]
    assert keys == [
        "preamble",
        "1",
        "2",
        "3",
        "4",
        "4.1",
        "4.2",
        "4.3",
        "5",
        "6",
        "7",
        "8",
        "9",
        "10",
    ]
    by_key = {section.key: section for section in result.sections}
    assert by_key["4.2"].heading == "4.2 Pozoloji ve uygulama şekli"
    assert by_key["4.3"].page_number == 2
    assert by_key["4.1"].content == f"{SYNTHETIC_BODY}\n{TURKISH_SAMPLE}"
    assert by_key["4"].content == ""  # heading directly followed by 4.1: nothing invented
    assert [section.order for section in result.sections] == list(range(len(keys)))
    assert result.flags == []


def test_kt_sections_skip_table_of_contents() -> None:
    result = extract_sections(_extract(kt_pages()).lines, DocumentType.KT)
    assert [section.key for section in result.sections] == ["preamble", "1", "2", "3", "4", "5"]
    assert [section.canonical for section in result.sections[1:]] == [
        "what_it_is_and_what_it_is_used_for",
        "before_use",
        "how_to_use",
        "possible_side_effects",
        "storage",
    ]
    assert "Table of contents" in result.notes[0]
    # The table of contents stays in the preamble, verbatim.
    assert "Bu Kullanma Talimatında:" in result.sections[0].content
    assert result.sections[1].content == SYNTHETIC_BODY


def test_missing_kub_section_is_flagged_not_invented() -> None:
    result = extract_sections(_extract(kub_pages(omit=("3",))).lines, DocumentType.KUB)
    keys = [section.key for section in result.sections]
    assert "3" not in keys
    assert keys[keys.index("2") + 1] == "4"  # later sections are still recognised
    assert any(flag.code == "missing_sections" and "3" in flag.message for flag in result.flags)


def test_missing_kt_section_is_flagged() -> None:
    result = extract_sections(
        _extract(kt_pages(omit=("4",), with_toc=False)).lines, DocumentType.KT
    )
    assert [section.key for section in result.sections] == ["preamble", "1", "2", "3", "5"]
    assert any(flag.code == "missing_sections" for flag in result.flags)


def test_out_of_sequence_heading_stays_body_text_and_is_flagged() -> None:
    pages = kub_pages()
    pages[1].insert(2, "2. YANLIŞ YERDE BAŞLIK")  # inside section 4.3
    result = extract_sections(_extract(pages).lines, DocumentType.KUB)
    assert [s.key for s in result.sections].count("2") == 1
    assert "2. YANLIŞ YERDE BAŞLIK" in {s.key: s for s in result.sections}["4.3"].content
    assert any(flag.code == "heading_sequence_uncertain" for flag in result.flags)


def test_document_without_headings_is_stored_as_one_block_and_flagged() -> None:
    result = extract_sections(_extract(neutral_pages()).lines, DocumentType.KUB)
    assert [section.key for section in result.sections] == ["body"]
    assert result.sections[0].heading == "Sentetik belge"
    assert any(flag.code == "no_sections_detected" for flag in result.flags)


def test_no_text_produces_no_sections() -> None:
    result = extract_sections([Line("", 1)], DocumentType.KT)
    assert result.sections == []
    assert result.flags[0].code == "no_text"


# --- Stage E: matching --------------------------------------------------------------------------


def _product(
    strength: str, form: str, manufacturer: str | None = FICTIONAL_HOLDER
) -> MedicationProduct:
    medication = Medication(
        id=uuid.uuid4(),
        brand_name="Kurgulin",
        normalized_brand_name="kurgulin",
        manufacturer=manufacturer,
    )
    return MedicationProduct(
        id=uuid.uuid4(),
        medication=medication,
        strength=strength,
        pharmaceutical_form=form,
        status=ProductStatus.ACTIVE,
    )


def _kub_evidence(**kwargs: str) -> ProductEvidence:
    lines = _extract(kub_pages(**kwargs)).lines
    return extract_evidence(DocumentType.KUB, extract_sections(lines, DocumentType.KUB).sections)


def test_exact_product_passes_all_checks() -> None:
    check = check_product(_product("500 mg", "film kaplı tablet"), _kub_evidence())
    assert (check.brand, check.strength, check.form, check.manufacturer) == (True, True, True, True)
    assert check.passed


@pytest.mark.parametrize("strength", ["250 mg", "50 mg", "5 mg", "500 mg/5 ml"])
def test_incorrect_strength_fails(strength: str) -> None:
    check = check_product(_product(strength, "film kaplı tablet"), _kub_evidence())
    assert check.strength is False
    assert not check.passed


def test_different_form_fails_even_when_contained() -> None:
    check = check_product(_product("500 mg", "tablet"), _kub_evidence())
    assert check.form is False
    assert not check.passed


def test_similar_brand_never_matches() -> None:
    check = check_product(_product("500 mg", "film kaplı tablet"), _kub_evidence(brand="KURGULINE"))
    assert check.brand is False


def test_manufacturer_mismatch_fails_and_missing_manufacturer_is_not_compared() -> None:
    mismatch = check_product(
        _product("500 mg", "film kaplı tablet"), _kub_evidence(holder="Başka Kurgusal Firma")
    )
    assert mismatch.manufacturer is False and not mismatch.passed
    unknown = check_product(
        _product("500 mg", "film kaplı tablet", manufacturer=None), _kub_evidence()
    )
    assert unknown.manufacturer is None and unknown.passed


def test_kt_evidence_uses_product_line_and_holder() -> None:
    lines = _extract(kt_pages()).lines
    evidence = extract_evidence(DocumentType.KT, extract_sections(lines, DocumentType.KT).sections)
    assert evidence.product_name == "KURGULİN 500 mg film kaplı tablet"
    assert evidence.holder_text == FICTIONAL_HOLDER
    assert check_product(_product("500 mg", "film kaplı tablet"), evidence).passed
