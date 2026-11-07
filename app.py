"""Digital Image Forensics & Metadata Analyzer - Streamlit dashboard.

Run with:   streamlit run app.py

This file only draws pages. All real work happens in the modules/ folder, so
every button below is connected to a tested backend function.
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image

from modules.ela_analyzer import run_ela
from modules.evidence_handler import EvidenceError, create_evidence
from modules.hash_calculator import compute_hashes, verify_hash
from modules.image_analyzer import ASSUMPTION, OBSERVATION, VERIFIED
from modules.image_comparator import compare_images
from modules.metadata_extractor import flatten_metadata
from modules.pipeline import analyze_evidence
from modules.report_generator import generate_pdf

PAGES = ["Dashboard", "Upload Image", "Metadata Extraction", "GPS Information", "Forensic Analysis",
         "Hash Calculator", "Image Comparison", "Investigation Report", "About the Project"]
IMAGE_TYPES = ["jpg", "jpeg", "png", "tif", "tiff", "webp", "bmp", "gif"]
REPORTS_DIR = Path(__file__).parent / "reports"

CSS = """
<style>
.hero {background: linear-gradient(90deg,#0b3d5c,#1d6fa5); color:white; padding:1.1rem 1.4rem;
       border-radius:12px; margin-bottom:1rem;}
.hero h1 {margin:0; font-size:1.7rem; color:white;} .hero p {margin:.2rem 0 0 0; opacity:.9;}
</style>
"""


def table(mapping: dict) -> pd.DataFrame:
    """Dict -> two-column table. Everything becomes text to avoid display errors."""
    return pd.DataFrame([{"Field": str(k), "Value": "" if v is None else str(v)} for k, v in mapping.items()])


def current():
    """Return the analysis of the loaded image, or stop the page with a hint."""
    if "evidence" not in st.session_state:
        st.info("No image loaded yet. Open **Upload Image** in the sidebar first.")
        st.stop()
    return st.session_state["evidence"], st.session_state["analysis"]


def load_upload(uploaded) -> None:
    """Create Evidence (hash first!) and run the full analysis, once per distinct upload."""
    data = uploaded.getvalue()
    key = (uploaded.name, len(data))
    if st.session_state.get("upload_key") == key:
        return
    try:
        evidence = create_evidence(data, uploaded.name)
    except EvidenceError as error:
        st.error(f"Could not accept this file: {error}")
        return
    st.session_state.update(evidence=evidence, analysis=analyze_evidence(evidence), upload_key=key)
    for stale in ("ela", "report_pdf"):
        st.session_state.pop(stale, None)


# ------------------------------------------------------------------ pages
def page_dashboard():
    st.markdown('<div class="hero"><h1>Digital Image Forensics &amp; Metadata Analyzer</h1>'
                "<p>Local, educational image examination - nothing leaves your computer.</p></div>", unsafe_allow_html=True)
    if "evidence" not in st.session_state:
        st.info("Start with **Upload Image**. Only analyse images you own or have permission to examine.")
        return
    evidence, a = current()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("File", evidence.filename)
    c2.metric("Size", f"{a['file_info']['Size (KB)']} KB")
    c3.metric("Dimensions", f"{a['props'].get('width', '?')} x {a['props'].get('height', '?')}")
    c4.metric("EXIF", "Present" if a["exif"]["present"] else "Missing")
    c5, c6, c7 = st.columns(3)
    c5.metric("GPS", "Present" if a["gps"]["present"] else "None")
    c6.metric("Observations", sum(f.level == OBSERVATION for f in a["findings"]))
    c7.metric("Integrity re-check", "OK" if a["integrity_verified"] else "MISMATCH")
    st.caption(f"Investigation ID: {a['investigation_id']}")
    st.code(f"SHA-256: {evidence.sha256}")
    st.write(a["summary"])


def page_upload():
    st.header("Upload Image")
    st.warning("Only upload images you own or are authorised to examine. The file is analysed in memory; "
               "it is never modified and never sent to any online service.")
    uploaded = st.file_uploader("Choose an image", type=IMAGE_TYPES)
    if uploaded is not None:
        load_upload(uploaded)
    if "evidence" in st.session_state:
        evidence, a = current()
        st.success(f"Evidence loaded: {evidence.filename}")
        st.write(f"**Investigation ID:** {a['investigation_id']}  \n**Loaded (UTC):** {evidence.acquired_at_utc:%Y-%m-%d %H:%M:%S}")
        st.code(f"SHA-256 (taken before analysis): {evidence.sha256}")
        if a["props"].get("decodable"):
            st.image(evidence.data, caption="Preview (display only - the evidence copy is untouched)")
        else:
            st.error(f"This file could not be fully decoded as an image: {a['props'].get('error')}. "
                     "The other pages still show what could be read.")


def page_metadata():
    st.header("Metadata Extraction")
    evidence, a = current()
    tabs = st.tabs(["File & image", "EXIF summary", "All EXIF tags", "File structure", "Thumbnail"])
    with tabs[0]:
        st.dataframe(table(a["file_info"]), hide_index=True)
        props = {k: v for k, v in a["props"].items() if k not in ("decodable", "error")}
        st.dataframe(table(props), hide_index=True)
        if a["props"].get("error"):
            st.warning(a["props"]["error"])
    with tabs[1]:
        if not a["exif"]["present"]:
            st.info("No EXIF metadata found. This alone does not prove anything (see Forensic Analysis).")
        st.dataframe(table({k: v for k, v in a["exif"]["summary"].items()}), hide_index=True)
    with tabs[2]:
        for title, key in (("Main (IFD0)", "ifd0"), ("Exif (camera settings)", "exif")):
            st.subheader(title)
            st.dataframe(table(a["exif"][key]), hide_index=True) if a["exif"][key] else st.caption("empty")
        if a["jpeg"] and a["jpeg"].get("xmp"):
            with st.expander("XMP packet (raw text)"):
                st.text(a["jpeg"]["xmp"][:5000])
    with tabs[3]:
        if a["jpeg"] and a["jpeg"]["is_jpeg"]:
            st.subheader("JPEG segments")
            st.dataframe(pd.DataFrame([{"Offset": s["offset"], "Segment": s["name"], "Bytes": s["length"], "Details": s["summary"]}
                                       for s in a["jpeg"]["segments"]]), hide_index=True)
            if a["jpeg"]["error"]:
                st.warning(a["jpeg"]["error"])
        elif a["png"] and a["png"]["is_png"]:
            st.subheader("PNG chunks")
            st.dataframe(pd.DataFrame([{"Offset": c["offset"], "Chunk": c["type"], "Bytes": c["length"],
                                        "CRC ok": c["crc_ok"], "Details": c["summary"]} for c in a["png"]["chunks"]]), hide_index=True)
            if a["png"]["error"]:
                st.warning(a["png"]["error"])
        else:
            st.info("Segment/chunk inspection is available for JPEG and PNG files only.")
    with tabs[4]:
        if a["thumbnail"]:
            st.image(a["thumbnail"], caption="Embedded EXIF thumbnail")
        else:
            st.info("No embedded EXIF thumbnail found.")


def page_gps():
    st.header("GPS Information")
    _, a = current()
    g = a["gps"]
    st.warning(g["warnings"][0])
    if not g["present"]:
        st.info("No usable GPS coordinates in this file.")
        for note in g["warnings"][1:]:
            st.caption(note)
        return
    st.caption("Coordinates are sensitive personal data. Do not publish them without authorisation.")
    c1, c2 = st.columns(2)
    c1.metric("Latitude", g["latitude"])
    c2.metric("Longitude", g["longitude"])
    st.dataframe(table({"Readable format": g["readable"], "Altitude (m)": g["altitude_m"],
                        "Direction (degrees)": g["direction_deg"], "GPS time (UTC)": g["gps_time_utc"],
                        "GPS date": g["gps_date"]}), hide_index=True)
    st.markdown(f"[Open these coordinates in OpenStreetMap (opens your browser; this tool sends nothing)]({g['map_link']})")


def page_forensics():
    st.header("Forensic Analysis")
    evidence, a = current()
    st.caption("No single indicator proves an image is fake or authentic. Read every item with its limitations.")
    for level, label, icon in ((VERIFIED, "Verified findings", "OK"), (OBSERVATION, "Observations", "?"), (ASSUMPTION, "Assumptions", "!")):
        items = [f for f in a["findings"] if f.level == level]
        with st.expander(f"{label} ({len(items)})", expanded=level != ASSUMPTION):
            for f in items:
                st.markdown(f"**[{icon}] {f.title}**  \n{f.detail}")
    st.subheader("Error Level Analysis (ELA)")
    st.caption("A visual aid only - see the limitations below the result.")
    quality = st.slider("Re-save JPEG quality", 50, 100, 90)
    if st.button("Run ELA"):
        try:
            st.session_state["ela"] = run_ela(evidence.data, quality)
        except Exception as error:
            st.session_state.pop("ela", None)
            st.error(f"ELA could not be run on this file: {error}")
    ela = st.session_state.get("ela")
    if ela:
        c1, c2 = st.columns(2)
        c1.image(evidence.data, caption="Original")
        c2.image(ela["image"], caption=f"ELA (quality {ela['quality']}, brightened x{ela['scale']})")
        st.write(f"Max difference **{ela['max_diff']:.0f}**, mean **{ela['mean_diff']}**, 99th percentile **{ela['p99_diff']}**")
        for line in ela["limitations"]:
            st.caption("- " + line)


def page_hashes():
    st.header("Hash Calculator")
    evidence, a = current()
    st.dataframe(table({k.upper(): v for k, v in a["hashes"].items()}), hide_index=True)
    st.caption("SHA-256 is the primary integrity value. MD5 and SHA-1 are weak and shown for compatibility.")
    st.success("Re-hash after analysis matches." if a["integrity_verified"] else "WARNING: re-hash does not match!")
    st.subheader("Verify against a known hash")
    expected = st.text_input("Paste an MD5, SHA-1 or SHA-256 value")
    if expected:
        matched = verify_hash(expected, a["hashes"])
        st.success(f"Match ({matched.upper()})") if matched else st.error("No match (or unsupported hash length).")
    st.subheader("Hash any other file")
    other = st.file_uploader("Another file (any type)", key="hash_other")
    if other is not None:
        st.dataframe(table({k.upper(): v for k, v in compute_hashes(other.getvalue()).items()}), hide_index=True)


def page_compare():
    st.header("Image Comparison")
    evidence, a = current()
    st.write(f"Image A (loaded): **{evidence.filename}**")
    second = st.file_uploader("Image B", type=IMAGE_TYPES, key="compare_b")
    if second is None:
        st.info("Upload a second image to compare.")
        return
    try:
        evidence_b = create_evidence(second.getvalue(), second.name)
        analysis_b = analyze_evidence(evidence_b)
        result = compare_images(evidence, evidence_b, flatten_metadata(a["props"], a["exif"]),
                                flatten_metadata(analysis_b["props"], analysis_b["exif"]))
    except (EvidenceError, ValueError) as error:
        st.error(str(error))
        return
    st.write(result["verdict"])
    st.dataframe(pd.DataFrame([{"Hash": n, "A": v["A"], "B": v["B"], "Bit distance (0-64)": v["distance"],
                                "Similarity %": v["similarity_pct"]} for n, v in result["hashes"].items()]), hide_index=True)
    st.caption("Limitations: crops, rotations, mirroring, heavy filters and flat images can fool perceptual hashes.")
    st.subheader("Metadata differences")
    rows = pd.DataFrame(result["metadata"])
    only_diff = st.checkbox("Show only differences", value=True)
    if len(rows):
        st.dataframe(rows[rows["Status"] != "same"] if only_diff else rows, hide_index=True)
    else:
        st.info("Neither image has comparable metadata.")


def page_report():
    st.header("Investigation Report")
    evidence, a = current()
    analyst = st.text_input("Analyst name (optional)")
    include_gps = st.checkbox("Include GPS coordinates in the report", value=False)
    if include_gps and a["gps"]["present"]:
        st.warning("Only include GPS coordinates if you are authorised to disclose them.")
    include_ela = st.checkbox("Include ELA image", value=False)
    save_copy = st.checkbox("Also save a copy in the reports/ folder", value=False)
    if st.button("Generate PDF report"):
        ela = None
        if include_ela:
            try:
                ela = st.session_state.get("ela") or run_ela(evidence.data, 90)
            except Exception as error:
                st.warning(f"ELA skipped: {error}")
        pdf = generate_pdf(a, include_gps=include_gps, ela_result=ela, analyst=analyst.strip())
        st.session_state["report_pdf"] = pdf
        if save_copy:
            REPORTS_DIR.mkdir(exist_ok=True)
            (REPORTS_DIR / f"{a['investigation_id']}.pdf").write_bytes(pdf)
            st.caption(f"Saved reports/{a['investigation_id']}.pdf")
    if st.session_state.get("report_pdf"):
        st.download_button("Download PDF report", st.session_state["report_pdf"],
                           file_name=f"{a['investigation_id']}.pdf", mime="application/pdf")


def page_about():
    st.header("About the Project")
    st.write("An educational digital-image forensics tool built with Python. It extracts metadata, checks consistency, "
             "calculates hashes, shows Error Level Analysis, compares images and creates a PDF report.")
    st.subheader("Responsible use")
    st.write("- Analyse only images you own or have permission to examine.\n"
             "- Everything runs locally; no image is uploaded anywhere.\n"
             "- The original file is never modified; its SHA-256 is recorded before analysis.\n"
             "- Results are indicators for human review, not proof of manipulation or authenticity.\n"
             "- This is not a certified forensic product and does not establish chain of custody.")
    st.subheader("Known limitations")
    st.write("- Metadata can be edited or forged; absence of metadata is common and innocent.\n"
             "- ELA and perceptual hashes have false positives and false negatives.\n"
             "- GPS data never proves where a person is or was.\n"
             "- Report fonts cover Latin characters only; other scripts in metadata may not print correctly.")


def main():
    st.set_page_config(page_title="Digital Image Forensics", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)  # static text only - no user data is ever put in HTML
    st.sidebar.title("Image Forensics")
    page = st.sidebar.radio("Navigate", PAGES)
    if "evidence" in st.session_state:
        st.sidebar.caption(f"Loaded: {st.session_state['evidence'].filename}")
    {"Dashboard": page_dashboard, "Upload Image": page_upload, "Metadata Extraction": page_metadata,
     "GPS Information": page_gps, "Forensic Analysis": page_forensics, "Hash Calculator": page_hashes,
     "Image Comparison": page_compare, "Investigation Report": page_report, "About the Project": page_about}[page]()


if __name__ == "__main__":
    main()
