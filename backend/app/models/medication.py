"""Medication catalogue models.

    Medication (brand / product family)
      └── MedicationProduct (strength + pharmaceutical form + package)
            ├── ProductActiveIngredient ──> ActiveIngredient   (many-to-many, with amounts)
            ├── ProductIdentifier (GTIN)
            └── OfficialDocument (KÜB / KT versions, see document.py)

Deletion rules are deliberately conservative:
- A Medication cannot be deleted while it has products (RESTRICT).
- A MedicationProduct cannot be deleted while it has official documents (RESTRICT),
  so document history can never disappear as a side effect.
- An ActiveIngredient cannot be deleted while any product references it (RESTRICT).
- Ingredient links and identifiers belong to their product and are removed with it (CASCADE).
"""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import IdentifierType, ProductStatus
from app.models.mixins import (
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    constrained_enum,
)

if TYPE_CHECKING:
    from app.models.document import OfficialDocument


class ActiveIngredient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "active_ingredients"
    __table_args__ = (
        UniqueConstraint("normalized_name"),
        CheckConstraint("length(btrim(name)) > 0", name="name_not_blank"),
        CheckConstraint("length(normalized_name) > 0", name="normalized_name_not_blank"),
    )

    name: Mapped[str] = mapped_column(String(255))
    # Search key: lower-case, Turkish characters folded to ASCII, whitespace collapsed.
    normalized_name: Mapped[str] = mapped_column(String(255))

    product_links: Mapped[list["ProductActiveIngredient"]] = relationship(
        back_populates="active_ingredient", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"<ActiveIngredient {self.name!r}>"


class Medication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A brand / product family, e.g. "Kurgulin" (fictional)."""

    __tablename__ = "medications"
    __table_args__ = (
        # The same brand name may exist for different manufacturers; a missing
        # manufacturer counts as one value (NULLS NOT DISTINCT) to prevent duplicates.
        UniqueConstraint(
            "normalized_brand_name", "manufacturer", postgresql_nulls_not_distinct=True
        ),
        CheckConstraint("length(btrim(brand_name)) > 0", name="brand_name_not_blank"),
        CheckConstraint(
            "length(normalized_brand_name) > 0", name="normalized_brand_name_not_blank"
        ),
    )

    brand_name: Mapped[str] = mapped_column(String(255))
    normalized_brand_name: Mapped[str] = mapped_column(String(255))
    manufacturer: Mapped[str | None] = mapped_column(String(255))

    # passive_deletes="all": the ORM never nulls out children; the database RESTRICT
    # rule decides (deleting a medication with products raises IntegrityError).
    products: Mapped[list["MedicationProduct"]] = relationship(
        back_populates="medication",
        passive_deletes="all",
        order_by=(
            "(MedicationProduct.pharmaceutical_form, MedicationProduct.strength,"
            " MedicationProduct.package_description.nulls_first(), MedicationProduct.id)"
        ),
    )

    def __repr__(self) -> str:
        return f"<Medication {self.brand_name!r}>"


class MedicationProduct(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A marketed variant of a medication (strength + form + package)."""

    __tablename__ = "medication_products"
    __table_args__ = (
        UniqueConstraint(
            "medication_id",
            "strength",
            "pharmaceutical_form",
            "package_description",
            name="uq_medication_products_variant",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("length(btrim(strength)) > 0", name="strength_not_blank"),
        CheckConstraint(
            "length(btrim(pharmaceutical_form)) > 0", name="pharmaceutical_form_not_blank"
        ),
    )

    medication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medications.id", ondelete="RESTRICT")
    )
    # Original official strength text, kept verbatim (e.g. "500 mg", "200 mg/5 ml",
    # "250 mg + 125 mg"). Structured amounts live in product_active_ingredients.
    strength: Mapped[str] = mapped_column(String(255))
    pharmaceutical_form: Mapped[str] = mapped_column(String(255))
    package_description: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[ProductStatus] = mapped_column(constrained_enum(ProductStatus, "status"))

    medication: Mapped[Medication] = relationship(back_populates="products")
    active_ingredients: Mapped[list["ProductActiveIngredient"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    identifiers: Mapped[list["ProductIdentifier"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ProductIdentifier.created_at",
    )
    documents: Mapped[list["OfficialDocument"]] = relationship(
        back_populates="product", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"<MedicationProduct {self.strength!r} {self.pharmaceutical_form!r}>"


class ProductActiveIngredient(Base):
    """Links a product to an active ingredient, with an optional structured amount."""

    __tablename__ = "product_active_ingredients"
    __table_args__ = (
        Index(None, "active_ingredient_id"),
        CheckConstraint("amount IS NULL OR amount > 0", name="amount_positive"),
        CheckConstraint("(amount IS NULL) = (unit IS NULL)", name="amount_unit_together"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_products.id", ondelete="CASCADE"), primary_key=True
    )
    active_ingredient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(
            "active_ingredients.id",
            ondelete="RESTRICT",
            name="fk_product_active_ingredients_active_ingredient_id",
        ),
        primary_key=True,
    )
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    unit: Mapped[str | None] = mapped_column(String(32))
    # What the amount refers to, e.g. "1 film tablet", "5 ml", "1 g".
    concentration_basis: Mapped[str | None] = mapped_column(String(100))

    product: Mapped[MedicationProduct] = relationship(back_populates="active_ingredients")
    active_ingredient: Mapped[ActiveIngredient] = relationship(back_populates="product_links")


class ProductIdentifier(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A product-level identifier such as a GS1 GTIN.

    GTINs are stored normalized to 14 digits (GTIN-14) so that EAN-13 "869..." and
    GTIN-14 "0869..." map to the same value. Serial numbers, batch/lot numbers and
    expiry dates from GS1 DataMatrix codes are intentionally not stored.

    Identifiers published by the catalogue onboarding workflow keep their provenance:
    ``source_record_id`` points to the approved staged record and ``evidence_reference``
    cites the source evidence for the GTIN-to-product assignment.
    """

    __tablename__ = "product_identifiers"
    __table_args__ = (
        UniqueConstraint("identifier_type", "identifier_value"),
        Index(None, "product_id"),
        Index(None, "source_record_id"),
        CheckConstraint(
            "identifier_type <> 'gtin' OR identifier_value ~ '^[0-9]{14}$'",
            name="gtin_format",
        ),
        CheckConstraint(
            "source_record_id IS NULL OR evidence_reference IS NOT NULL",
            name="imported_requires_evidence",
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("medication_products.id", ondelete="CASCADE")
    )
    identifier_type: Mapped[IdentifierType] = mapped_column(
        constrained_enum(IdentifierType, "identifier_type")
    )
    identifier_value: Mapped[str] = mapped_column(String(64))
    # Provenance of identifiers published through catalogue onboarding (NULL otherwise).
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "catalog_import_records.id",
            ondelete="RESTRICT",
            name="fk_product_identifiers_source_record_id",
        )
    )
    evidence_reference: Mapped[str | None] = mapped_column(String(500))

    product: Mapped[MedicationProduct] = relationship(back_populates="identifiers")
