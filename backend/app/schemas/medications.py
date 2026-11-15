"""Schemas for active ingredients, medications, product variants and identifiers.

Internal search keys (``normalized_name``, ``normalized_brand_name``) are computed by the
repository and are not part of any public schema.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from app.models.enums import IdentifierType, ProductStatus
from app.schemas.common import InputModel, ReadModel, Text32, Text64, Text100, Text255, Text500
from app.services.medications.identifiers import normalize_gtin

Amount = Annotated[Decimal, Field(gt=0, max_digits=20, decimal_places=6)]

# --- Active ingredients ---------------------------------------------------------------


class ActiveIngredientCreate(InputModel):
    name: Text255


class ActiveIngredientUpdate(InputModel):
    name: Text255 | None = None


class ActiveIngredientRead(ReadModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime


# --- Medications (brands / product families) -------------------------------------------


class MedicationCreate(InputModel):
    brand_name: Text255
    manufacturer: Text255 | None = None


class MedicationUpdate(InputModel):
    brand_name: Text255 | None = None
    manufacturer: Text255 | None = None


class MedicationRead(ReadModel):
    id: uuid.UUID
    brand_name: str
    manufacturer: str | None
    created_at: datetime
    updated_at: datetime


# --- Product identifiers ----------------------------------------------------------------


class ProductIdentifierCreate(InputModel):
    identifier_type: IdentifierType = IdentifierType.GTIN
    identifier_value: Text64

    @model_validator(mode="after")
    def _normalize_value(self) -> Self:
        if self.identifier_type is IdentifierType.GTIN:
            # Raises ValueError (→ ValidationError) for malformed GTINs.
            self.identifier_value = normalize_gtin(self.identifier_value)
        return self


class ProductIdentifierRead(ReadModel):
    id: uuid.UUID
    identifier_type: IdentifierType
    identifier_value: str
    created_at: datetime


# --- Product ↔ active ingredient links ---------------------------------------------------


class ProductIngredientCreate(InputModel):
    active_ingredient_id: uuid.UUID
    amount: Amount | None = None
    unit: Text32 | None = None
    concentration_basis: Text100 | None = None

    @model_validator(mode="after")
    def _amount_and_unit_together(self) -> Self:
        if (self.amount is None) != (self.unit is None):
            raise ValueError("amount and unit must be provided together")
        return self


class ProductIngredientRead(ReadModel):
    active_ingredient: ActiveIngredientRead
    amount: Decimal | None
    unit: str | None
    concentration_basis: str | None


# --- Medication products (variants) -------------------------------------------------------


class MedicationProductCreate(InputModel):
    # Official strength text kept verbatim, e.g. "500 mg", "200 mg/5 ml", "250 mg + 125 mg".
    strength: Text255
    pharmaceutical_form: Text255
    package_description: Text500 | None = None
    status: ProductStatus
    active_ingredients: list[ProductIngredientCreate] = Field(default_factory=list)
    identifiers: list[ProductIdentifierCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def _no_duplicates(self) -> Self:
        ingredient_ids = [item.active_ingredient_id for item in self.active_ingredients]
        if len(ingredient_ids) != len(set(ingredient_ids)):
            raise ValueError("an active ingredient may only be listed once per product")
        identifiers = [(item.identifier_type, item.identifier_value) for item in self.identifiers]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("duplicate product identifiers")
        return self


class MedicationProductUpdate(InputModel):
    strength: Text255 | None = None
    pharmaceutical_form: Text255 | None = None
    package_description: Text500 | None = None
    status: ProductStatus | None = None


class MedicationProductRead(ReadModel):
    id: uuid.UUID
    medication_id: uuid.UUID
    strength: str
    pharmaceutical_form: str
    package_description: str | None
    status: ProductStatus
    active_ingredients: list[ProductIngredientRead]
    identifiers: list[ProductIdentifierRead]
    created_at: datetime
    updated_at: datetime
