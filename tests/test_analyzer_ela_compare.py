import io
import os
import tempfile
import unittest
from datetime import datetime, timezone

import numpy as np
from PIL import Image

from modules.ela_analyzer import run_ela
from modules.evidence_handler import create_evidence, load_evidence_from_path
from modules.image_analyzer import ASSUMPTION, OBSERVATION, VERIFIED
from modules.image_comparator import (average_hash, compare_images, compare_metadata, difference_hash,
                                      hamming_distance, perceptual_hash)
from modules.metadata_extractor import extract_exif, extract_image_properties, flatten_metadata
from modules.pipeline import analyze_evidence
from tests import helpers


def run(data, name="t.jpg"):
    return analyze_evidence(create_evidence(data, name))


def titles(result, level=None):
    return [f.title for f in result["findings"] if level is None or f.level == level]


class AnalyzerTests(unittest.TestCase):
    def test_missing_exif_is_reported_without_claiming_manipulation(self):
        r = run(helpers.jpeg_bytes())
        self.assertIn("No EXIF metadata found", titles(r, VERIFIED))
        self.assertIn("JPEG without EXIF", titles(r, OBSERVATION))
        self.assertIn("not proof", r["summary"])
        text = " ".join(f.title + f.detail for f in r["findings"]).lower()
        self.assertNotIn("is fake", text)
        self.assertNotIn("was manipulated", text)

    def test_png_without_exif_is_normal(self):
        r = run(helpers.png_bytes(), "a.png")
        self.assertIn("PNG without EXIF", titles(r, OBSERVATION))

    def test_editing_software_flagged(self):
        r = run(helpers.jpeg_bytes(helpers.make_exif(software="Adobe Photoshop 25.0")))
        self.assertIn("Editing/processing software indicated", titles(r, OBSERVATION))

    def test_camera_firmware_software_not_flagged_as_editor(self):
        r = run(helpers.jpeg_bytes(helpers.make_exif(software="Ver.1.02")))
        self.assertNotIn("Editing/processing software indicated", titles(r))
        self.assertIn("Software tag", titles(r, VERIFIED))

    def test_extension_mismatch(self):
        r = run(helpers.png_bytes(), "photo.jpg")
        self.assertIn("Extension does not match content", titles(r, OBSERVATION))

    def test_corrupted_and_invalid_files(self):
        data = helpers.jpeg_bytes()
        r = run(data[: len(data) // 2])
        self.assertIn("Image could not be fully decoded", titles(r, OBSERVATION))
        r2 = run(b"just some text pretending to be a photo", "x.jpg")
        self.assertIn("Unrecognised file signature", titles(r2, OBSERVATION))

    def test_trailing_data_flagged(self):
        r = run(helpers.jpeg_bytes() + b"HIDDEN")
        self.assertIn("Data after JPEG end marker", titles(r, OBSERVATION))

    def test_metadata_modified_after_capture(self):
        exif = helpers.make_exif(modified="2024:06:01 12:00:00")
        self.assertIn("Metadata modified after capture", titles(run(helpers.jpeg_bytes(exif)), OBSERVATION))

    def test_timestamp_compared_with_filesystem_time(self):
        exif = helpers.make_exif(original="2030:01:01 00:00:00")  # capture date far in the future
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "f.jpg")
            with open(path, "wb") as f:
                f.write(helpers.jpeg_bytes(exif))
            r = analyze_evidence(load_evidence_from_path(path))
        self.assertIn("Capture time is later than file modified time", titles(r, OBSERVATION))
        self.assertIn("Filesystem times are unreliable", titles(r, ASSUMPTION))

    def test_gps_and_assumptions_present(self):
        r = run(helpers.jpeg_bytes(helpers.make_exif()))
        self.assertIn("GPS coordinates embedded", titles(r, OBSERVATION))
        self.assertIn("Chain of custody is not established", titles(r, ASSUMPTION))

    def test_thumbnail_shape_mismatch(self):
        buf = io.BytesIO()
        Image.new("RGB", (30, 40), (1, 2, 3)).save(buf, "JPEG")  # portrait thumb in a landscape image
        r = run(helpers.inject_exif_thumbnail(helpers.jpeg_bytes(), buf.getvalue()))
        self.assertIsNotNone(r["thumbnail"])
        self.assertIn("Embedded thumbnail has a different shape", titles(r, OBSERVATION))


class ElaTests(unittest.TestCase):
    def test_ela_output(self):
        data = helpers.jpeg_bytes(quality=75)
        r = run_ela(data, quality=90)
        self.assertEqual(r["image"].size, (320, 240))
        self.assertGreaterEqual(r["max_diff"], r["mean_diff"])
        self.assertGreaterEqual(r["mean_diff"], 0)
        self.assertTrue(len(r["limitations"]) >= 4)

    def test_ela_works_on_png_and_validates_quality(self):
        self.assertEqual(run_ela(helpers.png_bytes())["image"].size, (320, 240))
        with self.assertRaises(ValueError):
            run_ela(helpers.jpeg_bytes(), quality=0)

    def test_ela_rejects_invalid_image(self):
        with self.assertRaises(Exception):
            run_ela(b"not an image")


class ComparatorTests(unittest.TestCase):
    def test_identical_files(self):
        a = create_evidence(helpers.jpeg_bytes(), "a.jpg")
        b = create_evidence(helpers.jpeg_bytes(), "b.jpg")
        r = compare_images(a, b)
        self.assertTrue(r["identical_bytes"])
        self.assertEqual(r["hashes"]["pHash"]["distance"], 0)

    def test_resized_copy_is_similar(self):
        original = helpers.jpeg_bytes()
        buf = io.BytesIO()
        helpers.base_image().resize((160, 120)).save(buf, "JPEG", quality=70)
        r = compare_images(create_evidence(original, "a.jpg"), create_evidence(buf.getvalue(), "b.jpg"))
        self.assertFalse(r["identical_bytes"])
        self.assertLessEqual(r["hashes"]["pHash"]["distance"], 10)

    def test_different_pictures_are_far_apart(self):
        rng = np.random.default_rng(1)
        noise = Image.fromarray(rng.integers(0, 255, (240, 320, 3), dtype=np.uint8), "RGB")
        buf = io.BytesIO()
        noise.save(buf, "PNG")
        r = compare_images(create_evidence(helpers.jpeg_bytes(), "a.jpg"), create_evidence(buf.getvalue(), "b.png"))
        self.assertGreater(r["hashes"]["pHash"]["distance"], 12)
        self.assertIn("different", r["verdict"].lower())

    def test_hash_helpers(self):
        self.assertEqual(hamming_distance(0b1010, 0b0110), 2)
        data = helpers.jpeg_bytes()
        for func in (average_hash, difference_hash, perceptual_hash):
            self.assertEqual(func(data), func(data))  # deterministic
            self.assertLess(func(data), 2 ** 64)

    def test_metadata_comparison_statuses(self):
        a = flatten_metadata(extract_image_properties(helpers.jpeg_bytes(helpers.make_exif(model="A1"))),
                             extract_exif(helpers.jpeg_bytes(helpers.make_exif(model="A1"))))
        b = flatten_metadata(extract_image_properties(helpers.jpeg_bytes(helpers.make_exif(model="B2", software="X"))),
                             extract_exif(helpers.jpeg_bytes(helpers.make_exif(model="B2", software="X"))))
        rows = {r["Field"]: r["Status"] for r in compare_metadata(a, b)}
        self.assertEqual(rows["EXIF ifd0: Model"], "different")
        self.assertEqual(rows["EXIF ifd0: Make"], "same")
        self.assertEqual(rows["EXIF ifd0: Software"], "only in B")

    def test_undecodable_image_raises_value_error(self):
        with self.assertRaises(ValueError):
            compare_images(create_evidence(b"junk", "a.jpg"), create_evidence(helpers.jpeg_bytes(), "b.jpg"))


if __name__ == "__main__":
    unittest.main()
