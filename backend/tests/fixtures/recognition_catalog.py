"""EXPLICITLY FICTIONAL catalogue used by the photo-recognition tests and evaluation.

Extends ``seed_fictional_catalog`` with cases the recognition dataset needs: one brand with
the same strength in two pharmaceutical forms, Turkish characters in brand and ingredient
names, and a brand whose name differs from "Kurgulin" by one letter. Nothing here describes
a real medicine.
"""

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import ProductStatus
from app.schemas.medications import (
    ActiveIngredientCreate,
    MedicationCreate,
    MedicationProductCreate,
    ProductIngredientCreate,
)
from app.services.medications.repository import MedicationRepository
from tests.fixtures.fictional_catalog import seed_fictional_catalog


def _ingredient(ingredient_id: uuid.UUID, amount: str, basis: str) -> ProductIngredientCreate:
    return ProductIngredientCreate(
        active_ingredient_id=ingredient_id,
        amount=Decimal(amount),
        unit="mg",
        concentration_basis=basis,
    )


def seed_recognition_catalog(session: Session) -> dict[str, uuid.UUID]:
    """Insert the fictional recognition catalogue (does not commit). Returns product ids."""
    base = seed_fictional_catalog(session)
    repo = MedicationRepository(session)
    cizgimol = repo.create_active_ingredient(ActiveIngredientCreate(name="Çizgimol"))
    kurgazol = repo.create_active_ingredient(ActiveIngredientCreate(name="Kurgazol"))

    simdikurgu = repo.create_medication(
        MedicationCreate(brand_name="Şimdikurgu", manufacturer="Kurgusal Deneme Ltd. (fictional)")
    )
    film = repo.create_product(
        simdikurgu.id,
        MedicationProductCreate(
            strength="40 mg",
            pharmaceutical_form="film kaplı tablet",
            package_description="28 film kaplı tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[_ingredient(cizgimol.id, "40", "1 film kaplı tablet")],
        ),
    )
    effervescent = repo.create_product(
        simdikurgu.id,
        MedicationProductCreate(
            strength="40 mg",
            pharmaceutical_form="efervesan tablet",
            package_description="20 efervesan tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[_ingredient(cizgimol.id, "40", "1 efervesan tablet")],
        ),
    )
    kurguline = repo.create_medication(MedicationCreate(brand_name="Kurguline"))
    kurguline_10 = repo.create_product(
        kurguline.id,
        MedicationProductCreate(
            strength="10 mg",
            pharmaceutical_form="tablet",
            package_description="30 tablet",
            status=ProductStatus.ACTIVE,
            active_ingredients=[_ingredient(kurgazol.id, "10", "1 tablet")],
        ),
    )
    return {
        "kurgulin_250": base.kurgulin_250_tablet.id,
        "kurgulin_500": base.kurgulin_500_tablet.id,
        "kurgulin_syrup": base.kurgulin_syrup.id,
        "demokombin": base.demokombin_tablet.id,
        "simdikurgu_40_film": film.id,
        "simdikurgu_40_effervescent": effervescent.id,
        "kurguline_10": kurguline_10.id,
    }
