"""Reusable column mixins for ORM models."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, func, text
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    # Generated client-side so objects have an id before flush; the server default covers
    # rows inserted with plain SQL.
    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        sort_order=-100,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, sort_order=100
    )


class TimestampMixin(CreatedAtMixin):
    # Refreshed by the ORM on UPDATE. (Raw SQL updates must set it explicitly.)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        sort_order=101,
    )


def constrained_enum(enum_cls: type[StrEnum], name: str, length: int = 32) -> Enum:
    """VARCHAR column restricted to the enum's *values* by a named CHECK constraint."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        validate_strings=True,
        values_callable=lambda members: [member.value for member in members],
    )
