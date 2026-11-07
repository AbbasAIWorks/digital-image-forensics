"""Metadata extractor: file info, image properties and EXIF.

EXIF is a block of "tags" (Make, Model, DateTimeOriginal ...) that cameras and
software write inside the image file. We read it with Pillow. Tags live in groups
called IFDs: IFD0 (main), Exif IFD (camera settings) and GPS IFD (location).
Remember: EXIF is SELF-REPORTED data. Anyone can edit or remove it.
"""
from __future__ import annotations

import io

from PIL import Image, ImageCms
from PIL.ExifTags import GPSTAGS, TAGS
from PIL.TiffImagePlugin import IFDRational

from modules.evidence_handler import Evidence, detect_format

EXIF_POINTER, GPS_POINTER, INTEROP_POINTER = 0x8769, 0x8825, 0xA005
_POINTERS = {EXIF_POINTER, GPS_POINTER, INTEROP_POINTER}

ORIENTATION_TEXT = {
    1: "Normal", 2: "Mirrored horizontally", 3: "Rotated 180 degrees",
    4: "Mirrored vertically", 5: "Mirrored + rotated 270 degrees clockwise",
    6: "Rotated 90 degrees clockwise", 7: "Mirrored + rotated 90 degrees clockwise",
    8: "Rotated 270 degrees clockwise",
}


def clean_value(value, limit: int = 200):
    """Turn raw EXIF values (rationals, bytes, tuples) into plain, printable Python values."""
    if isinstance(value, IFDRational):
        number = float(value) if value.denominator != 0 else None
        return None if number is None or number != number else round(number, 6)
    if isinstance(value, bytes):
        text = value.decode("utf-8", "replace").strip("\x00 ")
        printable = text and "\ufffd" not in text and all(c.isprintable() or c in "\n\t" for c in text)
        return text[:limit] if printable and len(text) <= limit else f"<{len(value)} bytes of binary data>"
    if isinstance(value, str):
        return value.strip("\x00 ")[:limit]
    if isinstance(value, (tuple, list)):
        items = [clean_value(v, limit) for v in value[:32]]
        return items + ["..."] if len(value) > 32 else items
    if isinstance(value, dict):
        return {str(k): clean_value(v, limit) for k, v in value.items()}
    return value


def load_exif_ifds(data: bytes) -> dict:
    """Return the raw EXIF groups as {"ifd0","exif","gps","interop"} (numeric tag ids)."""
    result = {"ifd0": {}, "exif": {}, "gps": {}, "interop": {}, "error": None}
    try:
        with Image.open(io.BytesIO(data)) as image:
            exif = image.getexif()
            result["ifd0"] = {k: v for k, v in exif.items() if k not in _POINTERS}
            result["exif"] = dict(exif.get_ifd(EXIF_POINTER))
            result["gps"] = dict(exif.get_ifd(GPS_POINTER))
            result["interop"] = dict(exif.get_ifd(INTEROP_POINTER))
    except Exception as error:  # damaged or unsupported file - report, do not crash
        result["error"] = f"{type(error).__name__}: {error}"
    return result


def _named(raw: dict, names: dict) -> dict:
    return {names.get(k, f"Unknown_0x{k:04X}"): clean_value(v) for k, v in raw.items()}


def _first(value):
    return value[0] if isinstance(value, list) and value else value


def _format_exposure(seconds):
    if not isinstance(seconds, (int, float)) or seconds <= 0:
        return None
    return f"{seconds:g} s" if seconds >= 1 else f"1/{round(1 / seconds)} s"


def _format_flash(value):
    if not isinstance(value, int):
        return None
    return f"{'Fired' if value & 1 else 'Did not fire'} (raw code {value})"


def extract_exif(data: bytes) -> dict:
    """Read EXIF and return {"present", "ifd0", "exif", "gps_raw", "summary", "error"}."""
    raw = load_exif_ifds(data)
    ifd0, exif_ifd = _named(raw["ifd0"], TAGS), _named(raw["exif"], TAGS)
    gps_named = _named(raw["gps"], GPSTAGS)
    flat = {**ifd0, **exif_ifd}
    orientation = flat.get("Orientation")
    iso = _first(flat.get("ISOSpeedRatings", flat.get("PhotographicSensitivity")))
    aperture, focal = flat.get("FNumber"), flat.get("FocalLength")
    summary = {
        "Camera manufacturer": flat.get("Make"),
        "Camera model": flat.get("Model"),
        "Lens model": flat.get("LensModel"),
        "Lens manufacturer": flat.get("LensMake"),
        "Captured (DateTimeOriginal)": flat.get("DateTimeOriginal"),
        "Digitized (DateTimeDigitized)": flat.get("DateTimeDigitized"),
        "Last modified (DateTime)": flat.get("DateTime"),
        "Time zone offset": flat.get("OffsetTimeOriginal", flat.get("OffsetTime")),
        "Software": flat.get("Software"),
        "Orientation": f"{orientation} - {ORIENTATION_TEXT.get(orientation, 'unknown')}" if orientation else None,
        "Exposure time": _format_exposure(flat.get("ExposureTime")),
        "ISO": iso,
        "Aperture": f"f/{aperture:g}" if isinstance(aperture, (int, float)) else None,
        "Focal length": f"{focal:g} mm" if isinstance(focal, (int, float)) else None,
        "Flash": _format_flash(flat.get("Flash")),
        "Copyright": flat.get("Copyright"),
        "Author / Artist": flat.get("Artist"),
    }
    return {
        "present": bool(raw["ifd0"] or raw["exif"] or raw["gps"]),
        "ifd0": ifd0, "exif": exif_ifd, "gps_raw": gps_named,
        "summary": summary, "flat": flat, "error": raw["error"],
    }


def extract_file_info(evidence: Evidence) -> dict:
    name = evidence.filename
    return {
        "Filename": name,
        "Extension": ("." + name.rsplit(".", 1)[1].lower()) if "." in name else "(none)",
        "Size (bytes)": evidence.size,
        "Size (KB)": round(evidence.size / 1024, 2),
        "Size (MB)": round(evidence.size / (1024 * 1024), 4),
        "Format by file signature": detect_format(evidence.data),
    }


def extract_image_properties(data: bytes) -> dict:
    """Open the image and read width/height/mode/dpi/profile. Never raises."""
    props = {"decodable": False, "error": None}
    try:
        with Image.open(io.BytesIO(data)) as image:
            props.update({
                "format": image.format, "format_description": image.format_description,
                "mode": image.mode, "width": image.width, "height": image.height,
                "megapixels": round(image.width * image.height / 1_000_000, 2),
                "channels": len(image.getbands()),
                "frames": getattr(image, "n_frames", 1),
                "has_transparency": "transparency" in image.info or "A" in image.getbands(),
            })
            dpi = image.info.get("dpi")
            props["resolution"] = (f"{float(dpi[0]):g} x {float(dpi[1]):g} DPI" if dpi else "not specified")
            icc = image.info.get("icc_profile")
            props["color_profile"] = "none embedded"
            if icc:
                try:
                    profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                    props["color_profile"] = ImageCms.getProfileDescription(profile).strip()
                except Exception:
                    props["color_profile"] = "ICC profile present (name unreadable)"
            image.load()  # forces full decode: catches truncated / corrupted pixel data
            props["decodable"] = True
    except Exception as error:
        props["error"] = f"{type(error).__name__}: {error}"
    return props


def flatten_metadata(props: dict, exif: dict) -> dict:
    """One flat {name: text} dictionary - used for comparing two images."""
    flat = {}
    for key in ("format", "mode", "width", "height", "resolution", "color_profile"):
        if props.get(key) is not None:
            flat[f"Image: {key}"] = str(props[key])
    for group in ("ifd0", "exif", "gps_raw"):
        for key, value in exif.get(group, {}).items():
            flat[f"EXIF {group}: {key}"] = str(value)
    return flat
