# Digital Image Forensics & Metadata Analyzer

A local, educational Python + Streamlit tool that examines images you own (or have permission to examine):
metadata, EXIF, GPS, hashes, JPEG/PNG structure, Error Level Analysis, image comparison, and a PDF
investigation report that separates **verified findings**, **observations** and **assumptions**.

> **Responsible use:** analyse only images you own or are authorised to examine. Everything runs on your
> computer; no image is uploaded anywhere. Results are indicators for human review, **not proof** of
> manipulation or authenticity. This is a learning project, not a certified forensic product.

## Why this is a cybersecurity project

This is a **digital forensics / DFIR (Digital Forensics and Incident Response)** project. It practises skills used in
security investigations:

* **Evidence integrity:** hash before analysis, re-hash after, read-only handling, documented limits of chain of custody.
* **Metadata and privacy risk:** shows how much a single photo can leak (device model, timestamps, GPS) - a core OSINT
  and privacy-awareness topic - and why reports withhold GPS by default.
* **Anti-forensics awareness:** metadata stripping, edited or forged timestamps, appended hidden data after JPEG/PNG end
  markers, and file-extension spoofing are all examined (with false-positive warnings).
* **File-format analysis:** JPEG segments, EXIF/TIFF structure and PNG chunk CRCs, the same skills used in malware and
  file-carving work.
* **Secure coding:** input validation, size limits, filename sanitising, decompression caps, output escaping, no network access.
* **Professional reporting:** separating verified facts, observations and assumptions, like a real investigation report.

## Features

| Area | What it does |
|---|---|
| Evidence handling | Reads the file once (read-only), records SHA-256 **before** analysis, re-checks it **after** |
| Metadata | File info, dimensions, DPI, colour mode/profile, full EXIF, camera, lens, timestamps, software, exposure, ISO, aperture, flash, author/copyright |
| GPS | Decimal + degrees/minutes/seconds, altitude, direction, GPS time, map **link** (never contacted by the tool) |
| Forensic checks | Missing EXIF, extension/content mismatch, editing-software hints, timestamp comparison (EXIF vs filesystem), EXIF-vs-actual size, thumbnail-shape check, data appended after JPEG/PNG end markers, JPEG quality estimate |
| Structure | JPEG segment walk (APPn, DQT, SOF...), PNG chunk walk with CRC verification and text chunks, EXIF thumbnail extraction |
| Hashes | MD5, SHA-1, SHA-256, verify against a known hash |
| Advanced | Error Level Analysis (with limitations), perceptual hashes (aHash/dHash/pHash), two-image metadata diff |
| Report | Downloadable PDF; GPS withheld by default; metadata is XML-escaped |

## Install and run

Requires **Python 3.11 or 3.12** (recommended) and Git (only needed for GitHub). Always run commands from the project folder.

### Windows 11 (PowerShell)
```powershell
cd digital-image-forensics
python -m venv venv
.\venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

### Linux (Ubuntu / Debian / Kali)
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
cd digital-image-forensics
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```
Other distributions: install Python 3, `venv` and `pip` with your package manager (`dnf`, `pacman`, ...).

### macOS (Terminal)
```bash
# install Python 3 and Git first if needed, e.g. with Homebrew: brew install python git
cd digital-image-forensics
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

The browser opens at `http://localhost:8501` (press `Ctrl+C` in the terminal to stop). Next time, only activate the
virtual environment again and run `streamlit run app.py`.

Try it with the bundled synthetic samples: `samples/sample_with_gps.jpg`, `sample_edited.jpg`,
`sample_no_metadata.png`, `sample_resized_copy.jpg` (regenerate with `python samples/make_samples.py`).

## Run the tests

With the virtual environment active (works the same on Windows, Linux and macOS):
```
python -m unittest discover -s tests -t . -v
```
Optional: `pip install -r requirements-dev.txt` and then `pytest`.

See `docs/TESTING.md` for exactly what has and has not been verified.

## Project structure

```
app.py                      Streamlit dashboard (9 pages, no analysis logic)
modules/
  evidence_handler.py       read-only loading, SHA-256 first, integrity re-checks
  hash_calculator.py        MD5 / SHA-1 / SHA-256
  metadata_extractor.py     file info, image properties, EXIF
  gps_extractor.py          GPS parsing and formatting
  jpeg_segments.py          JPEG segments, quality estimate, thumbnail
  png_inspector.py          PNG chunks and CRC checks
  image_analyzer.py         verified / observation / assumption findings
  ela_analyzer.py           Error Level Analysis
  image_comparator.py       perceptual hashes + metadata diff
  pipeline.py               runs everything in order
  report_generator.py       PDF report (ReportLab)
tests/  samples/  reports/  docs/
```
Architecture diagram and module explanations: `docs/ARCHITECTURE.md`.

## Design decisions (and one honest deviation)

* The original brief suggested ExifRead, piexif, ImageHash and OpenCV. This build uses **Pillow + numpy** instead:
  Pillow reads EXIF/GPS, and the perceptual hashes are implemented in `image_comparator.py` with numpy.
  Reason: fewer dependencies and every line could be tested while building. You may add those libraries
  later as a cross-check (a good extension exercise).
* Modules never touch Streamlit, so each can be tested alone.
* Only the standard library plus the five packages in `requirements.txt` are used. No network libraries are imported.

## Known limitations

* Metadata is self-reported and easily edited; **absence** of metadata is common and innocent.
* ELA and perceptual hashes produce false positives and false negatives (see the app and report text).
* GPS never proves where a person is or was.
* Browser uploads have no filesystem timestamps, so EXIF-vs-filesystem comparison needs a file loaded from disk
  (the Streamlit uploader cannot supply them).
* The PDF uses Helvetica: non-Latin metadata text may not print correctly.
* Not covered: MakerNotes decoding, video, RAW formats, clone-detection, AI-generated-image detection.

## Screenshots guidance (for your GitHub page)

Take screenshots with `samples/sample_with_gps.jpg` loaded (never use a real private photo): Dashboard,
Metadata Extraction (EXIF summary), Forensic Analysis (findings + ELA), Image Comparison (with
`sample_resized_copy.jpg`), and the PDF in `docs/sample_report.pdf`. Save them in `docs/screenshots/`
and link them here with `![Dashboard](docs/screenshots/dashboard.png)`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, reopen PowerShell |
| `streamlit` not recognised | Activate the venv first; or `python -m streamlit run app.py` |
| `ModuleNotFoundError: modules` | Run commands from the project root folder |
| pip fails to build a package | Use Python 3.11/3.12 (very new Python versions may lack wheels) |
| Linux: `No module named venv` / `ensurepip` | `sudo apt install python3-venv python3-pip` |
| macOS/Linux: `python: command not found` | Use `python3` outside the venv; inside the active venv `python` works |
| macOS/Linux: `Permission denied` on activate | Use `source venv/bin/activate` (do not run it as `./activate`) |
| Port 8501 busy | `streamlit run app.py --server.port 8502` |
| "Could not be fully decoded" | The file is damaged/truncated/not an image; other pages still show what was readable |
| Reports/ PDFs not in Git | Intentional: `.gitignore` excludes them because they may contain sensitive metadata |

## License
MIT (replace the name in `LICENSE`).
