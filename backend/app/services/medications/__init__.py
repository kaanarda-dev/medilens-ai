"""Medication catalogue and official KÜB/KT document information.

- ``normalization``: search keys for brand and ingredient names
- ``identifiers``:   GS1 GTIN validation / normalization
- ``repository``:    database access (no commits; the caller owns the transaction)
- ``documents``:     document versioning rules

No public API endpoints exist yet; they are planned for a later milestone.
"""
