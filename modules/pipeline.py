"""Pipeline: runs every analysis module in the right order on one Evidence object.

The Streamlit app, the tests and the sample-report script all call this one
function, so there is a single, testable path from "evidence" to "results".
"""
from __future__ import annotations

import io
from datetime import datetime, timezone

from PIL import Image

from modules.evidence_handler import Evidence, detect_format
from modules.gps_extractor import extract_gps
from modules.image_analyzer import analyze_image, summarize_findings
from modules.jpeg_segments import extract_exif_thumbnail, parse_jpeg
from modules.metadata_extractor import extract_exif, extract_file_info, extract_image_properties
from modules.png_inspector import inspect_png


def analyze_evidence(evidence: Evidence) -> dict:
    """Analyse an Evidence object. Only reads evidence.data; never writes anything."""
    data = evidence.data
    real_format = detect_format(data)
    props = extract_image_properties(data)
    exif = extract_exif(data)
    gps = extract_gps(data)
    jpeg = parse_jpeg(data) if real_format == "JPEG" else None
    png = inspect_png(data) if real_format == "PNG" else None
    thumbnail = extract_exif_thumbnail(data, jpeg) if jpeg else None
    thumb_size = None
    if thumbnail:
        try:
            with Image.open(io.BytesIO(thumbnail)) as t:
                thumb_size = t.size
        except Exception:
            thumbnail = None
    findings = analyze_image(evidence, props, exif, gps, jpeg, png, thumb_size)
    return {
        "investigation_id": evidence.investigation_id,
        "analyzed_at_utc": datetime.now(timezone.utc),
        "acquired_at_utc": evidence.acquired_at_utc,
        "file_info": extract_file_info(evidence),
        "hashes": evidence.hashes,
        "props": props, "exif": exif, "gps": gps, "jpeg": jpeg, "png": png,
        "thumbnail": thumbnail,
        "findings": findings,
        "summary": summarize_findings(findings),
        # Evidence integrity checks done AFTER the analysis finished:
        "integrity_verified": evidence.verify_integrity(),
        "source_unchanged": evidence.verify_source_unchanged(),
    }
