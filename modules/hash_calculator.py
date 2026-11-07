"""Hash calculator.

A cryptographic hash is a fixed-length "fingerprint" of a file's bytes.
If even ONE bit of the file changes, the hash changes completely. That is why
forensic work records the hash BEFORE analysis and checks it again AFTER.

MD5 and SHA-1 are kept only because many older tools and reports still use them.
They are considered weak (collisions can be created on purpose), so SHA-256 is
the hash you should rely on as the primary integrity value.
"""
from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

_CHUNK = 1024 * 1024  # work on 1 MB blocks so we never copy the whole file again


def compute_hashes(data: bytes) -> dict[str, str]:
    """Return MD5, SHA-1 and SHA-256 (lowercase hex) of `data`."""
    # usedforsecurity=False stops Windows "FIPS mode" machines from refusing MD5.
    md5 = hashlib.md5(usedforsecurity=False)
    sha1 = hashlib.sha1(usedforsecurity=False)
    sha256 = hashlib.sha256()
    view = memoryview(data)  # a "window" onto the bytes - no extra copy
    for start in range(0, len(view), _CHUNK):
        block = view[start:start + _CHUNK]
        md5.update(block)
        sha1.update(block)
        sha256.update(block)
    return {"md5": md5.hexdigest(), "sha1": sha1.hexdigest(), "sha256": sha256.hexdigest()}


def hash_file(path: str | Path) -> dict[str, str]:
    """Hash a file on disk. The file is opened read-only ('rb') and never written."""
    md5 = hashlib.md5(usedforsecurity=False)
    sha1 = hashlib.sha1(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(_CHUNK)
            if not block:
                break
            md5.update(block)
            sha1.update(block)
            sha256.update(block)
    return {"md5": md5.hexdigest(), "sha1": sha1.hexdigest(), "sha256": sha256.hexdigest()}


_LENGTH_TO_ALGORITHM = {32: "md5", 40: "sha1", 64: "sha256"}


def verify_hash(expected: str, hashes: dict[str, str]) -> str | None:
    """Check a hash someone gave you against the computed ones.

    Returns the algorithm name ("md5", "sha1" or "sha256") if it matches,
    otherwise None. The algorithm is guessed from the text length.
    """
    expected = (expected or "").strip().lower()
    algorithm = _LENGTH_TO_ALGORITHM.get(len(expected))
    if algorithm is None:
        return None
    # compare_digest compares in constant time (good habit for any hash check)
    if hmac.compare_digest(expected, hashes[algorithm]):
        return algorithm
    return None
