"""Helpers that BUILD test images in memory, so tests need no external files."""
import io
import struct

import numpy as np
from PIL import Image
from PIL.TiffImagePlugin import IFDRational as R


def base_image(size=(320, 240)) -> Image.Image:
    x, y = np.meshgrid(np.linspace(0, 255, size[0]), np.linspace(0, 255, size[1]))
    pixels = np.stack([x, y, (x + y) / 2], axis=-1).astype(np.uint8)
    pixels[60:140, 80:200] = (220, 40, 40)  # a red rectangle so the picture has structure
    return Image.fromarray(pixels, "RGB")


def make_exif(gps=True, software=None, modified=None, original="2024:05:01 10:00:00", make="TestCam", model="Model X"):
    exif = Image.Exif()
    if make:
        exif[0x010F] = make
    if model:
        exif[0x0110] = model
    if software:
        exif[0x0131] = software
    if modified:
        exif[0x0132] = modified
    exif[0x0112] = 1
    ifd = exif.get_ifd(0x8769)
    if original:
        ifd[0x9003] = original
    ifd[0x829A], ifd[0x829D], ifd[0x8827], ifd[0x920A] = R(1, 250), R(28, 10), 200, R(50, 1)
    if gps:
        g = exif.get_ifd(0x8825)
        g[1], g[2], g[3], g[4] = "N", (R(48, 1), R(51, 1), R(30, 1)), "E", (R(2, 1), R(17, 1), R(40, 1))
        g[5], g[6] = b"\x00", R(35, 1)
    return exif


def jpeg_bytes(exif=None, quality=90, size=(320, 240)) -> bytes:
    buffer = io.BytesIO()
    base_image(size).save(buffer, "JPEG", quality=quality, **({"exif": exif} if exif is not None else {}))
    return buffer.getvalue()


def png_bytes(exif=None, text=None) -> bytes:
    from PIL.PngImagePlugin import PngInfo
    info = None
    if text:
        info = PngInfo()
        for key, value in text.items():
            info.add_text(key, value)
    buffer = io.BytesIO()
    base_image().save(buffer, "PNG", pnginfo=info, **({"exif": exif} if exif is not None else {}))
    return buffer.getvalue()


def inject_exif_thumbnail(jpeg: bytes, thumb: bytes) -> bytes:
    """Insert a hand-built APP1 EXIF segment whose IFD1 points at `thumb` (for thumbnail tests)."""
    ifd0 = struct.pack("<H", 0) + struct.pack("<I", 14)  # 0 entries, next IFD at byte 14
    thumb_offset = 14 + 2 + 2 * 12 + 4
    ifd1 = (struct.pack("<H", 2) + struct.pack("<HHII", 0x0201, 4, 1, thumb_offset)
            + struct.pack("<HHII", 0x0202, 4, 1, len(thumb)) + struct.pack("<I", 0))
    tiff = b"II*\x00" + struct.pack("<I", 8) + ifd0 + ifd1 + thumb
    payload = b"Exif\x00\x00" + tiff
    segment = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return jpeg[:2] + segment + jpeg[2:]
