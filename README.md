![PDFREAPER by ketr0it](assets/pdfreaper-preview.png)

# pdfreaper 2.0

A CPU-only CLI for personal, offline PDF processing and byte art. It runs locally with no AI services, account, or document uploads. Install once with network access. All processing commands work offline.

## Start on Ubuntu 24.04 LTS

Use a directory you own with Python 3.12 or newer. Clone from GitHub and run

```bash
git clone https://github.com/derutroit/pdfreaper.git && cd pdfreaper
./install.sh --audit && source .venv/bin/activate
pdfreaper
pdfreaper --help
pdfreaper preview examples/digital.pdf --map examples/rules.json
pdfreaper replace examples/digital.pdf --map examples/rules.json
```

The installer uses apt with sudo for system packages and installs the locked Python environment in .venv. Omit `--audit` for a smaller install with the built-in auditor. The switch adds unredact-tools. Running the installer again syncs the selected extras. With system dependencies already present, use `PDFREAPER_SKIP_APT=1 ./install.sh --audit`. Activate the environment in each new shell or call `.venv/bin/pdfreaper` directly.

The sample replacement creates **output/digital.edited.pdf** and **reports/digital.replace.json**. Look for “Oak Bay / Sky / blue / 2026”. Use `--workdir run2` to keep a second run separate. Existing filenames, including report names, cause an error. Use a filesystem that supports hard links.

If apt reports missing packages, run `apt-cache policy tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa`. If any candidate is missing on Ubuntu 24.04, check that Universe is enabled and `sudo apt-get update` succeeds. Retry the installer before activating .venv. A fresh Git clone has no .venv until setup creates it.

## Startup logo

Run `pdfreaper` without arguments for the logo and command list. Run `pdfreaper --logo` for just the logo. The command returns to the shell so you can enter your next command. The Docker equivalent is `docker compose run --rm pdfreaper`.

Kitty and iTerm2 can display the [transparent PNG](src/pdfreaper/pdfreaper-dark.png) directly on a dark background. Other UTF-8 terminals use a character rendition of the same mascot. The ANSI Shadow design uses a monochrome jester, muted coral accents and a hex signature spelling PDFREAPER. The character version fits in 76 columns by 10 rows. Use an 80 × 24 terminal to see the whole layout. Narrow windows show a shorter version. Use `NO_COLOR=1 pdfreaper` for monochrome text. Redirected output is plain text. Help, version and processing commands stay banner-free.

## Replace and preview

```bash
mkdir -p input
cp -n examples/digital.pdf examples/hybrid.pdf input/
pdfreaper batch input --map examples/rules.json --ignore-case --dry-run
pdfreaper batch input --map examples/rules.json --ignore-case --workdir batch1
```

Use a UTF-8 JSON object with unique, nonempty keys and string values. The example map contains

```json
{"Blue Lake":"Oak Bay", "Blue":"Sky", "Sky":"Sun", "2024":"2026"}
```

Keys match literal substrings. Longer keys win overlapping spans, then lexical key order, then the earliest offset for the same key. Only original text participates. “Blue” becomes “Sky” once. Case matters unless you pass `--ignore-case`. Batch visits one directory in sorted order, continues after file errors and returns failure if any file failed. Preview and dry runs only publish reports.

For safety, edits are limited to individual strings in page-level Tj and TJ operations using Type 1 fonts with explicit WinAnsi encoding and no ToUnicode override. For custom fonts the editor uses the PDF's FirstChar, LastChar and Widths entries, including positive advances for every byte in the match and replacement. It respects a declared CharSet and skips subset names without one. Standard Helvetica, Courier and Times variants can also use built-in metrics. Widths alone cannot guarantee that a font contains a particular glyph. Check edited copies visually, especially when the original font is not embedded. Each edit keeps the font and compensates the advance in thousandths of an em so later text stays positioned. A wider substitution is skipped as `overflow`. An empty replacement removes the glyphs and preserves their advance. Check the events and review count. Unsupported runs can coexist with successful edits. Zero accepted matches produces no PDF.

There is no reflow, cross-string matching, editing inside Form XObjects, embedded font remapping or reliable handling of complex scripts. Nonstandard text spacing and rendering modes are skipped. An image-only scan needs OCR. Replacing visible text is **unsafe for redaction**. Old information can remain elsewhere in a PDF.

## Recognize and correct

```bash
pdfreaper ocr examples/mixed.pdf --lang eng+spa --dpi 200 --confidence 90 --boxes
pdfreaper ocr examples/scanned.pdf --lang spa --dpi 200
pdfreaper ocr examples/scanned.pdf --corrections examples/corrections.json --dpi 200 --workdir corrected
```

PDFium checks each page for text and raster images. Text alone is digital, images alone are scanned, and both or mixed page types are hybrid. Empty and vector-only pages have a separate label. A logo or preexisting OCR layer can change classification.

Tesseract recognizes the rendered pages at 72–600 DPI (default 300, maximum 64 megapixels per page). Choose eng, spa, eng+spa or spa+eng. Tesseract reports confidence from 0 to 100. Below the threshold (default 85), words turn red in the optional box PNGs and appear with `review: true`. Other boxes are green. Coordinates are left, top, right and bottom in pixels from the top left. Empty recognition also flags a page. Review reports contain full recognized text. Spanish-only mode can improve accents on Spanish pages.

Normally OCRmyPDF runs a separate redo pass with a minimum sampling DPI and one worker. It preserves existing visible text where supported and adds a searchable layer. The final text can differ from the review pass. Confidence flags guide review and do not filter the normal searchable layer.

With `--corrections`, the tool instead creates a raster-based edited copy from the review pass. The example changes HELLO to HOLA. It requires exact case-sensitive whole words, sufficient confidence, supported encoding and a fit within the correction limit. It draws approved changes on white boxes and reconstructs searchable text. Check the result on complex backgrounds. This path loses links, forms, vector detail and original fonts. Original pixels can still exist behind corrections. Never use it to conceal information.

## Audit authorized documents

```bash
pdfreaper audit examples/covered.pdf --verify examples/verify.json --unredact
pdfreaper audit examples/redacted.pdf --verify examples/verify.json
pdfreaper audit examples/hidden.pdf
```

Use a JSON list of sensitive terms with `--verify`. The built-in checks inspect extracted text with two readers, document information and UTF-8 XMP, ignoring case and whitespace. Reports refer to terms by zero-based index. They also flag invisible text, intersecting text and shapes, Redact annotations, attachments and certain interactive features. The optional local scanner adds category counts and severities. See [scanner verification](docs/scanner.md).

The covered fixture contains searchable text under a rectangle. In the redacted control that text was never written. Expect `term_found` and `no_hits_in_checked_layers`, respectively, with the example commands. Other findings can yield `review`. Metadata field names are listed separately. Overlap can be decorative and invisible text may be legitimate OCR. The auditor cannot certify redaction. It does not exhaustively search pixels, revisions, encodings, nested files or metadata. Inspect those separately and visually check every page before sharing. Audit works on a private snapshot and publishes only a report.

## Hex and ASCII art

```bash
pdfreaper hexart --palette examples/palette.json --output output/art.svg
pdfreaper hexart --palette examples/palette.json --ascii --text 'HELLO!' --columns 6 --output output/art.png
pdfreaper hexart --palette examples/palette.json --hex 'F0 09 C2 FF' --columns 4 --output output/art.pdf
```

[Make your own palette and byte grid](docs/hexart.md). Artwork goes to the exact `--output` path. The work directory controls reports and temporary files.

## Files and privacy

* Keep source documents in input/. Outputs and reports go to output/ and reports/. Private job folders under temp/ are cleaned on normal completion or handled errors. A killed process may leave temporary files. Keep the entire work directory private.
* The CLI prints one JSON result per successful file with SHA-256 checksums for outputs and the report. Reports include the input digest and relevant map or palette digest. Treat reports, artwork, and diagnostic messages as potentially sensitive. Each file is published individually. An interrupted job may leave some finished files.
* Edited PDFs use .edited.pdf and an EDITED COPY metadata title. Encrypted PDFs are rejected. Signature fields, signature dictionaries, byte ranges and document permissions block rewriting. These guards do not cryptographically authenticate files. Keep originals as the authoritative records.
* Exit 0 means processing completed, including possible findings and skipped matches. Exit 1 indicates a runtime error, emitted as JSON on stderr. Invalid CLI arguments use argparse and exit 2. Third-party libraries may also print diagnostics.
* Treat unfamiliar PDFs as untrusted. Prefer an isolated, network-disabled container and resource limits. Large documents and complex graphics can exhaust CPU, RAM or disk.

## Docker and Compose

Docker Engine with BuildKit and Compose v2 are required for this option. The image uses Ubuntu 24.04. Prepare writable directories before starting the non-root container.

```bash
mkdir -p input output reports temp
export LOCAL_UID=$(id -u) LOCAL_GID=$(id -g)
INSTALL_OPTIONS=--audit docker compose build
docker compose run --rm pdfreaper preview examples/hybrid.pdf --map examples/rules.json
docker compose run --rm pdfreaper ocr examples/mixed.pdf --lang eng+spa --dpi 200 --boxes
```

Compose mounts input and examples read-only and disables networking at runtime. Use fresh output names if you have already run the native examples. Keep files under the mounted directories to persist them. For a core build omit INSTALL_OPTIONS. Where a managed proxy requires a custom trusted CA, you can build the same image with `docker build --secret id=system_ca,src=/etc/ssl/certs/ca-certificates.crt --build-arg INSTALL_OPTIONS=--audit -t pdfreaper-pdfreaper .` from the pdfreaper directory. The CA bundle is mounted only during installation.

## Verify and benchmark

```bash
python -m unittest discover -s tests -v
python scripts/benchmark.py
docker compose run --rm --entrypoint python pdfreaper -m unittest discover -s /opt/pdfreaper/tests -v
```

The suite uses synthetic files from examples/. Their generator is tests/fixtures.py and refuses to overwrite them. The optional scanner test skips on a core-only installation. Every produced PDF is reopened and rendered page by page with PDFium. [Validation results and limitations](docs/validation.md) include independent Poppler checks.

The lock pins Python dependencies with hashes. The native installer pins uv and uses the Tesseract and language pack versions available from your configured apt repositories. Docker pins the Ubuntu base digest, Tesseract and language packs. Other operating system packages receive repository updates. Byte equality across different tool versions, platforms and arbitrary PDFs is not guaranteed.

See [LICENSE](LICENSE) for the GNU GPL v3 and [scanner notes](docs/scanner.md) for third-party licensing.
