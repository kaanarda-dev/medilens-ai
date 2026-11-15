"""ORM models.

No tables exist yet (database schema is the next milestone). Import every model module
here so that ``Base.metadata`` is complete for Alembic autogeneration.
"""

from app.db.base import Base

__all__ = ["Base"]
