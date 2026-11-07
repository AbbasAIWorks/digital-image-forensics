import unittest

from PIL.TiffImagePlugin import IFDRational as R

from modules.gps_extractor import dms_to_decimal, extract_gps, format_dms
from tests import helpers


class GpsTests(unittest.TestCase):
    def test_gps_extraction(self):
        g = extract_gps(helpers.jpeg_bytes(helpers.make_exif(gps=True)))
        self.assertTrue(g["present"])
        self.assertAlmostEqual(g["latitude"], 48.858333, places=5)
        self.assertAlmostEqual(g["longitude"], 2.294444, places=5)
        self.assertEqual(g["altitude_m"], 35.0)
        self.assertIn("48\u00b0 51' 30.00\" N", g["readable"])
        self.assertIn("openstreetmap.org", g["map_link"])
        self.assertTrue(any("does NOT prove" in w for w in g["warnings"]))

    def test_no_gps(self):
        g = extract_gps(helpers.jpeg_bytes(helpers.make_exif(gps=False)))
        self.assertFalse(g["present"])
        self.assertNotIn("map_link", g)

    def test_southern_western_hemisphere_and_below_sea_level(self):
        exif = helpers.make_exif(gps=False)
        ifd = exif.get_ifd(0x8825)
        ifd[1], ifd[2], ifd[3], ifd[4] = "S", (R(33, 1), R(52, 1), R(0, 1)), "W", (R(70, 1), R(30, 1), R(0, 1))
        ifd[5], ifd[6] = b"\x01", R(10, 1)
        g = extract_gps(helpers.jpeg_bytes(exif))
        self.assertLess(g["latitude"], 0)
        self.assertLess(g["longitude"], 0)
        self.assertEqual(g["altitude_m"], -10.0)

    def test_out_of_range_coordinates_rejected(self):
        exif = helpers.make_exif(gps=False)
        ifd = exif.get_ifd(0x8825)
        ifd[1], ifd[2], ifd[3], ifd[4] = "N", (R(95, 1), R(0, 1), R(0, 1)), "E", (R(2, 1), R(0, 1), R(0, 1))
        g = extract_gps(helpers.jpeg_bytes(exif))
        self.assertFalse(g["present"])
        self.assertTrue(any("outside valid ranges" in w for w in g["warnings"]))

    def test_conversion_helpers(self):
        self.assertAlmostEqual(dms_to_decimal((10, 30, 0), "S"), -10.5)
        self.assertIsNone(dms_to_decimal(None, "N"))
        self.assertTrue(format_dms(-10.5, "N", "S").endswith("S"))

    def test_garbage_input(self):
        self.assertFalse(extract_gps(b"garbage")["present"])


if __name__ == "__main__":
    unittest.main()
