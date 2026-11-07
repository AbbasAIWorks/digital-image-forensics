"""PNG chunk inspector.

A PNG is a signature followed by "chunks": 4-byte length, 4-letter type, data,
4-byte CRC (a checksum). Text chunks (tEXt, zTXt, iTXt) and eXIf can carry metadata.
We verify every CRC and look for bytes hidden after the final IEND chunk.
"""
from __future__ import annotations

import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_COLOR_TYPES = {0: "greyscale", 2: "RGB", 3: "palette", 4: "greyscale+alpha", 6: "RGBA"}
_MAX_DECOMPRESSED = 100_000  # cap decompression so a "zip bomb" chunk cannot eat memory


def _inflate(data: bytes) -> str:
    try:
        return zlib.decompressobj().decompress(data, _MAX_DECOMPRESSED).decode("utf-8", "replace")
    except zlib.error:
        return "<could not decompress>"


def _summarize(kind: str, body: bytes, out: dict) -> str:
    try:
        if kind == "IHDR" and len(body) >= 13:
            w, h, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", body[:13])
            return f"{w} x {h} px, {depth}-bit, {_COLOR_TYPES.get(color, color)}, interlace={interlace}"
        if kind == "tEXt":
            key, _, value = body.partition(b"\x00")
            key, value = key.decode("latin-1"), value.decode("latin-1")[:300]
            out["text"].append({"chunk": kind, "keyword": key, "value": value})
            return f"{key}: {value[:80]}"
        if kind == "zTXt":
            key, _, rest = body.partition(b"\x00")
            value = _inflate(rest[1:])[:300]
            out["text"].append({"chunk": kind, "keyword": key.decode("latin-1"), "value": value})
            return f"{key.decode('latin-1')}: {value[:80]} (compressed)"
        if kind == "iTXt":
            key, _, rest = body.partition(b"\x00")
            flag, rest = rest[0], rest[2:]
            _lang, _, rest = rest.partition(b"\x00")
            _trans, _, text = rest.partition(b"\x00")
            value = (_inflate(text) if flag else text.decode("utf-8", "replace"))[:300]
            out["text"].append({"chunk": kind, "keyword": key.decode("latin-1"), "value": value})
            return f"{key.decode('latin-1')}: {value[:80]}"
        if kind == "eXIf":
            out["has_exif_chunk"] = True
            return f"EXIF data ({len(body)} bytes)"
        if kind == "pHYs" and len(body) >= 9:
            x, y, unit = struct.unpack(">IIB", body[:9])
            return f"{x} x {y} pixels per {'metre' if unit == 1 else 'unknown unit'}"
        if kind == "tIME" and len(body) >= 7:
            y, mo, d, h, mi, s = struct.unpack(">HBBBBB", body[:7])
            return f"Last modified {y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d} (UTC)"
        if kind == "iCCP":
            return "ICC profile: " + body.split(b"\x00", 1)[0].decode("latin-1")
        if kind == "gAMA" and len(body) >= 4:
            return f"Gamma {struct.unpack('>I', body[:4])[0] / 100000:g}"
    except (struct.error, IndexError, UnicodeDecodeError):
        return "<unreadable chunk data>"
    return ""


def inspect_png(data: bytes) -> dict:
    """Walk the PNG chunks. Never raises; problems are listed in 'error'/'crc_errors'."""
    out = {"is_png": data.startswith(PNG_SIGNATURE), "chunks": [], "text": [], "crc_errors": 0,
           "trailing_bytes": 0, "iend_found": False, "error": None, "has_exif_chunk": False}
    if not out["is_png"]:
        out["error"] = "File does not start with the PNG signature."
        return out
    pos, size = 8, len(data)
    while pos + 12 <= size:
        length = int.from_bytes(data[pos:pos + 4], "big")
        raw_type = data[pos + 4:pos + 8]
        if not raw_type.isalpha():
            out["error"] = f"Invalid chunk type at offset {pos}."
            break
        if pos + 12 + length > size:
            out["error"] = f"Chunk {raw_type.decode()} at offset {pos} is truncated."
            break
        body = data[pos + 8:pos + 8 + length]
        stored_crc = int.from_bytes(data[pos + 8 + length:pos + 12 + length], "big")
        crc_ok = (zlib.crc32(raw_type + body) & 0xFFFFFFFF) == stored_crc
        if not crc_ok:
            out["crc_errors"] += 1
        kind = raw_type.decode()
        out["chunks"].append({"offset": pos, "type": kind, "length": length, "crc_ok": crc_ok,
                              "summary": _summarize(kind, body, out)})
        pos += 12 + length
        if kind == "IEND":
            out["iend_found"] = True
            out["trailing_bytes"] = size - pos
            break
    if not out["iend_found"] and out["error"] is None:
        out["error"] = "IEND chunk not found - the file may be truncated."
    return out
