"""Controlled ingestion of official KÜB / KT PDF documents.

Stages (each in its own module):

A. ``validation``     — file / PDF validation and safe filesystem access
B. ``extraction``     — text extraction (pypdf, no OCR) and quality checks
C. ``classification`` — KÜB vs KT from structural evidence (never the filename)
D. ``sections``       — section boundaries, original headings and text preserved verbatim
E. ``matching``       — conservative product matching (exact checks only)
F. ``service``        — provenance, duplicate detection, review / verification / publication

Imported documents are always stored as nonpublic drafts. Verification and publication are
separate, explicit operations recorded in the audit log. Parsing success never implies that
a document is authentic or officially verified.
"""
