"""Digital Image Forensics & Metadata Analyzer - Streamlit dashboard.

Run with:   streamlit run app.py

This file only draws pages. All real work happens in the modules/ folder, so
every button below is connected to a tested backend function.
"""
from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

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
:root {
  --bg:#070b14; --surface:#101827; --surface2:#142238; --ink:#edf4ff;
  --muted:#91a4bd; --line:rgba(157,190,230,.14); --blue:#69b7ff;
  --cyan:#65e0e2; --violet:#9d8cff;
}
* { box-sizing:border-box; }
.stApp {
  color:var(--ink);
  background:
    radial-gradient(ellipse at 78% 4%, rgba(40,112,190,.19), transparent 34%),
    radial-gradient(ellipse at 8% 48%, rgba(47,78,145,.13), transparent 30%),
    linear-gradient(145deg,#080e19 0%,#070b14 48%,#0a1220 100%);
  font-family:'Segoe UI',Arial,sans-serif;
}
[data-testid="stHeader"] { background:rgba(7,11,20,.64); backdrop-filter:blur(18px); }
.block-container { max-width:1510px; padding-top:2.25rem; padding-bottom:4rem; }
section[data-testid="stSidebar"] {
  background:linear-gradient(165deg,rgba(17,29,48,.97),rgba(8,15,27,.99));
  border-right:1px solid rgba(133,174,224,.13);
  box-shadow:18px 0 55px rgba(0,0,0,.24);
}
section[data-testid="stSidebar"] > div { padding:1.55rem .9rem 1.5rem; }
h1,h2,h3,h4 { color:#f3f7ff; letter-spacing:-.045em; font-family:'Segoe UI',Arial,sans-serif; }
h1 { font-size:2.5rem !important; font-weight:700 !important; }
h2 { font-size:1.55rem !important; font-weight:650 !important; }
h3 { font-size:1.12rem !important; font-weight:650 !important; }
p,li { color:#c4d1e3; line-height:1.65; }
small { color:var(--muted); }
[data-testid="stMetric"] {
  position:relative; overflow:hidden; min-height:122px;
  background:linear-gradient(145deg,rgba(27,47,73,.94),rgba(14,25,42,.96));
  border:1px solid rgba(143,188,239,.18); border-radius:19px;
  padding:19px 20px; box-shadow:0 16px 34px rgba(0,0,0,.23), inset 0 1px 0 rgba(255,255,255,.055);
  transition:transform .22s ease,border-color .22s ease,box-shadow .22s ease;
}
[data-testid="stMetric"]:before {
  content:""; position:absolute; inset:0 auto auto 0; width:100%; height:2px;
  background:linear-gradient(90deg,transparent,rgba(105,183,255,.75),rgba(101,224,226,.45),transparent);
}
[data-testid="stMetric"]:hover {
  transform:translateY(-4px); border-color:rgba(105,183,255,.4);
  box-shadow:0 22px 42px rgba(0,0,0,.32),0 0 25px rgba(61,139,220,.08);
}
div[data-testid="stMetricLabel"] p { color:#9eb2cc; font-size:.78rem; font-weight:650; letter-spacing:.04em; }
div[data-testid="stMetricValue"] { color:#f3f8ff; font-family:'Segoe UI',Arial,sans-serif; font-weight:700; }
div[data-testid="stMetricDelta"] { font-size:.76rem; }
div[data-testid="stTabs"] button { color:#aabbd0; font-weight:600; }
div[data-testid="stTabs"] button[aria-selected="true"] { color:#8ac8ff; border-bottom-color:#69b7ff; }
div[data-testid="stExpander"] {
  background:linear-gradient(145deg,rgba(19,33,53,.94),rgba(12,22,37,.96));
  border:1px solid var(--line); border-radius:15px; overflow:hidden;
}
div[data-testid="stDataFrame"],div[data-testid="stTable"] {
  border:1px solid rgba(151,184,222,.15); border-radius:13px; overflow:hidden;
  box-shadow:0 10px 25px rgba(0,0,0,.13);
}
.stButton > button,.stDownloadButton > button {
  min-height:43px; border-radius:12px; font-weight:700; letter-spacing:.01em;
  border:1px solid rgba(117,181,242,.34);
  background:linear-gradient(145deg,rgba(35,63,96,.96),rgba(20,39,64,.98));
  color:#eaf5ff; box-shadow:0 8px 18px rgba(0,0,0,.19),inset 0 1px 0 rgba(255,255,255,.07);
  transition:all .2s ease;
}
.stButton > button:hover,.stDownloadButton > button:hover {
  transform:translateY(-2px); border-color:rgba(111,195,255,.7);
  box-shadow:0 13px 24px rgba(0,0,0,.28),0 0 22px rgba(66,151,231,.12);
  color:white;
}
.stButton > button[kind="primary"] {
  background:linear-gradient(135deg,#287ed0,#3d65d8 55%,#5b62d8);
  border:1px solid rgba(143,201,255,.5); color:white;
  box-shadow:0 12px 25px rgba(33,103,201,.3),inset 0 1px 0 rgba(255,255,255,.2);
}
div[data-testid="stFileUploader"] {
  background:linear-gradient(145deg,rgba(20,36,58,.92),rgba(12,23,39,.96));
  border:1px dashed rgba(105,183,255,.45); border-radius:18px; padding:15px;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 12px 30px rgba(0,0,0,.14);
}
div[data-testid="stAlert"] { border-radius:13px; border:1px solid rgba(155,185,220,.15); }
div[data-testid="stTextInput"] input,div[data-testid="stTextArea"] textarea {
  background:#0d1929; color:#eaf3ff; border:1px solid rgba(142,179,221,.22); border-radius:11px;
}
div[data-testid="stSelectbox"] [data-baseweb="select"] > div {
  background:#0d1929; border-color:rgba(142,179,221,.22); border-radius:11px;
}
.brand-mark { display:flex; align-items:center; gap:12px; margin:0 0 1.7rem; padding:10px 8px; }
.brand-icon {
  width:43px; height:43px; display:grid; place-items:center; border-radius:14px;
  background:linear-gradient(145deg,#66c9ff 0%,#3277d8 45%,#6259ca 100%);
  color:white; font-size:21px; font-weight:800;
  box-shadow:0 9px 22px rgba(50,125,216,.35),inset 0 1px 0 rgba(255,255,255,.45);
  transform:perspective(90px) rotateY(-8deg) rotateX(5deg);
}
.brand-name { font:700 1.13rem 'Segoe UI',Arial,sans-serif; color:#f4f8ff; line-height:1.15; }
.brand-sub { color:#8da5c2; font-size:.62rem; letter-spacing:.15em; text-transform:uppercase; margin-top:4px; }
.eyebrow { color:#7fc5ff; font-size:.68rem; letter-spacing:.19em; text-transform:uppercase; font-weight:800; margin-bottom:.6rem; }
.hero-panel {
  position:relative; isolation:isolate; overflow:hidden;
  display:flex; align-items:center; justify-content:space-between; gap:28px;
  background:
    radial-gradient(circle at 82% 45%,rgba(73,148,238,.2),transparent 26%),
    linear-gradient(120deg,rgba(24,49,79,.98),rgba(13,25,44,.97) 58%,rgba(24,31,64,.97));
  border:1px solid rgba(124,181,242,.25); border-radius:25px;
  padding:34px 36px; margin-bottom:25px;
  box-shadow:0 25px 65px rgba(0,0,0,.32),inset 0 1px 0 rgba(255,255,255,.07);
}
.hero-panel:before {
  content:""; position:absolute; inset:0; z-index:-1; opacity:.24;
  background-image:linear-gradient(rgba(132,181,233,.09) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(132,181,233,.09) 1px,transparent 1px);
  background-size:34px 34px; mask-image:linear-gradient(90deg,black,transparent 85%);
}
.hero-copy { max-width:760px; }
.hero-panel h1 { margin:0 0 10px; font-size:2.35rem !important; }
.hero-panel p { margin:0; color:#bdcde1; max-width:720px; font-size:.98rem; }
.hero-art { width:190px; height:165px; flex:0 0 190px; position:relative; perspective:600px; }
.hero-orb {
  position:absolute; width:118px; height:118px; top:18px; left:32px; border-radius:50%;
  background:radial-gradient(circle at 30% 25%,#d7f4ff 0%,#6ac9ff 9%,#3979ce 31%,#182e63 63%,#0a142b 100%);
  box-shadow:inset -13px -15px 25px rgba(0,0,0,.55),inset 7px 8px 16px rgba(255,255,255,.28),
             0 20px 36px rgba(0,0,0,.4),0 0 45px rgba(76,164,255,.22);
  transform:rotateX(17deg) rotateY(-22deg); animation:orb-float 6s ease-in-out infinite;
}
.hero-orb:before,.hero-orb:after {
  content:""; position:absolute; border:1px solid rgba(135,213,255,.7); border-radius:50%;
  width:165px; height:48px; left:-24px; top:34px; transform:rotate(-28deg);
  box-shadow:0 0 14px rgba(82,181,255,.16);
}
.hero-orb:after { width:148px; height:35px; left:-15px; top:41px; transform:rotate(48deg); border-color:rgba(156,151,255,.58); }
.hero-orbit {
  position:absolute; width:174px; height:70px; border:1px solid rgba(111,197,255,.48);
  border-radius:50%; left:5px; top:41px; transform:rotateX(68deg) rotateZ(-22deg);
  box-shadow:0 0 20px rgba(66,155,237,.13);
}
.hero-spark { position:absolute; width:7px; height:7px; border-radius:50%; background:#8ee7ff;
  box-shadow:0 0 13px #69caff; top:18px; right:21px; }
@keyframes orb-float { 0%,100%{transform:translateY(0) rotateX(17deg) rotateY(-22deg)} 50%{transform:translateY(-8px) rotateX(20deg) rotateY(-12deg)} }
.section-kicker { color:#8fa7c3; font-size:.7rem; letter-spacing:.14em; text-transform:uppercase; font-weight:800; }
.info-panel {
  background:linear-gradient(145deg,rgba(24,42,66,.94),rgba(13,24,41,.97));
  border:1px solid rgba(143,184,226,.16); border-radius:18px; padding:20px 22px;
  box-shadow:0 14px 30px rgba(0,0,0,.2),inset 0 1px 0 rgba(255,255,255,.045);
  transition:transform .2s ease,border-color .2s ease;
}
.info-panel:hover { transform:translateY(-3px); border-color:rgba(105,183,255,.32); }
.status-pill {
  display:inline-block; padding:5px 11px; border-radius:30px; font-size:.68rem; font-weight:800;
  letter-spacing:.04em; background:rgba(34,197,94,.12); color:#91efb3;
  border:1px solid rgba(78,220,140,.24);
}
.hash-box {
  background:linear-gradient(120deg,#0a1423,#101f33); border:1px solid rgba(105,183,255,.2);
  border-radius:12px; padding:14px 16px; color:#a9d4ff; overflow-wrap:anywhere;
  font-family:ui-monospace,monospace; font-size:.77rem; box-shadow:inset 0 2px 10px rgba(0,0,0,.22);
}
div[data-testid="stCaptionContainer"] p { color:#91a4bd; }
hr { border-color:rgba(147,180,219,.13); }
@media (max-width:760px) {
  .block-container { padding:1.2rem 1rem 2.5rem; }
  .hero-panel { padding:24px 22px; }
  .hero-art { display:none; }
  .hero-panel h1 { font-size:1.8rem !important; }
}
@media (prefers-reduced-motion:reduce) { *,*:before,*:after { animation:none !important; transition:none !important; } }

/* Premium refinement layer */
:root {
  --panel: rgba(17, 31, 50, .94);
  --panel-edge: rgba(153, 190, 232, .17);
  --text-primary: #f2f6fd;
  --text-secondary: #a7b8cd;
  --accent: #80c4ff;
}
.stApp {
  background:
    radial-gradient(ellipse at 76% 2%, rgba(64,126,194,.17), transparent 30%),
    radial-gradient(ellipse at 12% 62%, rgba(47,84,145,.11), transparent 32%),
    linear-gradient(145deg,#080e19 0%,#080d17 52%,#0c1422 100%);
}
.block-container { max-width: 1460px; padding-top: 1.65rem; }
section[data-testid="stSidebar"] {
  background:
    radial-gradient(ellipse at 10% 0%,rgba(58,111,169,.15),transparent 36%),
    linear-gradient(175deg,#101d30 0%,#0b1422 62%,#09111d 100%);
  border-right: 1px solid rgba(150,188,231,.14);
}
section[data-testid="stSidebar"] [data-testid="stRadio"] label {
  border-radius: 11px; padding: 7px 9px; margin: 2px 0;
  transition: background .18s ease, transform .18s ease;
}
section[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
  background: rgba(93,153,215,.11); transform: translateX(2px);
}
section[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
  background: linear-gradient(100deg,rgba(59,128,196,.25),rgba(45,83,139,.12));
  box-shadow: inset 3px 0 #7fc5ff, inset 0 0 0 1px rgba(123,184,239,.12);
}
.brand-mark { padding: 9px 8px 15px; margin-bottom: 1.25rem; }
.brand-icon {
  border-radius: 13px;
  box-shadow: 0 8px 20px rgba(45,115,190,.28), inset 0 1px 0 rgba(255,255,255,.38);
}
.brand-sub { letter-spacing: .13em; }
.hero-panel {
  min-height: 206px; padding: 34px 38px; border-radius: 23px;
  background:
    radial-gradient(ellipse at 83% 48%,rgba(76,147,220,.18),transparent 29%),
    linear-gradient(115deg,#172d49 0%,#11233a 54%,#171d3b 100%);
  box-shadow: 0 22px 54px rgba(0,0,0,.27), inset 0 1px 0 rgba(255,255,255,.075);
}
.hero-panel:after {
  content:""; position:absolute; width:300px; height:300px; right:90px; top:-180px;
  border:1px solid rgba(143,196,246,.1); border-radius:50%;
  box-shadow:0 0 0 24px rgba(143,196,246,.025),0 0 0 50px rgba(143,196,246,.018);
  pointer-events:none;
}
.hero-panel h1 { font-size: clamp(2rem,3.2vw,2.65rem) !important; letter-spacing:-.055em; }
.hero-panel p { max-width: 650px; font-size:.94rem; color:#c3d1e2; }
.hero-art { transform:scale(1.04); }
.hero-orb { animation:orb-float 8s ease-in-out infinite; }
.info-panel {
  border-radius:17px; padding:19px 21px;
  background:linear-gradient(150deg,rgba(24,42,64,.93),rgba(13,24,40,.97));
  border-color:rgba(147,185,227,.15);
  box-shadow:0 13px 28px rgba(0,0,0,.18),inset 0 1px 0 rgba(255,255,255,.045);
}
.info-panel:hover { transform:translateY(-2px); }
[data-testid="stMetric"] {
  min-height:116px; border-radius:16px; padding:17px 18px;
  background:linear-gradient(150deg,rgba(28,48,73,.96),rgba(14,26,43,.98));
  box-shadow:0 12px 28px rgba(0,0,0,.2),inset 0 1px 0 rgba(255,255,255,.055);
}
[data-testid="stMetric"]:hover { transform:translateY(-2px); }
div[data-testid="stMetricValue"] { font-size:1.62rem; }
div[data-testid="stMetricLabel"] p { letter-spacing:.025em; }
div[data-testid="stMarkdownContainer"] h2 { margin-top:.25rem; }
div[data-testid="stMarkdownContainer"] h3 { margin-top:.25rem; }
.stButton > button,.stDownloadButton > button { border-radius:10px; min-height:42px; }
.stButton > button:hover,.stDownloadButton > button:hover { transform:translateY(-1px); }
div[data-testid="stImage"] img { border-radius:13px; }
.dashboard-topline {
  display:flex; align-items:center; justify-content:space-between; gap:12px;
  margin: 2px 0 12px; flex-wrap:wrap;
}
.dashboard-title { color:#f3f7ff; font:700 clamp(1.55rem,2.2vw,2rem) 'Segoe UI',Arial,sans-serif; letter-spacing:-.045em; }
.dashboard-meta { color:#91a7c1; font-size:.75rem; letter-spacing:.045em; }
.live-status {
  display:inline-flex; align-items:center; gap:8px; border-radius:30px; padding:7px 11px;
  color:#b9e8d0; background:rgba(42,125,87,.13); border:1px solid rgba(88,188,139,.2);
  font-size:.69rem; font-weight:700; letter-spacing:.045em;
}
.live-status:before {
  content:""; width:7px; height:7px; border-radius:50%; background:#69d6a0;
  box-shadow:0 0 0 3px rgba(105,214,160,.12);
}
.panel-heading { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:13px; }
.panel-heading strong { color:#eaf2fc; font-size:.94rem; font-weight:700; }
.panel-heading span { color:#849bb7; font-size:.67rem; letter-spacing:.11em; text-transform:uppercase; }
.finding-row { display:grid; grid-template-columns:100px 1fr 28px; align-items:center; gap:10px; margin:13px 0; }
.finding-label { color:#aebed1; font-size:.75rem; }
.finding-track { height:7px; background:rgba(139,165,196,.13); border-radius:20px; overflow:hidden; }
.finding-fill { height:100%; border-radius:20px; box-shadow:0 0 10px rgba(255,255,255,.07); }
.finding-value { color:#e6effa; font-size:.75rem; text-align:right; font-variant-numeric:tabular-nums; }
.evidence-visual {
  background:linear-gradient(145deg,rgba(8,17,30,.9),rgba(17,31,50,.92));
  border:1px solid rgba(142,182,224,.15); border-radius:16px; padding:12px;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.04),0 12px 24px rgba(0,0,0,.16);
}
.evidence-caption { color:#91a6bf; font-size:.72rem; margin-top:9px; overflow-wrap:anywhere; }
.detail-line {
  display:flex; justify-content:space-between; align-items:center; gap:14px;
  padding:9px 0; border-bottom:1px solid rgba(143,177,214,.1);
}
.detail-line:last-child { border-bottom:0; }
.detail-line span:first-child { color:#8fa4bd; font-size:.75rem; }
.detail-line span:last-child { color:#e0eaf7; font-size:.77rem; font-weight:600; text-align:right; }
.quick-action-note { color:#91a6bf; font-size:.73rem; margin-top:5px; }
@media (max-width: 900px) {
  .hero-panel { padding:27px 25px; }
  .hero-art { transform:scale(.88); transform-origin:center right; }
}
@media (max-width: 680px) {
  .block-container { padding:1rem .85rem 2rem; }
  .hero-panel { min-height:0; padding:23px 20px; border-radius:18px; }
  .hero-panel h1 { font-size:1.85rem !important; }
  .hero-art { display:none; }
  [data-testid="stMetric"] { min-height:100px; padding:13px; }
  div[data-testid="stMetricValue"] { font-size:1.3rem; }
  .finding-row { grid-template-columns:82px 1fr 24px; gap:7px; }
}
@media (prefers-reduced-motion: reduce) {
  *,*::before,*::after { animation:none !important; transition:none !important; scroll-behavior:auto !important; }
}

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
    """Evidence-led dashboard: show only facts available for the current session."""
    st.markdown(
        '<div class="hero-panel"><div class="hero-copy">'
        '<div class="eyebrow">Digital evidence workspace Â· Secure local examination</div>'
        '<h1>Clarity behind every pixel.</h1>'
        '<p>A considered workspace for image examination, metadata review, integrity checks '
        'and forensic indicators. Your current evidence is processed locally in this session.</p>'
        '</div><div class="hero-art" aria-hidden="true"><div class="hero-orbit"></div>'
        '<div class="hero-orb"></div><div class="hero-spark"></div></div></div>',
        unsafe_allow_html=True,
    )

    if "evidence" not in st.session_state:
        st.markdown(
            '<div class="dashboard-topline"><div><div class="dashboard-title">Investigation overview</div>'
            '<div class="dashboard-meta">A focused workspace for responsible image examination</div></div>'
            '<span class="live-status">LOCAL WORKSPACE READY</span></div>',
            unsafe_allow_html=True,
        )
        left, right = st.columns([1.35, 1], gap="large")
        with left:
            st.markdown(
                '<div class="info-panel"><div class="section-kicker">Examination workspace</div>'
                '<h3 style="font-size:1.28rem;margin:.65rem 0 .35rem">Bring your evidence into focus.</h3>'
                '<p style="margin:0 0 1rem;color:#a9bbd0">Load an authorised image to create an evidence record, '
                'calculate its initial SHA-256 fingerprint and run the available analysis modules.</p>'
                '<div class="status-pill">LOCAL PROCESSING</div></div>',
                unsafe_allow_html=True,
            )
            st.write("")
            st.button(
                "ï¼‹  Start new examination",
                type="primary",
                use_container_width=True,
                on_click=lambda: st.session_state.update(selected_page="Upload Image"),
            )
            st.caption("Supported formats: JPG, JPEG, PNG, TIFF, WEBP, BMP and GIF.")
        with right:
            st.markdown(
                '<div class="info-panel"><div class="panel-heading"><strong>Examination workflow</strong>'
                '<span>Workflow</span></div>'
                '<div class="detail-line"><span>Acquire evidence</span><span>Record evidence fingerprint</span></div>'
                '<div class="detail-line"><span>Inspect image</span><span>Review metadata and structure</span></div>'
                '<div class="detail-line"><span>Assess indicators</span><span>Review forensic indicators</span></div>'
                '<div class="detail-line"><span>Generate report</span><span>Prepare a PDF summary</span></div>'
                '</div>',
                unsafe_allow_html=True,
            )
        st.markdown("")
        st.markdown(
            '<div class="info-panel"><div class="section-kicker">Designed for careful interpretation</div>'
            '<p style="margin:.45rem 0 0">The platform presents technical indicators for human review. '
            'It does not label an image authentic or manipulated from a single signal.</p></div>',
            unsafe_allow_html=True,
        )
        return

    evidence, a = current()
    findings = a["findings"]
    verified_count = sum(f.level == VERIFIED for f in findings)
    observation_count = sum(f.level == OBSERVATION for f in findings)
    assumption_count = sum(f.level == ASSUMPTION for f in findings)
    width = a["props"].get("width", "?")
    height = a["props"].get("height", "?")
    integrity_label = "Passed" if a["integrity_verified"] else "Review required"
    safe_filename = escape(evidence.filename)
    gps_label = "Present" if a["gps"]["present"] else "Not found"
    exif_label = "Present" if a["exif"]["present"] else "Not found"

    st.markdown(
        f'<div class="dashboard-topline"><div><div class="dashboard-title">Investigation overview</div>'
        f'<div class="dashboard-meta">CASE {a["investigation_id"]} &nbsp;Â·&nbsp; ACTIVE SESSION EVIDENCE</div></div>'
        f'<span class="live-status">EVIDENCE LOADED</span></div>',
        unsafe_allow_html=True,
    )
    st.subheader(evidence.filename)
    st.caption(
        "Session-scoped examination Â· The current application does not provide persistent case history "
        "or a multi-user investigation register."
    )

    metrics = st.columns(4)
    metrics[0].metric("Image dimensions", f"{width} Ã— {height}")
    metrics[1].metric("File size", f'{a["file_info"]["Size (KB)"]} KB')
    metrics[2].metric("EXIF metadata", exif_label)
    metrics[3].metric("Integrity re-check", integrity_label)

    st.markdown("")
    left, right = st.columns([1.12, 1], gap="large")
    with left:
        st.markdown(
            '<div class="info-panel"><div class="panel-heading"><strong>Evidence preview</strong>'
            '<span>Original Â· Read only</span></div>',
            unsafe_allow_html=True,
        )
        if a["props"].get("decodable"):
            st.image(evidence.data, use_container_width=True)
            st.markdown(
                f'<div class="evidence-caption">{safe_filename} Â· {width} Ã— {height} pixels</div>',
                unsafe_allow_html=True,
            )
        else:
            st.warning("A full image preview is unavailable for this file.")
            if a["props"].get("error"):
                st.caption(str(a["props"]["error"]))
        st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("")
        st.markdown(
            '<div class="info-panel"><div class="panel-heading"><strong>Evidence fingerprint</strong>'
            '<span>SHA-256</span></div>'
            f'<div class="hash-box">{evidence.sha256}</div>'
            '<div class="evidence-caption">Calculated before analysis Â· Original evidence bytes are not modified.</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    with right:
        st.markdown(
            '<div class="info-panel"><div class="panel-heading"><strong>Finding distribution</strong>'
            '<span>Current analysis</span></div>',
            unsafe_allow_html=True,
        )
        total = max(len(findings), 1)
        bars = [
            ("Verified", verified_count, "#65c99a"),
            ("Observations", observation_count, "#78bdf3"),
            ("Assumptions", assumption_count, "#d8ae70"),
        ]
        for label, count, color in bars:
            percent = (count / total) * 100 if findings else 0
            st.markdown(
                f'<div class="finding-row"><div class="finding-label">{label}</div>'
                f'<div class="finding-track"><div class="finding-fill" style="width:{percent:.1f}%;background:{color}"></div></div>'
                f'<div class="finding-value">{count}</div></div>',
                unsafe_allow_html=True,
            )
        st.markdown(
            '<div class="evidence-caption">Categories describe the type and strength of indicators, '
            'not an authenticity verdict.</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown("")
        st.markdown(
            '<div class="info-panel"><div class="panel-heading"><strong>Evidence properties</strong>'
            '<span>Observed values</span></div>'
            f'<div class="detail-line"><span>GPS metadata</span><span>{gps_label}</span></div>'
            f'<div class="detail-line"><span>EXIF metadata</span><span>{exif_label}</span></div>'
            f'<div class="detail-line"><span>Integrity re-check</span><span>{integrity_label}</span></div>'
            f'<div class="detail-line"><span>Recorded findings</span><span>{len(findings)}</span></div>'
            '</div>',
            unsafe_allow_html=True,
        )

    st.markdown("")
    st.markdown("### Analysis summary")
    st.markdown(
        '<div class="info-panel"><div class="section-kicker">Automated examination notes</div>',
        unsafe_allow_html=True,
    )
    st.write(a["summary"])
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("")
    st.markdown("### Continue examination")
    action_cols = st.columns(4)
    destinations = [
        ("Metadata", "Metadata Extraction", "Review EXIF and file structure"),
        ("Forensic analysis", "Forensic Analysis", "Inspect findings and ELA"),
        ("Image comparison", "Image Comparison", "Compare a second image"),
        ("Investigation report", "Investigation Report", "Prepare a PDF report"),
    ]
    for col, (label, destination, note) in zip(action_cols, destinations):
        with col:
            st.button(
                label,
                use_container_width=True,
                on_click=lambda destination=destination: st.session_state.update(selected_page=destination),
            )
            st.markdown(f'<div class="quick-action-note">{note}</div>', unsafe_allow_html=True)

    st.caption(
        "Interpret all indicators in context. Missing metadata, ELA patterns and perceptual-hash similarity "
        "alone do not establish manipulation or authenticity."
    )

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
    st.set_page_config(
        page_title="ForenSight | Digital Image Forensics",
        page_icon="â—ˆ",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(CSS, unsafe_allow_html=True)

    if "selected_page" not in st.session_state:
        st.session_state["selected_page"] = "Dashboard"

    with st.sidebar:
        st.markdown(
            '<div class="brand-mark"><div class="brand-icon">F</div><div>'
            '<div class="brand-name">ForenSight</div>'
            '<div class="brand-sub">Digital evidence workspace</div></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="section-kicker">Workspace</div>', unsafe_allow_html=True)
        page = st.sidebar.radio(
            "Navigate",
            PAGES,
            key="selected_page",
            label_visibility="collapsed",
            format_func=lambda item: {
                "Dashboard": "Overview",
                "Upload Image": "New examination",
                "Metadata Extraction": "Metadata",
                "GPS Information": "GPS information",
                "Forensic Analysis": "Forensic analysis",
                "Hash Calculator": "Hash & integrity",
                "Image Comparison": "Image comparison",
                "Investigation Report": "Reports",
                "About the Project": "About",
            }.get(item, item),
        )
        st.markdown("---")
        if "evidence" in st.session_state:
            st.markdown('<div class="section-kicker">Current evidence</div>', unsafe_allow_html=True)
            st.caption(st.session_state["evidence"].filename)
            st.markdown('<span class="status-pill">Loaded in session</span>', unsafe_allow_html=True)
        else:
            st.caption("No active evidence loaded")
        st.markdown("---")
        st.caption("Local processing Â· Responsible examination")

    page_functions = {
        "Dashboard": page_dashboard,
        "Upload Image": page_upload,
        "Metadata Extraction": page_metadata,
        "GPS Information": page_gps,
        "Forensic Analysis": page_forensics,
        "Hash Calculator": page_hashes,
        "Image Comparison": page_compare,
        "Investigation Report": page_report,
        "About the Project": page_about,
    }
    page_functions[page]()


if __name__ == "__main__":
    main()

