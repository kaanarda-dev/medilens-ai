"""Public visibility policy for official documents.

Conservative rule: a document version is shown through the public API only if it is

- ``current`` (the verified version in force) or ``superseded`` (a formerly verified
  version, kept as history), **and**
- has a verification time (``verified_at`` is set).

``draft`` (not yet verified) and ``withdrawn`` (no longer valid) documents are never
exposed, and neither is any document without a verification time, whatever its status.
Non-public documents are indistinguishable from nonexistent ones (HTTP 404).
"""

from app.models import DocumentStatus, OfficialDocument

PUBLIC_DOCUMENT_STATUSES: frozenset[DocumentStatus] = frozenset(
    {DocumentStatus.CURRENT, DocumentStatus.SUPERSEDED}
)


def is_publicly_visible(document: OfficialDocument) -> bool:
    return document.status in PUBLIC_DOCUMENT_STATUSES and document.verified_at is not None
