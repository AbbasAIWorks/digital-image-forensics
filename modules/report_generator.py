"""PDF report generator (ReportLab).

The report separates VERIFIED facts, OBSERVATIONS and ASSUMPTIONS, repeats the
limitations, and by default WITHHOLDS GPS coordinates (privacy). All text that
comes from the image (metadata) is XML-escaped first, because ReportLab treats
'<' and '&' as markup and hostile metadata could otherwise break the PDF.
"""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from modules.ela_analyzer import image_to_png_bytes
from modules.image_analyzer import ASSUMPTION, OBSERVATION, VERIFIED

_styles = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10, textColor=colors.HexColor("#444444"))
H1 = ParagraphStyle("h1", parent=_styles["Title"], fontSize=20, textColor=colors.HexColor("#0b3d5c"))
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontSize=13, textColor=colors.HexColor("#0b3d5c"), spaceBefore=10, keepWithNext=1)
NAVY, LIGHT = colors.HexColor("#0b3d5c"), colors.HexColor("#eef4f8")

LIMITATIONS = [
    "This report is produced by an educational tool and is not a certified forensic examination.",
    "Metadata can be missing, edited, copied or forged. Findings are indicators, not proof.",
    "No single indicator proves an image is fake, manipulated or authentic.",
    "GPS data does not prove the current or exact location of a person.",
    "Error Level Analysis is a visual aid with known false positives and false negatives.",
    "A hash proves the file did not change after loading; it does not prove who handled it before (chain of custody).",
]


def _p(text, style=BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _table(rows: list[tuple], widths=(55 * mm, 115 * mm), header: tuple | None = None) -> Table:
    data = ([[_p(h, BODY) for h in header]] if header else []) + [[_p(a, SMALL), _p(b, BODY)] for a, b in rows]
    table = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b8c7d1")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("BACKGROUND", (0, 0), (0, -1), LIGHT)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    table.setStyle(TableStyle(style))
    return table


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.grey)
    canvas.drawString(15 * mm, 8 * mm, "Digital Image Forensics & Metadata Analyzer - educational report")
    canvas.drawRightString(195 * mm, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_pdf(analysis: dict, include_gps: bool = False, ela_result: dict | None = None,
                 analyst: str = "", compress: bool = True) -> bytes:
    """Build the PDF and return it as bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=16 * mm,
                            pageCompression=1 if compress else 0,
                            title=f"Investigation {analysis['investigation_id']}", author=analyst or "Analyst")
    story = [Paragraph("Digital Image Forensics Report", H1)]
    fi, props = analysis["file_info"], analysis["props"]

    story.append(_table([
        ("Investigation ID", analysis["investigation_id"]),
        ("Analyst", analyst or "(not provided)"),
        ("Evidence loaded (UTC)", f"{analysis['acquired_at_utc']:%Y-%m-%d %H:%M:%S}"),
        ("Analysis finished (UTC)", f"{analysis['analyzed_at_utc']:%Y-%m-%d %H:%M:%S}"),
        ("Original filename", fi["Filename"]),
    ]))

    story += [Paragraph("1. Evidence integrity", H2), _table([
        ("SHA-256 (before analysis)", analysis["hashes"]["sha256"]),
        ("In-memory copy unchanged after analysis", "Yes (re-hash matched)" if analysis["integrity_verified"] else "NO - MISMATCH"),
        ("Original file on disk unchanged", {True: "Yes (re-hash matched)", False: "NO - MISMATCH or unreadable",
                                              None: "Not applicable (browser upload; no file on disk to re-check)"}[analysis["source_unchanged"]]),
    ])]

    story += [Paragraph("2. File and image properties", H2), _table(
        [(k, v) for k, v in fi.items()] + [
            ("Dimensions", f"{props.get('width')} x {props.get('height')} px" if props.get("width") else "unknown"),
            ("Format / mode", f"{props.get('format')} / {props.get('mode')}"),
            ("Resolution", props.get("resolution", "n/a")),
            ("Colour profile", props.get("color_profile", "n/a")),
            ("Fully decodable", "Yes" if props.get("decodable") else f"No ({props.get('error')})"),
        ])]

    exif = analysis["exif"]
    story.append(Paragraph("3. Extracted EXIF metadata", H2))
    rows = [(k, v) for k, v in exif["summary"].items() if v not in (None, "")]
    story.append(_table(rows) if rows else _p("No EXIF metadata found in the file."))

    story.append(Paragraph("4. GPS information", H2))
    gps = analysis["gps"]
    if not gps["present"]:
        story.append(_p("No GPS coordinates found."))
    elif include_gps:
        story.append(_table([("Coordinates", gps["readable"]), ("Decimal", f"{gps['latitude']}, {gps['longitude']}"),
                             ("Altitude (m)", gps.get("altitude_m")), ("Map link (not contacted by this tool)", gps["map_link"])]))
    else:
        story.append(_p("GPS coordinates are present in the file but were WITHHELD from this report for privacy. "
                        "Re-generate with the 'include GPS' option only if you are authorised to disclose them."))
    story.append(Spacer(1, 3))
    story.append(_p(gps["warnings"][0], SMALL))

    story += [Paragraph("5. Cryptographic hashes", H2), _table([(k.upper(), v) for k, v in analysis["hashes"].items()])]

    findings = analysis["findings"]
    for number, (level, label) in enumerate(
            ((VERIFIED, "Verified findings (measured directly from the file)"),
             (OBSERVATION, "Observations (worth review; often have innocent causes)"),
             (ASSUMPTION, "Assumptions and unverifiable points")), start=6):
        story.append(Paragraph(f"{number}. {label}", H2))
        items = [f for f in findings if f.level == level]
        story.append(_table([(f.title, f.detail) for f in items]) if items else _p("None recorded."))

    if ela_result:
        story.append(Paragraph("9. Error Level Analysis (visual aid only)", H2))
        story.append(_p(f"Re-save quality {ela_result['quality']}; max difference {ela_result['max_diff']:.0f}, "
                        f"mean {ela_result['mean_diff']}, 99th percentile {ela_result['p99_diff']}."))
        img = ela_result["image"]
        width = min(120 * mm, img.width * 0.3 * mm)
        height = width * img.height / img.width
        story.append(KeepTogether([RLImage(io.BytesIO(image_to_png_bytes(img)), width=width, height=height)]))
        for line in ela_result["limitations"]:
            story.append(_p("- " + line, SMALL))

    story += [Paragraph("Warnings and limitations", H2)] + [_p("- " + t, BODY) for t in LIMITATIONS]
    story += [Paragraph("Analysis summary", H2), _p(analysis["summary"])]
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
