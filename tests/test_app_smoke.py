"""Smoke test for app.py using a FAKE 'streamlit' module.

What this proves: every page function runs end-to-end against the real backend
without raising (no typos, wrong names or bad data handling).
What this does NOT prove: that the real Streamlit UI renders correctly in a browser.
Run `streamlit run app.py` yourself for that.
"""
import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from tests import helpers


class StopCalled(Exception):
    pass


class FakeUpload:
    def __init__(self, name, data):
        self.name, self._data = name, data

    def getvalue(self):
        return self._data


def make_fake_streamlit(upload):
    st = MagicMock()
    st.session_state = {}
    st.file_uploader.return_value = upload
    st.button.return_value = True
    st.slider.return_value = 90
    st.text_input.return_value = ""
    st.checkbox.return_value = True
    st.columns.side_effect = lambda n, *a, **k: [MagicMock() for _ in range(n if isinstance(n, int) else len(n))]
    st.tabs.side_effect = lambda names: [MagicMock() for _ in names]
    st.stop.side_effect = StopCalled
    return st


class AppSmokeTests(unittest.TestCase):
    def load_app(self, upload):
        self.fake = make_fake_streamlit(upload)
        self.saved = sys.modules.get("streamlit")
        sys.modules["streamlit"] = self.fake
        sys.modules.pop("app", None)
        app = importlib.import_module("app")
        # The fake checkbox is always ticked, so "save a copy" would write PDFs: send them to a temp folder.
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        app.REPORTS_DIR = Path(self._tmp.name)
        return app

    def tearDown(self):
        sys.modules.pop("app", None)
        if getattr(self, "saved", None) is not None:
            sys.modules["streamlit"] = self.saved
        else:
            sys.modules.pop("streamlit", None)

    def test_all_pages_run_with_a_real_image(self):
        upload = FakeUpload("sample.jpg", helpers.jpeg_bytes(helpers.make_exif()))
        app = self.load_app(upload)
        app.page_upload()
        self.assertIn("evidence", self.fake.session_state)
        for page in (app.page_dashboard, app.page_metadata, app.page_gps, app.page_forensics,
                     app.page_hashes, app.page_compare, app.page_report, app.page_about):
            with self.subTest(page=page.__name__):
                page()
        self.assertTrue(self.fake.session_state["report_pdf"].startswith(b"%PDF-"))
        self.assertIn("ela", self.fake.session_state)

    def test_pages_run_with_png_and_with_a_corrupt_file(self):
        for name, data in (("a.png", helpers.png_bytes()), ("bad.jpg", b"not an image"), ("trunc.jpg", helpers.jpeg_bytes()[:400])):
            with self.subTest(name):
                app = self.load_app(FakeUpload(name, data))
                app.page_upload()
                for page in (app.page_dashboard, app.page_metadata, app.page_gps, app.page_forensics,
                             app.page_hashes, app.page_report):
                    page()

    def test_pages_stop_when_nothing_is_loaded(self):
        app = self.load_app(None)
        with self.assertRaises(StopCalled):
            app.page_metadata()

    def test_empty_upload_is_rejected_cleanly(self):
        app = self.load_app(FakeUpload("empty.jpg", b""))
        app.page_upload()
        self.assertNotIn("evidence", self.fake.session_state)
        self.fake.error.assert_called()

    def test_main_runs_every_page_through_the_sidebar(self):
        app = self.load_app(FakeUpload("sample.jpg", helpers.jpeg_bytes(helpers.make_exif())))
        for page in app.PAGES:
            with self.subTest(page=page):
                self.fake.sidebar.radio.return_value = page
                app.main()
        self.assertIn("evidence", self.fake.session_state)

    def test_main_routes_pages(self):
        app = self.load_app(None)
        self.fake.sidebar.radio.return_value = "About the Project"
        app.main()
        self.fake.header.assert_called_with("About the Project")


if __name__ == "__main__":
    unittest.main()
