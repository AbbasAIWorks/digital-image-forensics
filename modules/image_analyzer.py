"""Image analyzer: turns raw metadata into careful forensic observations.

Every result is a Finding with one of three levels:
  VERIFIED     - a fact measured directly from the file (e.g. "no EXIF block exists").
  OBSERVATION  - a pattern worth a closer look that often has innocent causes.
  ASSUMPTION   - something we cannot establish from the file alone.

No single indicator proves an image is fake or edited. This module never says so.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from modules.evidence_handler import EXTENSION_TO_FORMAT, Evidence, detect_format

VERIFIED, OBSERVATION, ASSUMPTION = "verified", "observation", "assumption"
EDITOR_KEYWORDS = ("photoshop", "lightroom", "gimp", "affinity", "snapseed", "pixelmator", "canva",
                   "picsart", "facetune", "capture one", "darktable", "luminar", "paint.net",
                   "imagemagick", "adobe", "acdsee", "paint shop")
_TIME_FORMAT = "%Y:%m:%d %H:%M:%S"


@dataclass
class Finding:
    level: str
    title: str
    detail: str

    def as_dict(self) -> dict:
        return asdict(self)


def parse_exif_time(text) -> datetime | None:
    try:
        return datetime.strptime(str(text).strip(), _TIME_FORMAT)
    except ValueError:
        return None


def general_assumptions() -> list[Finding]:
    return [
        Finding(ASSUMPTION, "Chain of custody is not established",
                "This tool records a hash and a time, but it cannot prove who handled the file before it was loaded."),
        Finding(ASSUMPTION, "Metadata is self-reported",
                "EXIF, XMP and PNG text are written by cameras or software and can be edited or forged without leaving a trace."),
        Finding(ASSUMPTION, "Capture time zone is unknown",
                "EXIF capture times usually have no time zone, so they are compared as 'local time of the device' only."),
    ]


def analyze_image(evidence: Evidence, props: dict, exif: dict, gps: dict,
                  jpeg: dict | None, png: dict | None, thumbnail_size: tuple | None = None) -> list[Finding]:
    findings: list[Finding] = []
    add = lambda level, title, detail: findings.append(Finding(level, title, detail))  # noqa: E731
    real = detect_format(evidence.data)
    ext = ("." + evidence.filename.rsplit(".", 1)[1].lower()) if "." in evidence.filename else ""

    # --- 1. File type ---------------------------------------------------------
    add(VERIFIED, "File type by signature", f"The first bytes identify the file as {real}.")
    expected = EXTENSION_TO_FORMAT.get(ext)
    if real == "UNKNOWN":
        add(OBSERVATION, "Unrecognised file signature", "The file does not start with a known image signature.")
    elif expected and expected != real:
        add(OBSERVATION, "Extension does not match content",
            f"The name ends with '{ext}' (expects {expected}) but the content is {real}. "
            "This happens when files are renamed, but can also be used to disguise a file type.")
    if not props.get("decodable"):
        add(OBSERVATION, "Image could not be fully decoded",
            f"Pillow reported: {props.get('error')}. The file may be corrupted, truncated or not a valid image.")

    # --- 2. Metadata presence ---------------------------------------------------
    flat = exif.get("flat", {})
    if exif["present"]:
        add(VERIFIED, "EXIF metadata present", f"{len(flat)} EXIF tag(s) were read.")
        if not flat.get("Make") and not flat.get("Model"):
            add(OBSERVATION, "Camera make/model missing",
                "EXIF exists but has no camera make or model. Some software rewrites EXIF and drops these fields.")
    else:
        add(VERIFIED, "No EXIF metadata found", "The file contains no readable EXIF block.")
        if real == "JPEG":
            add(OBSERVATION, "JPEG without EXIF",
                "Consistent with metadata being stripped, but also with screenshots, messaging apps, "
                "social media uploads and privacy tools. Absence alone proves nothing.")
        elif real == "PNG":
            add(OBSERVATION, "PNG without EXIF", "PNG files rarely carry camera EXIF, so this is normal.")

    # --- 3. Editing software ----------------------------------------------------
    software = flat.get("Software")
    texts = " ".join(str(v) for v in [software, jpeg and jpeg.get("xmp") and jpeg["xmp"][:5000]] if v).lower()
    if png:
        texts += " " + " ".join(t["value"].lower() for t in png["text"] if "software" in t["keyword"].lower())
    hits = sorted({k for k in EDITOR_KEYWORDS if k in texts})
    if hits:
        add(OBSERVATION, "Editing/processing software indicated",
            f"Metadata mentions: {', '.join(hits)} (Software tag: {software or 'n/a'}). The file passed through "
            "such software at some point; this does not say what was changed.")
    elif software:
        add(VERIFIED, "Software tag", f"Software = '{software}' (may be camera firmware, not an editor).")
    if jpeg and jpeg.get("has_photoshop_irb"):
        add(OBSERVATION, "Photoshop resource block present", "A Photoshop 'APP13' segment exists in the JPEG.")

    # --- 4. Timestamps ----------------------------------------------------------
    original = parse_exif_time(flat.get("DateTimeOriginal"))
    modified = parse_exif_time(flat.get("DateTime"))
    if original and modified and modified - original > timedelta(seconds=2):
        add(OBSERVATION, "Metadata modified after capture",
            f"DateTime ({modified}) is later than DateTimeOriginal ({original}). Normal after any re-save or export.")
    fs = evidence.fs_times
    if original and fs:
        fs_modified = fs["modified_utc"].replace(tzinfo=None, microsecond=0)
        if original - fs_modified > timedelta(hours=24):
            add(OBSERVATION, "Capture time is later than file modified time",
                f"EXIF says captured {original}; filesystem says last modified {fs_modified} UTC. "
                "Possible causes: wrong camera clock, time-zone effects, copied/restored file, or edited metadata.")
        else:
            add(VERIFIED, "Timestamp comparison",
                f"EXIF capture time {original}; filesystem modified time {fs_modified} UTC. No large contradiction found.")
        add(ASSUMPTION, "Filesystem times are unreliable",
            "File times change when files are copied, downloaded or extracted, and may not reflect the original.")
    elif original:
        add(OBSERVATION, "No filesystem timestamps available",
            "The image was supplied as an upload, so its filesystem dates could not be compared with EXIF dates.")

    # --- 5. Dimensions ------------------------------------------------------------
    ex_w, ex_h = flat.get("ExifImageWidth", flat.get("PixelXDimension")), flat.get("ExifImageHeight", flat.get("PixelYDimension"))
    if isinstance(ex_w, int) and isinstance(ex_h, int) and props.get("width"):
        if (ex_w, ex_h) != (props["width"], props["height"]):
            add(OBSERVATION, "EXIF dimensions differ from actual size",
                f"EXIF: {ex_w}x{ex_h}, actual: {props['width']}x{props['height']}. Typical after cropping/resizing "
                "in software that keeps the old EXIF.")
    if thumbnail_size and props.get("width"):
        t_ratio, m_ratio = thumbnail_size[0] / thumbnail_size[1], props["width"] / props["height"]
        if abs(t_ratio - m_ratio) > 0.05:
            add(OBSERVATION, "Embedded thumbnail has a different shape",
                f"Thumbnail ratio {t_ratio:.2f} vs image ratio {m_ratio:.2f}. Editors that crop an image often forget to update the thumbnail.")
        else:
            add(VERIFIED, "Embedded thumbnail matches image shape", "Thumbnail and image have the same aspect ratio.")

    # --- 6. Format-specific structure ------------------------------------------
    if jpeg and jpeg["is_jpeg"]:
        if jpeg["quality"]:
            q, diff = jpeg["quality"]
            add(VERIFIED, "Estimated JPEG quality",
                f"Quantization table matches quality ~{q} ({'exact' if diff == 0 else 'approximate, diff=' + str(diff)}).")
        if jpeg["trailing_bytes"]:
            add(OBSERVATION, "Data after JPEG end marker",
                f"{jpeg['trailing_bytes']} byte(s) follow the EOI marker. Some cameras append data legitimately; "
                "it can also hide extra content.")
        if jpeg["error"]:
            add(OBSERVATION, "JPEG structure problem", jpeg["error"])
    if png and png["is_png"]:
        if png["crc_errors"]:
            add(OBSERVATION, "PNG checksum errors", f"{png['crc_errors']} chunk(s) failed the CRC check (damage or tampering).")
        if png["trailing_bytes"]:
            add(OBSERVATION, "Data after PNG IEND chunk", f"{png['trailing_bytes']} byte(s) follow the final chunk.")
        if png["error"]:
            add(OBSERVATION, "PNG structure problem", png["error"])

    # --- 7. GPS ----------------------------------------------------------------
    if gps.get("present"):
        add(OBSERVATION, "GPS coordinates embedded", "Location data is sensitive; handle it carefully and do not publish it without permission.")
    return findings + general_assumptions()


def summarize_findings(findings: list[Finding]) -> str:
    counts = {lvl: sum(f.level == lvl for f in findings) for lvl in (VERIFIED, OBSERVATION, ASSUMPTION)}
    return (f"{counts[VERIFIED]} verified fact(s), {counts[OBSERVATION]} observation(s) and {counts[ASSUMPTION]} assumption(s). "
            "These are indicators for human review, not proof of manipulation or authenticity.")
