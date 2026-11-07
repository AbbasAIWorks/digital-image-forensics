"""Error Level Analysis (ELA) - a visual aid, NOT proof.

Idea: re-save the image as JPEG at a known quality and subtract it from the
original. Areas that were compressed a different number of times can show a
different "error level". The difference is then brightened so you can see it.

LIMITATIONS / FALSE POSITIVES (read before trusting any ELA picture):
  * Sharp edges, text and high-contrast areas always look bright.
  * Resizing, re-saving or social-media recompression changes the whole picture.
  * PNG and other lossless files have no JPEG history, so ELA means little.
  * Skilled editors can produce uniform error levels. Results need expert reading.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageChops

ELA_LIMITATIONS = [
    "ELA is a visual aid; a bright or dark area is NOT proof of editing.",
    "High-contrast edges and fine texture naturally show high error levels (false positives).",
    "Resaving, resizing or recompressing (e.g. social media) changes the result for the whole image.",
    "PNG/lossless images have no JPEG compression history, so results are mostly meaningless.",
    "A skilled editor can produce an image with uniform error levels (false negatives).",
]


def run_ela(data: bytes, quality: int = 90) -> dict:
    """Return {"image": PIL image, "max_diff", "mean_diff", "p99_diff", "scale", "quality", "limitations"}."""
    if not 1 <= quality <= 100:
        raise ValueError("quality must be between 1 and 100")
    with Image.open(io.BytesIO(data)) as source:
        original = source.convert("RGB")
    buffer = io.BytesIO()
    original.save(buffer, "JPEG", quality=quality)  # the re-save step (in memory only)
    buffer.seek(0)
    with Image.open(buffer) as resaved_file:
        resaved = resaved_file.convert("RGB")
    diff = np.asarray(ImageChops.difference(original, resaved), dtype=np.float32)
    max_diff = float(diff.max())
    scale = 255.0 / max_diff if max_diff > 0 else 1.0  # brighten so the largest error becomes white
    visible = np.clip(diff * scale, 0, 255).astype(np.uint8)
    return {
        "image": Image.fromarray(visible, "RGB"),
        "max_diff": max_diff,
        "mean_diff": round(float(diff.mean()), 4),
        "p99_diff": round(float(np.percentile(diff, 99)), 2),
        "scale": round(scale, 2),
        "quality": quality,
        "limitations": ELA_LIMITATIONS,
    }


def image_to_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()
