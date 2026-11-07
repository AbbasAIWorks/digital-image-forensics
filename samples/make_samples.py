"""Create SYNTHETIC sample images (no real people or places) for demos and tests.

Run from the project root:   python samples/make_samples.py
GPS coordinates used are those of a famous public landmark (Eiffel Tower area).
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.helpers import base_image, make_exif  # noqa: E402


def main():
    out = ROOT / "samples"
    image = base_image((640, 480))
    exif = make_exif(gps=True, make="SampleCam", model="Demo-1", original="2024:05:01 10:00:00")
    image.save(out / "sample_with_gps.jpg", "JPEG", quality=90, exif=exif)
    edited = make_exif(gps=False, software="Adobe Photoshop 25.0", modified="2024:06:15 18:30:00",
                       make="SampleCam", model="Demo-1")
    image.save(out / "sample_edited.jpg", "JPEG", quality=75, exif=edited)
    image.save(out / "sample_no_metadata.png", "PNG")
    buf = io.BytesIO()
    image.resize((320, 240)).save(buf, "JPEG", quality=60)
    (out / "sample_resized_copy.jpg").write_bytes(buf.getvalue())
    print("Created samples in", out)


if __name__ == "__main__":
    main()
