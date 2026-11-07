import unittest

from modules.ela_analyzer import run_ela
from modules.evidence_handler import create_evidence
from modules.pipeline import analyze_evidence
from modules.report_generator import generate_pdf
from tests import helpers


def analysis_for(data, name="t.jpg"):
    return analyze_evidence(create_evidence(data, name))


class PipelineTests(unittest.TestCase):
    def test_every_kind_of_input_is_handled_without_crashing(self):
        inputs = {
            "jpeg+exif": helpers.jpeg_bytes(helpers.make_exif()),
            "jpeg plain": helpers.jpeg_bytes(),
            "png plain": helpers.png_bytes(),
            "png text": helpers.png_bytes(text={"Software": "GIMP 2.10"}),
            "truncated jpeg": helpers.jpeg_bytes()[:500],
            "random bytes": bytes(range(256)) * 4,
            "tiny": b"x",
        }
        for label, data in inputs.items():
            with self.subTest(label):
                r = analysis_for(data)
                self.assertTrue(r["integrity_verified"])
                self.assertEqual(len(r["hashes"]["sha256"]), 64)
                self.assertTrue(r["findings"])

    def test_png_software_text_chunk_triggers_editor_observation(self):
        r = analysis_for(helpers.png_bytes(text={"Software": "GIMP 2.10"}), "a.png")
        self.assertIn("Editing/processing software indicated", [f.title for f in r["findings"]])


class ReportTests(unittest.TestCase):
    def test_pdf_is_generated(self):
        pdf = generate_pdf(analysis_for(helpers.jpeg_bytes(helpers.make_exif())), analyst="Test Analyst")
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
        self.assertGreater(len(pdf), 3000)

    def test_gps_is_withheld_by_default_and_included_on_request(self):
        a = analysis_for(helpers.jpeg_bytes(helpers.make_exif(gps=True)))
        hidden = generate_pdf(a, include_gps=False, compress=False)
        shown = generate_pdf(a, include_gps=True, compress=False)
        self.assertNotIn(b"openstreetmap", hidden)
        self.assertIn(b"WITHHELD", hidden)
        self.assertIn(b"openstreetmap", shown)

    def test_hostile_metadata_does_not_break_the_report(self):
        exif = helpers.make_exif(software="<b>&</b><font size=999999>")
        exif[0x013B] = "<script>alert(1)</script> & <unclosed"
        pdf = generate_pdf(analysis_for(helpers.jpeg_bytes(exif)))
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_report_for_invalid_file_and_with_ela(self):
        self.assertTrue(generate_pdf(analysis_for(b"not an image", "x.jpg")).startswith(b"%PDF-"))
        data = helpers.jpeg_bytes()
        pdf = generate_pdf(analysis_for(data), ela_result=run_ela(data))
        self.assertTrue(pdf.startswith(b"%PDF-"))

    def test_report_labels_findings_by_type(self):
        pdf = generate_pdf(analysis_for(helpers.jpeg_bytes()), compress=False)
        for label in (b"Verified findings", b"Observations", b"Assumptions", b"limitations"):
            self.assertIn(label, pdf)


if __name__ == "__main__":
    unittest.main()
