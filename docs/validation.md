# Validation of 2.0.0

## Test environments

* Debian 13 cloud host, x86-64, Python 3.12.14 and Tesseract 5.5.0. The host already had the system programs. Spanish trained data came from the official tessdata_fast repository. The installer ran with PDFREAPER_SKIP_APT=1. All 14 tests passed with the audit extra. A separate unpacked core installation passed replacement, verification and Spanish OCR smoke tests.
* Ubuntu 24.04 Docker, Python 3.12.3 and Tesseract 5.3.4 with the distribution's English and Spanish packs. Docker installed the pinned apt packages and ran the install script with the apt step skipped. The managed network required the system trust bundle as a temporary build secret. The final Compose run used a non-root user with networking disabled. All 14 tests passed with zero skips. The interactive native sudo installation was not tested on bare-metal Ubuntu.
* The lock check, installed dependency compatibility check and Ruff lint passed. The synthetic fixture suite exercises the six CLI commands, case handling, overlapping rules, spacing and overflow, refused edits, hidden text, provisional redaction checks, optional scanning, OCR corrections, confidence review and three art formats. The signature fixture uses a signature field. No real person's signed document was used.
* Repeated replacement and Spanish OCR of the same sample produced identical PDF SHA-256 digests within each environment. Reports include paths and can differ between workspaces. This does not establish determinism across all inputs, library releases or platforms.
* PDFium rendered generated PDFs. Separately, Poppler pdftoppm rendered five nonblank pages spanning a replacement, a mixed searchable copy, an OCR correction and a standalone art page. pdftotext recovered the edited words. The host emitted font cache warnings due to the read-only home directory. Rendering completed successfully.

## One-page reference measurements

One CPU-only host run of `python scripts/benchmark.py` including interpreter startup gave the following results.

| Operation | Fixture | Wall seconds | Pages/s | Peak RSS MiB |
|---|---|---:|---:|---:|
| Replacement | digital | 0.248 | 4.03 | 54.8 |
| Audit with term check | covered | 0.203 | 4.93 | 53.9 |
| English + Spanish OCR at 200 DPI | scanned | 2.071 | 0.48 | 109.7 |

These are smoke benchmarks for small synthetic pages. Linux wait4 reports a maximum resident size, which does not sum concurrent processes. Actual throughput and memory depend on document complexity, page dimensions, DPI and local load. Multi-page files can require much more memory. The 64 megapixel guard applies to the review render only.

## Reproduce the source archive

From the source root run `python scripts/package.py ../pdfreaper-2.0.0.zip`. Use a new destination. The script uses fixed timestamps, sorted files and an explicit list of example documents. Local inputs, outputs, virtual environments and caches are excluded. The ZIP contains source and the dependency lock. It requires network access for first installation.
