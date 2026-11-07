"""Evidence handler: the ONLY place where an image file is read from disk.

Rules this module enforces (basic evidence-integrity practice):
  1. The file is opened read-only and its bytes are copied into memory ONCE.
  2. The SHA-256 hash is calculated immediately, BEFORE any analysis.
  3. Every other module receives the in-memory bytes, never the original path,
     so analysis code physically cannot modify the original file.
  4. The Evidence object is "frozen" (cannot be changed after creation).
  5. verify_integrity() / verify_source_unchanged() prove nothing changed.

This tool does NOT create a legal chain of custody; it only supports one.
"""
from __future__ import annotations

import io
import os
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from modules.hash_calculator import compute_hashes, hash_file

MAX_BYTES = 50 * 1024 * 1024  # refuse files above 50 MB (protects memory)

_SIGNATURES = [
    (b"\xff\xd8\xff", "JPEG"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"GIF87a", "GIF"),
    (b"GIF89a", "GIF"),
    (b"BM", "BMP"),
    (b"II*\x00", "TIFF"),
    (b"MM\x00*", "TIFF"),
]
EXTENSION_TO_FORMAT = {
    ".jpg": "JPEG", ".jpeg": "JPEG", ".jfif": "JPEG", ".png": "PNG", ".gif": "GIF",
    ".bmp": "BMP", ".tif": "TIFF", ".tiff": "TIFF", ".webp": "WEBP",
}


class EvidenceError(Exception):
    """Raised when a file cannot be accepted as evidence (empty, too big, missing)."""


def detect_format(data: bytes) -> str:
    """Identify the real file type from its first bytes ("magic numbers")."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    for signature, name in _SIGNATURES:
        if data.startswith(signature):
            return name
    return "UNKNOWN"


@dataclass(frozen=True)
class Evidence:
    investigation_id: str
    filename: str
    data: bytes = field(repr=False)
    size: int
    hashes: dict
    acquired_at_utc: datetime
    source_path: str | None = None
    fs_times: dict | None = None  # filesystem timestamps (None for browser uploads)

    @property
    def sha256(self) -> str:
        return self.hashes["sha256"]

    def working_copy(self) -> io.BytesIO:
        """A fresh in-memory copy. Reading or even damaging it cannot touch the original."""
        return io.BytesIO(self.data)

    def verify_integrity(self) -> bool:
        """Re-hash the in-memory bytes and compare with the hash taken at acquisition."""
        return compute_hashes(self.data)["sha256"] == self.sha256

    def verify_source_unchanged(self) -> bool | None:
        """Re-hash the ORIGINAL file on disk. None if there is no file on disk."""
        if not self.source_path:
            return None
        try:
            return hash_file(self.source_path)["sha256"] == self.sha256
        except OSError:
            return False


def _clean_filename(name: str) -> str:
    """Keep only the file-name part and drop control characters (names can be hostile)."""
    name = os.path.basename((name or "unnamed").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:255] or "unnamed"


def _new_investigation_id(now: datetime) -> str:
    return f"INV-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6].upper()}"


def create_evidence(data: bytes, filename: str, source_path: str | None = None,
                    fs_times: dict | None = None) -> Evidence:
    """Build an Evidence object from bytes. The hash is calculated right here."""
    if not isinstance(data, (bytes, bytearray)):
        raise EvidenceError("Evidence must be raw bytes.")
    if len(data) == 0:
        raise EvidenceError("The file is empty (0 bytes).")
    if len(data) > MAX_BYTES:
        raise EvidenceError(f"The file is larger than the {MAX_BYTES // (1024 * 1024)} MB limit.")
    now = datetime.now(timezone.utc)
    data = bytes(data)  # immutable copy
    return Evidence(
        investigation_id=_new_investigation_id(now),
        filename=_clean_filename(filename),
        data=data,
        size=len(data),
        hashes=compute_hashes(data),  # <-- SHA-256 taken BEFORE any analysis
        acquired_at_utc=now,
        source_path=source_path,
        fs_times=fs_times,
    )


def load_evidence_from_path(path: str | Path) -> Evidence:
    """Read a file from disk (read-only) and wrap it as Evidence."""
    path = Path(path)
    if not path.is_file():
        raise EvidenceError(f"File not found: {path}")
    stat = path.stat()
    if stat.st_size > MAX_BYTES:
        raise EvidenceError(f"The file is larger than the {MAX_BYTES // (1024 * 1024)} MB limit.")
    # Windows: st_ctime = creation time. Linux/macOS: st_ctime = last metadata change.
    fs_times = {
        "modified_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc),
        "created_or_changed_utc": datetime.fromtimestamp(stat.st_ctime, timezone.utc),
    }
    with open(path, "rb") as handle:  # 'rb' = read only, binary
        data = handle.read()
    return create_evidence(data, path.name, source_path=str(path.resolve()), fs_times=fs_times)
