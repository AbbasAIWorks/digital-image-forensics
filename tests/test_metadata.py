import unittest

from modules.evidence_handler import create_evidence
from modules.metadata_extractor import extract_exif, extract_file_info, extract_image_properties
from tests import helpers


class ExifTests(unittest.TestCase):
    def test_exif_summary_values(self):
        data = helpers.jpeg_bytes(helpers.make_exif(software="Camera FW 1.0"))
        s = extract_exif(data)["summary"]
        self.assertEqual(s["Camera manufacturer"], "TestCam")
        self.assertEqual(s["Camera model"], "Model X")
        self.assertEqual(s["Captured (DateTimeOriginal)"], "2024:05:01 10:00:00")
        self.assertEqual(s["Software"], "Camera FW 1.0")
        self.assertEqual(s["Exposure time"], "1/250 s")
        self.assertEqual(s["Aperture"], "f/2.8")
        self.assertEqual(s["ISO"], 200)
        self.assertEqual(s["Focal length"], "50 mm")
        self.assertTrue(s["Orientation"].startswith("1"))

    def test_exif_in_png(self):
        self.assertTrue(extract_exif(helpers.png_bytes(exif=helpers.make_exif()))["present"])

    def test_missing_metadata(self):
        for data in (helpers.jpeg_bytes(), helpers.png_bytes()):
            result = extract_exif(data)
            self.assertFalse(result["present"])
            self.assertTrue(all(v is None for v in result["summary"].values()))

    def test_invalid_and_corrupt_inputs_do_not_crash(self):
        for data in (b"not an image at all", b"\xff\xd8\xff\xe0garbage", helpers.jpeg_bytes()[:200]):
            result = extract_exif(data)
            self.assertFalse(result["present"])


class PropertyTests(unittest.TestCase):
    def test_jpeg_properties(self):
        p = extract_image_properties(helpers.jpeg_bytes())
        self.assertTrue(p["decodable"])
        self.assertEqual((p["format"], p["mode"], p["width"], p["height"]), ("JPEG", "RGB", 320, 240))
        self.assertEqual(p["color_profile"], "none embedded")

    def test_png_properties(self):
        p = extract_image_properties(helpers.png_bytes())
        self.assertTrue(p["decodable"])
        self.assertEqual(p["format"], "PNG")

    def test_invalid_file(self):
        p = extract_image_properties(b"this is just text")
        self.assertFalse(p["decodable"])
        self.assertIn("UnidentifiedImageError", p["error"])

    def test_truncated_jpeg_is_flagged_not_decodable(self):
        data = helpers.jpeg_bytes()
        p = extract_image_properties(data[: len(data) // 2])
        self.assertFalse(p["decodable"])
        self.assertEqual(p["width"], 320)  # header info is still reported

    def test_file_info_sizes(self):
        ev = create_evidence(b"x" * 2048, "Photo.JPG")
        info = extract_file_info(ev)
        self.assertEqual(info["Extension"], ".jpg")
        self.assertEqual(info["Size (bytes)"], 2048)
        self.assertEqual(info["Size (KB)"], 2.0)


if __name__ == "__main__":
    unittest.main()
