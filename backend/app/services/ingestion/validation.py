"""Stage A — file and PDF validation.

Only regular, local ``.pdf`` files are read. Symbolic links, directories and devices are
rejected; when an import root is configured, the resolved path must lie inside it (no path
traversal). Files are size-checked before reading and read with a hard byte limit. The PDF
must start with the ``%PDF-`` signature, contain an end-of-file marker, parse, not be
encrypted and have between 1 and ``max_pages`` pages.
"""

import hashlib
import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from app.services.ingestion.errors import InvalidFileError

logger = logging.getLogger(__name__)

PDF_SIGNATURE = b"%PDF-"
EOF_MARKER = b"%%EOF"
EOF_SEARCH_WINDOW = 2048
_UNSAFE_FILENAME_CHARS = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class FileLimits:
    max_bytes: int
    max_pages: int
    import_root: Path | None = None


@dataclass(frozen=True)
class ValidatedPdf:
    data: bytes
    sha256: str
    filename: str
    size_bytes: int
    page_count: int


def safe_filename(name: str) -> str:
    """Basename only, without control characters, at most 255 characters."""
    return _UNSAFE_FILENAME_CHARS.sub("", Path(name).name)[:255]


def resolve_input_path(
    path: Path,
    import_root: Path | None = None,
    allowed_suffixes: tuple[str, ...] = (".pdf",),
) -> Path:
    """Resolve a local input file safely (no symlinks, inside ``import_root``, regular file)."""
    if path.is_symlink():
        raise InvalidFileError("Symbolic links are not accepted; supply the file itself.")
    try:
        resolved = path.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise InvalidFileError("File not found or not accessible.") from exc
    if import_root is not None:
        root = import_root.resolve()
        if not resolved.is_relative_to(root):
            raise InvalidFileError("The file is outside the configured import directory.")
    if not resolved.is_file():
        raise InvalidFileError("Not a regular file.")
    if resolved.suffix.lower() not in allowed_suffixes:
        expected = " or ".join(allowed_suffixes)
        raise InvalidFileError(f"Unsupported file type: a {expected} file is required.")
    return resolved


def read_pdf_file(path: Path, limits: FileLimits) -> ValidatedPdf:
    resolved = resolve_input_path(path, limits.import_root)
    size = resolved.stat().st_size
    if size == 0:
        raise InvalidFileError("The file is empty.")
    if size > limits.max_bytes:
        raise InvalidFileError(f"The file exceeds the maximum size of {limits.max_bytes} bytes.")
    with resolved.open("rb") as handle:
        data = handle.read(limits.max_bytes + 1)
    return validate_pdf_bytes(data, filename=resolved.name, limits=limits)


def validate_pdf_bytes(data: bytes, *, filename: str, limits: FileLimits) -> ValidatedPdf:
    if not data:
        raise InvalidFileError("The file is empty.")
    if len(data) > limits.max_bytes:
        raise InvalidFileError(f"The file exceeds the maximum size of {limits.max_bytes} bytes.")
    if not data.startswith(PDF_SIGNATURE):
        raise InvalidFileError("Not a PDF file (missing %PDF- signature).")
    if EOF_MARKER not in data[-EOF_SEARCH_WINDOW:]:
        raise InvalidFileError("Malformed or truncated PDF (missing end-of-file marker).")

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        encrypted = reader.is_encrypted
        page_count = 0 if encrypted else len(reader.pages)
    except Exception as exc:  # pypdf raises many exception types for malformed input
        logger.info("PDF parsing failed", extra={"error": type(exc).__name__})
        raise InvalidFileError("The PDF structure could not be parsed.") from exc

    if encrypted:
        raise InvalidFileError("Encrypted or password-protected PDFs are not supported.")
    if page_count == 0:
        raise InvalidFileError("The PDF contains no pages.")
    if page_count > limits.max_pages:
        raise InvalidFileError(f"The PDF has {page_count} pages; the limit is {limits.max_pages}.")

    return ValidatedPdf(
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        filename=safe_filename(filename),
        size_bytes=len(data),
        page_count=page_count,
    )
