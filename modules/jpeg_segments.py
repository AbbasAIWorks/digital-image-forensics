"""JPEG segment inspector.

A JPEG is a list of "segments", each starting with 0xFF and a marker byte:
  SOI (start), APP0/APP1... (metadata such as JFIF, EXIF, XMP), DQT (quantization
  tables = compression strength), SOF (width/height), SOS (image data), EOI (end).
Looking at the segment list shows what software wrote the file and whether extra
bytes were appended after the end marker.
"""
from __future__ import annotations

import struct

_STANDALONE = {0x01, 0xD8, 0xD9} | set(range(0xD0, 0xD8))  # markers with no length field
_NAMES = {0xD8: "SOI", 0xD9: "EOI", 0xDA: "SOS", 0xDB: "DQT", 0xC4: "DHT", 0xDD: "DRI", 0xFE: "COM"}
_NAMES.update({0xE0 + n: f"APP{n}" for n in range(16)})
_NAMES.update({m: f"SOF{m - 0xC0}" for m in range(0xC0, 0xD0) if m not in (0xC4, 0xC8, 0xCC)})

# Zig-zag order: how the 64 table values are stored inside the file.
_ZIGZAG = [0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27,
           20, 13, 6, 7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51,
           58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63]
_STD_LUMA = [16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
             14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
             49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99]


def estimate_quality(table: list[int]) -> tuple[int, int]:
    """Guess the JPEG 'quality' (1-100) by matching the table to the standard one.

    Returns (quality, difference). difference 0 means an exact match with the
    common libjpeg formula; a larger number means custom tables (some cameras/software).
    """
    best = (0, 10 ** 9)
    for quality in range(1, 101):
        scale = 5000 / quality if quality < 50 else 200 - 2 * quality
        candidate = [min(255, max(1, int((v * scale + 50) / 100))) for v in _STD_LUMA]
        diff = sum(abs(a - b) for a, b in zip(candidate, table))
        if diff < best[1]:
            best = (quality, diff)
    return best


def _summarize(marker: int, payload: bytes, out: dict) -> str:
    name = _NAMES.get(marker, f"0x{marker:02X}")
    if name.startswith("APP"):
        ident = payload.split(b"\x00", 1)[0][:40]
        if ident.startswith(b"JFIF") and len(payload) >= 12:
            return f"JFIF v{payload[5]}.{payload[6]:02d}, density units={payload[7]}"
        if payload.startswith(b"Exif\x00\x00"):
            out["has_exif_segment"] = True
            return f"EXIF block ({len(payload) - 6} bytes)"
        if payload.startswith(b"http://ns.adobe.com/xap/1.0/"):
            out["xmp"] = payload[29:].decode("utf-8", "replace")[:20000]
            return f"XMP packet ({len(payload) - 29} bytes)"
        if payload.startswith(b"ICC_PROFILE"):
            return "ICC colour profile data"
        if payload.startswith(b"Photoshop 3.0"):
            out["has_photoshop_irb"] = True
            return "Photoshop image resources (Adobe software marker)"
        if payload.startswith(b"Adobe"):
            return "Adobe APP14 marker"
        return f"APP data, identifier: {ident.decode('latin-1', 'replace')!r}"
    if name == "DQT":
        i, ids = 0, []
        while i < len(payload):
            precision, table_id = payload[i] >> 4, payload[i] & 0x0F
            size = 128 if precision else 64
            raw = payload[i + 1:i + 1 + (size)]
            if len(raw) < size:
                break
            values = list(struct.unpack(">64H" if precision else "64B", raw))
            natural = [0] * 64
            for pos, v in enumerate(values):
                natural[_ZIGZAG[pos]] = v
            out["quant_tables"][table_id] = natural
            ids.append(table_id)
            i += 1 + size
        return f"Quantization table id(s): {ids}"
    if name.startswith("SOF") and len(payload) >= 6:
        precision, height, width, comps = struct.unpack(">BHHB", payload[:6])
        out["dimensions"] = (width, height)
        return f"{width} x {height} px, {precision}-bit, {comps} component(s)"
    if name == "COM":
        return "Comment: " + payload.decode("utf-8", "replace")[:200]
    if name == "DRI" and len(payload) >= 2:
        return f"Restart interval {int.from_bytes(payload[:2], 'big')}"
    return ""


def parse_jpeg(data: bytes) -> dict:
    """Walk through the JPEG segments. Never raises; problems go into 'error'."""
    out = {"is_jpeg": data[:2] == b"\xff\xd8", "segments": [], "trailing_bytes": 0, "eoi_found": False,
           "sos_found": False, "error": None, "quality": None, "xmp": None, "has_exif_segment": False,
           "has_photoshop_irb": False, "dimensions": None, "quant_tables": {}}
    if not out["is_jpeg"]:
        out["error"] = "File does not start with the JPEG SOI marker (FF D8)."
        return out
    size, pos = len(data), 0
    while pos < size:
        start = pos
        if data[pos] != 0xFF:
            out["error"] = f"Expected a marker at offset {pos} but found 0x{data[pos]:02X}."
            break
        while pos < size and data[pos] == 0xFF:  # skip optional 0xFF padding
            pos += 1
        if pos >= size:
            break
        marker = data[pos]
        pos += 1
        name = _NAMES.get(marker, f"0x{marker:02X}")
        if marker == 0x00:
            out["error"] = f"Invalid marker FF 00 at offset {start}."
            break
        if marker in _STANDALONE:
            out["segments"].append({"offset": start, "name": name, "length": 2, "summary": "", "data_offset": pos, "data_length": 0})
            if marker == 0xD9:
                out["eoi_found"] = True
                out["trailing_bytes"] = size - pos
                break
            continue
        if pos + 2 > size:
            out["error"] = "File ends in the middle of a segment header."
            break
        length = int.from_bytes(data[pos:pos + 2], "big")
        if length < 2 or pos + length > size:
            out["error"] = f"Segment {name} at offset {start} is truncated or has an invalid length."
            break
        payload = data[pos + 2:pos + length]
        out["segments"].append({"offset": start, "name": name, "length": length + 2,
                                "summary": _summarize(marker, payload, out),
                                "data_offset": pos + 2, "data_length": length - 2})
        pos += length
        if marker == 0xDA:  # skip the compressed image data until the next real marker
            out["sos_found"] = True
            while True:
                i = data.find(b"\xff", pos)
                if i == -1 or i + 1 >= size:
                    pos = size
                    break
                nxt = data[i + 1]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    pos = i + 2
                elif nxt == 0xFF:
                    pos = i + 1
                else:
                    pos = i
                    break
    if not out["eoi_found"] and out["error"] is None:
        out["error"] = "End-of-image marker (FF D9) not found - the file may be truncated."
    if 0 in out["quant_tables"]:
        out["quality"] = estimate_quality(out["quant_tables"][0])
    return out


def _thumbnail_from_tiff(tiff: bytes) -> bytes | None:
    """Follow the EXIF (TIFF) structure to IFD1, which stores the embedded thumbnail."""
    try:
        endian = {b"II": "<", b"MM": ">"}.get(tiff[:2])
        if endian is None or struct.unpack(endian + "H", tiff[2:4])[0] != 42:
            return None
        ifd0 = struct.unpack(endian + "I", tiff[4:8])[0]
        count0 = struct.unpack(endian + "H", tiff[ifd0:ifd0 + 2])[0]
        pos = ifd0 + 2 + 12 * count0
        ifd1 = struct.unpack(endian + "I", tiff[pos:pos + 4])[0]
        if ifd1 == 0:
            return None
        count1 = struct.unpack(endian + "H", tiff[ifd1:ifd1 + 2])[0]
        offset = length = None
        for i in range(min(count1, 64)):
            entry = tiff[ifd1 + 2 + 12 * i: ifd1 + 14 + 12 * i]
            tag, kind = struct.unpack(endian + "HH", entry[:4])
            value = struct.unpack(endian + ("H" if kind == 3 else "I"), entry[8:10] if kind == 3 else entry[8:12])[0]
            if tag == 0x0201:
                offset = value
            elif tag == 0x0202:
                length = value
        if offset is None or length is None:
            return None
        thumb = tiff[offset:offset + length]
        return thumb if thumb[:2] == b"\xff\xd8" else None
    except (struct.error, IndexError):
        return None


def extract_exif_thumbnail(data: bytes, parsed: dict | None = None) -> bytes | None:
    """Return the embedded EXIF thumbnail (JPEG bytes) or None if there is none."""
    parsed = parsed or parse_jpeg(data)
    for seg in parsed["segments"]:
        if seg["name"] == "APP1":
            payload = data[seg["data_offset"]:seg["data_offset"] + seg["data_length"]]
            if payload.startswith(b"Exif\x00\x00"):
                return _thumbnail_from_tiff(payload[6:])
    return None
