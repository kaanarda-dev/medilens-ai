"""Candidate matching against the PostgreSQL catalogue (fictional records, no OCR engine)."""

import uuid

import pytest
from sqlalchemy.orm import Session

from app.services.recognition.service import match_candidates
from app.services.recognition.text import normalize_lines
from tests.fixtures.recognition_catalog import seed_recognition_catalog


@pytest.fixture
def ids(db_session: Session) -> dict[str, uuid.UUID]:
    return seed_recognition_catalog(db_session)


def _match(session: Session, lines: list[str]):
    status, candidates, truncated = match_candidates(session, normalize_lines(lines))
    return status, [c.product.id for c in candidates], candidates, truncated


def test_exact_brand_strength_and_form(db_session: Session, ids) -> None:
    status, products, candidates, _ = _match(
        db_session, ["KURGULİN", "500 mg", "Film Kaplı Tablet"]
    )
    assert status == "matched"
    assert products[0] == ids["kurgulin_500"] and candidates[0].level == "exact"


def test_multiple_strengths_stay_distinct(db_session: Session, ids) -> None:
    status, products, _, _ = _match(db_session, ["KURGULİN", "250 mg", "Film Kaplı Tablet"])
    assert status == "matched" and products[0] == ids["kurgulin_250"]


def test_same_brand_and_strength_in_different_forms(db_session: Session, ids) -> None:
    status, products, _, _ = _match(db_session, ["ŞİMDİKURGU", "40 mg", "Efervesan Tablet"])
    assert status == "matched" and products[0] == ids["simdikurgu_40_effervescent"]
    # Without the form, both forms are plausible: nothing is chosen.
    status, products, candidates, _ = _match(db_session, ["ŞİMDİKURGU", "40 mg"])
    assert status == "needs_confirmation"
    assert set(products) == {ids["simdikurgu_40_film"], ids["simdikurgu_40_effervescent"]}
    assert {c.level for c in candidates} == {"partial"}


def test_similar_brand_names_are_not_confused(db_session: Session, ids) -> None:
    status, products, _, _ = _match(db_session, ["KURGULİNE", "10 mg", "Tablet"])
    assert status == "matched" and products == [ids["kurguline_10"]]
    assert _match(db_session, ["KURGULIM", "500 mg", "Film Kaplı Tablet"])[:2] == (
        "not_recognized",
        [],
    )


def test_active_ingredient_matching(db_session: Session, ids) -> None:
    status, products, candidates, _ = _match(db_session, ["Çizgimol 40 mg", "Efervesan Tablet"])
    assert status == "needs_confirmation"  # no brand visible: never auto-matched
    assert products[0] == ids["simdikurgu_40_effervescent"]
    assert candidates[0].level == "partial" and not candidates[0].evidence.brand


def test_conflicting_observations_need_confirmation(db_session: Session, ids) -> None:
    status, products, _, _ = _match(
        db_session, ["KURGULİN", "250 mg", "500 mg", "Film Kaplı Tablet"]
    )
    assert status == "needs_confirmation"
    assert set(products[:2]) == {ids["kurgulin_250"], ids["kurgulin_500"]}
    # Two different visible brands are not resolved automatically either.
    status, products, _, _ = _match(
        db_session, ["KURGULİN 500 mg film kaplı tablet", "DEMOKOMBİN 200 mg + 50 mg tablet"]
    )
    assert status == "needs_confirmation"
    assert {ids["kurgulin_500"], ids["demokombin"]} <= set(products)


def test_missing_strength_lists_variants_without_choosing(db_session: Session, ids) -> None:
    status, products, candidates, _ = _match(db_session, ["KURGULİN"])
    assert status == "needs_confirmation"
    assert set(products) == {ids["kurgulin_250"], ids["kurgulin_500"], ids["kurgulin_syrup"]}
    assert all(c.level == "weak" and not c.evidence.strength for c in candidates)


def test_unknown_medication_and_empty_text(db_session: Session, ids) -> None:
    assert _match(db_session, ["BİLİNMEZOL", "10 mg", "Tablet"])[:2] == ("not_recognized", [])
    assert _match(db_session, [])[:2] == ("not_recognized", [])


def test_empty_catalogue_returns_no_candidates(db_session: Session) -> None:
    # No seeding: the development database is in this state today.
    assert _match(db_session, ["KURGULİN", "500 mg", "Film Kaplı Tablet"])[:2] == (
        "not_recognized",
        [],
    )
