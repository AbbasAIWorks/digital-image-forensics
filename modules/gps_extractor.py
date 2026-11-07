"""GPS extractor: reads location tags from EXIF and formats them.

IMPORTANT: GPS metadata is NOT proof of where a person is or was. It can be
missing, wrong, edited, copied from another photo, or recorded with poor accuracy.
Treat coordinates as a lead to verify, never as a fact about a person.
"""
from __future__ import annotations

from modules.metadata_extractor import clean_value, load_exif_ifds
from PIL.ExifTags import GPSTAGS

GPS_WARNING = (
    "GPS metadata can be missing, edited, inaccurate or outdated. It does NOT prove "
    "the current or exact location of a person. Verify with other evidence."
)


def dms_to_decimal(dms, ref: str) -> float | None:
    """Convert degrees/minutes/seconds to a decimal number (south and west are negative)."""
    try:
        degrees, minutes, seconds = (float(x) for x in dms)
    except (TypeError, ValueError):
        return None
    value = degrees + minutes / 60 + seconds / 3600
    return -value if str(ref).upper() in ("S", "W") else value


def format_dms(decimal: float, positive: str, negative: str) -> str:
    hemisphere = positive if decimal >= 0 else negative
    decimal = abs(decimal)
    degrees = int(decimal)
    minutes = int((decimal - degrees) * 60)
    seconds = (decimal - degrees - minutes / 60) * 3600
    return f"{degrees}\u00b0 {minutes}' {seconds:.2f}\" {hemisphere}"


def extract_gps(data: bytes) -> dict:
    """Return {"present": False, ...} or full GPS details with warnings."""
    raw = load_exif_ifds(data)["gps"]
    gps = {GPSTAGS.get(k, f"Unknown_0x{k:04X}"): clean_value(v) for k, v in raw.items()}
    result = {"present": False, "raw": gps, "warnings": [GPS_WARNING]}
    lat = dms_to_decimal(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef", "N"))
    lon = dms_to_decimal(gps.get("GPSLongitude"), gps.get("GPSLongitudeRef", "E"))
    if lat is None or lon is None:
        if gps:
            result["warnings"].append("GPS tags exist but latitude/longitude are missing or unreadable.")
        return result
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        result["warnings"].append("GPS values are outside valid ranges - metadata is corrupt or tampered.")
        return result
    altitude = gps.get("GPSAltitude")
    if isinstance(altitude, (int, float)):
        ref = raw.get(5)  # raw GPSAltitudeRef: 0 = above sea level, 1 = below
        altitude = -abs(altitude) if ref in (1, b"\x01") else altitude
    result.update({
        "present": True,
        "latitude": round(lat, 6), "longitude": round(lon, 6),
        "readable": f"{format_dms(lat, 'N', 'S')}, {format_dms(lon, 'E', 'W')}",
        "altitude_m": altitude,
        "direction_deg": gps.get("GPSImgDirection"),
        "gps_time_utc": gps.get("GPSTimeStamp"),
        "gps_date": gps.get("GPSDateStamp"),
        # A plain text link. The tool never contacts this site; YOU choose to open it.
        "map_link": f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}",
    })
    return result
