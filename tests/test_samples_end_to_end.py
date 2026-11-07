"""End-to-end tests on the four bundled sample images, loaded FROM DISK like a real investigation."""
import hashlib
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from modules.ela_analyzer import run_ela
from modules.evidence_handler import load_evidence_from_path
from modules.image_comparator import compare_images
from modules.metadata_extractor import flatten_metadata
from modules.pipeline import analyze_evidence
from modules.report_generator import generate_pdf

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
NAMES = ["sample_with_gps.jpg", "sample_edited.jpg", "sample_no_metadata.png", "sample_resized_copy.jpg"]


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name in NAMES:  # work on copies so the shipped samples can never be touched
            shutil.copy(SAMPLES / name, self.tmp.name)

    def load(self, name):
        return load_evidence_from_path(os.path.join(self.tmp.name, name))

    def test_every_sample_through_every_stage_leaves_file_unchanged(self):
        for name in NAMES:
            with self.subTest(name):
                path = os.path.join(self.tmp.name, name)
                before_bytes = Path(path).read_bytes()
                before_mtime = os.stat(path).st_mtime_ns
                ev = self.load(name)
                self.assertEqual(ev.sha256, hashlib.sha256(before_bytes).hexdigest())
                a = analyze_evidence(ev)
                ela = run_ela(ev.data, 90)
                pdf = generate_pdf(a, include_gps=True, ela_result=ela, analyst="Tester")
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertTrue(a["props"]["decodable"])
                self.assertTrue(a["integrity_verified"])
                self.assertTrue(a["source_unchanged"])
                self.assertEqual(Path(path).read_bytes(), before_bytes)
                self.assertEqual(os.stat(path).st_mtime_ns, before_mtime)

    def test_expected_findings_per_sample(self):
        gps = analyze_evidence(self.load("sample_with_gps.jpg"))
        self.assertTrue(gps["gps"]["present"])
        self.assertEqual(gps["exif"]["summary"]["Camera model"], "Demo-1")
        self.assertEqual(gps["jpeg"]["quality"], (90, 0))
        edited = analyze_evidence(self.load("sample_edited.jpg"))
        titles = [f.title for f in edited["findings"]]
        self.assertIn("Editing/processing software indicated", titles)
        self.assertIn("Metadata modified after capture", titles)
        self.assertFalse(edited["gps"]["present"])
        self.assertEqual(edited["jpeg"]["quality"], (75, 0))
        png = analyze_evidence(self.load("sample_no_metadata.png"))
        self.assertFalse(png["exif"]["present"])
        self.assertEqual([c["type"] for c in png["png"]["chunks"]][0], "IHDR")
        self.assertEqual(png["png"]["crc_errors"], 0)

    def test_comparisons_between_samples(self):
        a, edited, png, small = (self.load(n) for n in NAMES)
        flat = lambda ev: flatten_metadata(*(lambda r: (r["props"], r["exif"]))(analyze_evidence(ev)))  # noqa: E731
        near = compare_images(a, small, flat(a), flat(small))
        self.assertLessEqual(near["hashes"]["pHash"]["distance"], 10)
        self.assertFalse(near["identical_bytes"])
        same_picture = compare_images(a, edited, flat(a), flat(edited))
        self.assertLessEqual(same_picture["hashes"]["pHash"]["distance"], 5)
        statuses = {r["Field"]: r["Status"] for r in same_picture["metadata"]}
        self.assertEqual(statuses["EXIF ifd0: Software"], "only in B")
        self.assertTrue(compare_images(a, a, flat(a), flat(a))["identical_bytes"])
        self.assertEqual(compare_images(a, png)["hashes"]["pHash"]["distance"] <= 10, True)


if __name__ == "__main__":
    unittest.main()
