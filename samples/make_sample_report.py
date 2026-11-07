"""Create docs/sample_report.pdf from samples/sample_with_gps.jpg (run make_samples.py first)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.ela_analyzer import run_ela  # noqa: E402
from modules.evidence_handler import load_evidence_from_path  # noqa: E402
from modules.pipeline import analyze_evidence  # noqa: E402
from modules.report_generator import generate_pdf  # noqa: E402

evidence = load_evidence_from_path(ROOT / "samples" / "sample_with_gps.jpg")
analysis = analyze_evidence(evidence)
pdf = generate_pdf(analysis, include_gps=False, ela_result=run_ela(evidence.data, 90), analyst="Sample Analyst")
target = ROOT / "docs" / "sample_report.pdf"
target.write_bytes(pdf)
print("Wrote", target, len(pdf), "bytes")
