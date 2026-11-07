import os
import tempfile
import unittest
from unittest import mock

from modules import evidence_handler as eh
from modules.hash_calculator import compute_hashes, hash_file, verify_hash
from modules.pipeline import analyze_evidence
from tests import helpers


class HashTests(unittest.TestCase):
    def test_known_vectors_for_abc(self):
        h = compute_hashes(b"abc")
        self.assertEqual(h["md5"], "900150983cd24fb0d6963f7d28e17f72")
        self.assertEqual(h["sha1"], "a9993e364706816aba3e25717850c26c9cd0d89d")
        self.assertEqual(h["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_empty_input_hash(self):
        self.assertEqual(compute_hashes(b"")["sha256"],
                         "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_hash_file_matches_hash_bytes(self):
        data = os.urandom(3 * 1024 * 1024 + 17)  # bigger than one 1 MB chunk
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(data)
        try:
            self.assertEqual(hash_file(tmp.name), compute_hashes(data))
        finally:
            os.remove(tmp.name)

    def test_verify_hash(self):
        h = compute_hashes(b"abc")
        self.assertEqual(verify_hash(h["sha256"].upper(), h), "sha256")
        self.assertEqual(verify_hash(h["md5"], h), "md5")
        self.assertIsNone(verify_hash("0" * 64, h))
        self.assertIsNone(verify_hash("short", h))


class EvidenceTests(unittest.TestCase):
    def test_empty_and_oversize_rejected(self):
        with self.assertRaises(eh.EvidenceError):
            eh.create_evidence(b"", "a.jpg")
        with mock.patch.object(eh, "MAX_BYTES", 10):
            with self.assertRaises(eh.EvidenceError):
                eh.create_evidence(b"x" * 11, "a.jpg")

    def test_filename_is_sanitised(self):
        self.assertEqual(eh.create_evidence(b"x", "..\\..\\evil\x00name.jpg").filename, "evilname.jpg")

    def test_evidence_is_frozen(self):
        ev = eh.create_evidence(b"abc", "a.jpg")
        with self.assertRaises(Exception):
            ev.filename = "other"

    def test_missing_file(self):
        with self.assertRaises(eh.EvidenceError):
            eh.load_evidence_from_path("does_not_exist.jpg")

    def test_original_file_not_modified_by_full_analysis(self):
        data = helpers.jpeg_bytes(helpers.make_exif())
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "evidence.jpg")
            with open(path, "wb") as f:
                f.write(data)
            before = os.stat(path).st_mtime_ns
            evidence = eh.load_evidence_from_path(path)
            result = analyze_evidence(evidence)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), data)           # bytes identical
            self.assertEqual(os.stat(path).st_mtime_ns, before)  # modification time identical
            self.assertTrue(result["integrity_verified"])
            self.assertTrue(result["source_unchanged"])

    def test_detect_format(self):
        self.assertEqual(eh.detect_format(helpers.jpeg_bytes()), "JPEG")
        self.assertEqual(eh.detect_format(helpers.png_bytes()), "PNG")
        self.assertEqual(eh.detect_format(b"hello world"), "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
