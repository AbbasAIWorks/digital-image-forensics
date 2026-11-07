# Architecture

```mermaid
flowchart TD
    U[Browser upload] --> A[app.py Streamlit pages]
    A --> E[evidence_handler: read bytes, SHA-256 FIRST]
    E --> P[pipeline.analyze_evidence]
    P --> M[metadata_extractor]
    P --> G[gps_extractor]
    P --> J[jpeg_segments]
    P --> N[png_inspector]
    P --> I[image_analyzer: findings]
    A --> L[ela_analyzer]
    A --> C[image_comparator]
    A --> H[hash_calculator]
    P --> R[report_generator: PDF]
    I --> R
    L --> R
```
GitHub renders the diagram above automatically.

## Data flow in plain English
1. You upload an image. `evidence_handler` copies the bytes into memory, **hashes them immediately**, and freezes the object.
2. `pipeline` hands those bytes (never the original path) to each analysis module.
3. `image_analyzer` turns raw metadata into findings labelled **verified**, **observation** or **assumption**.
4. Pages show the results; `report_generator` turns the same results into a PDF.
5. After analysis the hash is recomputed (and the file on disk re-hashed, if loaded from disk) to prove nothing changed.

## What each module does
| Module | Job | Key functions |
|---|---|---|
| `evidence_handler` | Safe loading and integrity | `create_evidence`, `load_evidence_from_path`, `verify_integrity` |
| `hash_calculator` | Fingerprints | `compute_hashes`, `hash_file`, `verify_hash` |
| `metadata_extractor` | EXIF and properties | `extract_exif`, `extract_image_properties`, `clean_value` |
| `gps_extractor` | Location tags | `extract_gps`, `dms_to_decimal` |
| `jpeg_segments` | JPEG internals | `parse_jpeg`, `estimate_quality`, `extract_exif_thumbnail` |
| `png_inspector` | PNG internals | `inspect_png` (checks every CRC) |
| `image_analyzer` | Careful interpretation | `analyze_image`, `Finding` |
| `ela_analyzer` | Error Level Analysis | `run_ela` |
| `image_comparator` | Look-alike + metadata diff | `perceptual_hash`, `compare_images` |
| `pipeline` | Orchestration | `analyze_evidence` |
| `report_generator` | PDF | `generate_pdf` |

## Security choices
* Original never opened for writing; analysis uses in-memory bytes.
* File size cap (50 MB), filename sanitising, PNG decompression cap (anti zip-bomb), bounded parsing loops.
* Report text is XML-escaped; the HTML in the app contains only static text.
* No network libraries; the map link is plain text you may choose to open.
