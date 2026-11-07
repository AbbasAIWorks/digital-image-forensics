"""Image comparator: perceptual hashes (look-alike detection) and metadata differences.

A perceptual hash is a 64-bit fingerprint of what an image LOOKS like. Similar
pictures give hashes that differ by only a few bits (the "Hamming distance").
Unlike SHA-256, resizing or re-saving does not change it much.

LIMITATIONS: crops, rotations, mirrored copies, heavy filters and very simple
images (flat colours) can defeat or fool these hashes. Distances are a hint only.
(These hashes are implemented here with numpy so no extra library is needed.)
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

from modules.evidence_handler import Evidence


def _gray(data: bytes, size: tuple[int, int]) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as image:
        return np.asarray(image.convert("L").resize(size, Image.Resampling.LANCZOS), dtype=np.float64)


def _bits_to_int(bits: np.ndarray) -> int:
    value = 0
    for bit in bits.flatten():
        value = (value << 1) | int(bit)
    return value


def average_hash(data: bytes) -> int:
    pixels = _gray(data, (8, 8))
    return _bits_to_int(pixels > pixels.mean())


def difference_hash(data: bytes) -> int:
    pixels = _gray(data, (9, 8))
    return _bits_to_int(pixels[:, 1:] > pixels[:, :-1])


def _dct_matrix(n: int) -> np.ndarray:
    k, i = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    matrix = np.cos(np.pi * (2 * i + 1) * k / (2 * n))
    matrix[0] *= 1 / np.sqrt(2)
    return matrix * np.sqrt(2 / n)


def perceptual_hash(data: bytes) -> int:
    """pHash: shrink to 32x32, apply a DCT (frequency transform), keep the 8x8 low frequencies."""
    pixels = _gray(data, (32, 32))
    matrix = _dct_matrix(32)
    low = (matrix @ pixels @ matrix.T)[:8, :8]
    return _bits_to_int(low > np.median(low))


def hamming_distance(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def hash_to_hex(value: int) -> str:
    return f"{value:016x}"


def compare_metadata(flat_a: dict, flat_b: dict) -> list[dict]:
    rows = []
    for key in sorted(set(flat_a) | set(flat_b)):
        a, b = flat_a.get(key), flat_b.get(key)
        status = "same" if a == b else "only in A" if b is None else "only in B" if a is None else "different"
        rows.append({"Field": key, "Image A": a if a is not None else "", "Image B": b if b is not None else "", "Status": status})
    return rows


def compare_images(a: Evidence, b: Evidence, flat_a: dict | None = None, flat_b: dict | None = None) -> dict:
    """Compare two evidence items. Raises ValueError if either cannot be decoded."""
    result = {"identical_bytes": a.sha256 == b.sha256, "hashes": {}, "metadata": [], "verdict": ""}
    try:
        for name, func in (("aHash", average_hash), ("dHash", difference_hash), ("pHash", perceptual_hash)):
            ha, hb = func(a.data), func(b.data)
            dist = hamming_distance(ha, hb)
            result["hashes"][name] = {"A": hash_to_hex(ha), "B": hash_to_hex(hb), "distance": dist,
                                      "similarity_pct": round((1 - dist / 64) * 100, 1)}
    except Exception as error:
        raise ValueError(f"Could not compare images: {error}") from error
    result["metadata"] = compare_metadata(flat_a or {}, flat_b or {})
    d = result["hashes"]["pHash"]["distance"]
    if result["identical_bytes"]:
        result["verdict"] = "The two files are byte-for-byte identical (same SHA-256)."
    elif d <= 5:
        result["verdict"] = "Very similar appearance (pHash distance <= 5): likely the same picture, possibly resized or re-saved."
    elif d <= 12:
        result["verdict"] = "Somewhat similar (pHash distance 6-12): could be related or just similar scenes. Inspect manually."
    else:
        result["verdict"] = "Visually different (pHash distance > 12)."
    result["verdict"] += " Thresholds are rules of thumb, not proof."
    return result
