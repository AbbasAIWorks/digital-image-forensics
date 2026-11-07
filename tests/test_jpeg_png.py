import io
import struct
import unittest

from PIL import Image

from modules.jpeg_segments import estimate_quality, extract_exif_thumbnail, parse_jpeg
from modules.png_inspector import inspect_png
from tests import helpers


class JpegTests(unittest.TestCase):
    def test_segment_walk(self):
        r = parse_jpeg(helpers.jpeg_bytes(helpers.make_exif()))
        names = [s["name"] for s in r["segments"]]
        self.assertEqual(names[0], "SOI")
        self.assertEqual(names[-1], "EOI")
        self.assertIn("APP1", names)
        self.assertIn("SOF0", names)
        self.assertTrue(r["has_exif_segment"])
        self.assertEqual(r["dimensions"], (320, 240))
        self.assertIsNone(r["error"])
        self.assertEqual(r["trailing_bytes"], 0)

    def test_quality_estimation_exact(self):
        for q in (50, 75, 90):
            r = parse_jpeg(helpers.jpeg_bytes(quality=q))
            self.assertEqual(r["quality"], (q, 0), f"quality {q}")

    def test_estimate_quality_function(self):
        table = parse_jpeg(helpers.jpeg_bytes(quality=80))["quant_tables"][0]
        self.assertEqual(estimate_quality(table)[0], 80)

    def test_trailing_data_detected(self):
        r = parse_jpeg(helpers.jpeg_bytes() + b"HIDDEN-PAYLOAD")
        self.assertEqual(r["trailing_bytes"], 14)

    def test_truncated_file_reports_error(self):
        data = helpers.jpeg_bytes()
        r = parse_jpeg(data[:-300])
        self.assertFalse(r["eoi_found"])
        self.assertIsNotNone(r["error"])

    def test_not_a_jpeg(self):
        r = parse_jpeg(b"hello")
        self.assertFalse(r["is_jpeg"])
        self.assertIsNotNone(r["error"])

    def test_thumbnail_extraction(self):
        buf = io.BytesIO()
        Image.new("RGB", (40, 30), (0, 128, 255)).save(buf, "JPEG")
        thumb = buf.getvalue()
        data = helpers.inject_exif_thumbnail(helpers.jpeg_bytes(), thumb)
        self.assertEqual(extract_exif_thumbnail(data), thumb)
        self.assertIsNone(extract_exif_thumbnail(helpers.jpeg_bytes()))

    def test_xmp_packet_is_captured(self):
        payload = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta>CreatorTool=Test</x:xmpmeta>"
        seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
        data = helpers.jpeg_bytes()
        r = parse_jpeg(data[:2] + seg + data[2:])
        self.assertIn("CreatorTool=Test", r["xmp"])


class PngTests(unittest.TestCase):
    def test_chunk_walk_and_text(self):
        r = inspect_png(helpers.png_bytes(text={"Author": "Student", "Software": "UnitTest"}))
        types = [c["type"] for c in r["chunks"]]
        self.assertEqual(types[0], "IHDR")
        self.assertEqual(types[-1], "IEND")
        self.assertEqual(r["crc_errors"], 0)
        self.assertIsNone(r["error"])
        keywords = {t["keyword"]: t["value"] for t in r["text"]}
        self.assertEqual(keywords["Author"], "Student")

    def test_exif_chunk(self):
        self.assertTrue(inspect_png(helpers.png_bytes(exif=helpers.make_exif()))["has_exif_chunk"])

    def test_crc_corruption_detected(self):
        data = bytearray(helpers.png_bytes())
        data[20] ^= 0xFF  # flip bits inside the IHDR data (bytes 16-28); its CRC no longer matches
        r = inspect_png(bytes(data))
        self.assertGreaterEqual(r["crc_errors"], 1)

    def test_trailing_data_after_iend(self):
        r = inspect_png(helpers.png_bytes() + b"EXTRA")
        self.assertEqual(r["trailing_bytes"], 5)

    def test_truncated_and_invalid(self):
        self.assertIsNotNone(inspect_png(helpers.png_bytes()[:60])["error"])
        self.assertFalse(inspect_png(b"nope")["is_png"])


if __name__ == "__main__":
    unittest.main()
