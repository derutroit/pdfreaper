"""Page classification, word review and local searchable copies."""

import csv
import io
import os
import re
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
from PIL import ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .files import digest, read_json, validate
from .replace import Rules, encoded


def classify(page):
    with closing(page.get_textpage()) as tp:
        text = bool(tp.get_text_bounded().strip())
    images = any(
        obj.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE for obj in page.get_objects()
    )
    return (
        "hybrid"
        if images and text
        else "scanned"
        if images
        else "digital"
        if text
        else "blank_or_vector"
    )


def local(command, tmp, timeout):
    env = dict(
        os.environ,
        OMP_THREAD_LIMIT="1",
        TMPDIR=str(tmp.resolve()),
        SOURCE_DATE_EPOCH="946684800",
    )
    trained = Path(sys.prefix) / "tessdata"
    if (trained / "spa.traineddata").exists():
        env.setdefault("TESSDATA_PREFIX", str(trained))
    proc = subprocess.run(
        command, capture_output=True, encoding="utf8", env=env, timeout=timeout
    )
    if proc.returncode:
        raise RuntimeError(
            f"{command[0]} failed ({proc.returncode}): {proc.stderr[-600:]}"
        )
    return proc.stdout


def words(image, j, args):
    path = j.tmp / "page.png"
    image.save(path, dpi=(args.dpi, args.dpi))
    data = local(
        [
            "tesseract",
            str(path),
            "stdout",
            "-l",
            args.lang,
            "--dpi",
            str(args.dpi),
            "tsv",
        ],
        j.tmp,
        180,
    )
    for item in csv.DictReader(
        io.StringIO(data), delimiter="\t", quoting=csv.QUOTE_NONE
    ):
        if item["level"] != "5" or not item["text"].strip():
            continue
        x, y, w, h = (int(item[k]) for k in ("left", "top", "width", "height"))
        conf = float(item["conf"])
        yield {
            "text": item["text"],
            "confidence": conf,
            "box": [x, y, x + w, y + h],
            "review": conf < args.confidence,
        }


def corrected_page(canvas, image, size, tokens, rules):
    """Flatten this opt-in copy. Paint corrections and add searchable text."""
    width, height = size
    sx, sy = width / image.width, height / image.height
    canvas.setPageSize(size)
    canvas.drawImage(ImageReader(image), 0, 0, width, height)
    for item in tokens:
        original = item["text"]
        text = original
        hits = rules.matches(original)
        if hits and not item["review"]:
            # Only whole words can be corrected at a single word box.
            if hits[0][:2] != (0, len(original)):
                item.update(review=True, reason="partial match")
            else:
                text = hits[0][3]
        try:
            encoded(text)
        except UnicodeError:
            item.update(review=True, reason="unsupported encoding")
            text = original
            try:
                encoded(text)
            except UnicodeError:
                continue
        left, t, r, b = item["box"]
        x, y, w, h = left * sx, height - b * sy, (r - left) * sx, (b - t) * sy
        if w <= 0 or h <= 0:
            item.update(review=True, reason="empty box")
            continue
        changed = text != original
        if changed and stringWidth(text, "Helvetica", h) > w * 1.5:
            item.update(review=True, reason="overflow")
            text = original
            changed = False
        if changed:
            item["corrected"] = text
            canvas.setFillColorRGB(1, 1, 1)
            canvas.rect(x, y, w, h, stroke=0, fill=1)
            canvas.setFillColorRGB(0, 0, 0)
        if text:
            run = canvas.beginText(x, y + 0.1 * h)
            run.setFont("Helvetica", h)
            run.setHorizScale(100 * w / stringWidth(text, "Helvetica", h))
            run.setTextRenderMode(0 if changed else 3)
            run.textOut(text)
            canvas.drawText(run)
    canvas.showPage()


def searchable(j, args, result):
    raw = j.tmp / "searchable.pdf"
    local(
        [
            sys.executable,
            "-I",
            "-m",
            "ocrmypdf",
            "--mode",
            "redo",
            "--jobs",
            "1",
            "--output-type",
            "pdf",
            "--optimize",
            "0",
            "--oversample",
            str(args.dpi),
            "-l",
            args.lang,
            str(j.path),
            str(raw),
        ],
        j.tmp,
        900,
    )
    with pikepdf.open(raw) as pdf:
        pdf.docinfo["/Title"] = "EDITED COPY - pdfreaper OCR"
        for field in ("/ModDate", "/CreationDate"):
            if field in pdf.docinfo:
                del pdf.docinfo[field]
        if "/Metadata" in pdf.Root:
            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                for field in (
                    "xmp:ModifyDate",
                    "xmp:CreateDate",
                    "xmp:MetadataDate",
                    "xmpMM:InstanceID",
                    "xmpMM:DocumentID",
                ):
                    if field in meta:
                        del meta[field]
                meta["dc:title"] = "EDITED COPY - pdfreaper OCR"
        # OCRmyPDF grafts a randomly named form onto each page. Rename
        # only new forms, and change Do operands, never arbitrary PDF bytes.
        for n, page in enumerate(pdf.pages):
            forms = page.Resources.get("/XObject", {})
            source = j.reader.pages[n].get("/Resources")
            prior = source.get_object().get("/XObject") if source else None
            original = set(prior.get_object().keys()) if prior else set()
            names = [
                k
                for k in forms.keys()
                if re.fullmatch(r"/OCR-[A-Za-z0-9_-]{22}", k) and k not in original
            ]
            if not names:
                continue
            ops = pikepdf.parse_content_stream(page)
            for old in names:
                new = f"/ReaperOCR{n}"
                if new in forms:
                    continue
                for i, op in enumerate(ops):
                    if str(op.operator) == "Do" and str(op.operands[0]) == old:
                        ops[i] = pikepdf.ContentStreamInstruction(
                            [pikepdf.Name(new)], op.operator
                        )
                forms[new] = forms[old]
                del forms[old]
            page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(ops))
        if "/ID" in pdf.trailer:
            del pdf.trailer["/ID"]
        pdf.save(result, deterministic_id=True)


def ocr(j, args):
    if not 72 <= args.dpi <= 600 or not 0 <= args.confidence <= 100:
        raise ValueError("DPI must be 72–600 and confidence 0–100")
    rules = Rules(read_json(args.corrections)) if args.corrections else None
    result = j.tmp / "result.pdf"
    canvas = None
    if rules:
        j.report["corrections_sha256"] = digest(args.corrections)
        canvas = Canvas(str(result), invariant=1)
        canvas.setTitle("EDITED COPY - pdfreaper OCR corrections")
    pages = []
    with pdfium.PdfDocument(j.path) as doc:
        for n, page in enumerate(doc, 1):
            kind = classify(page)
            w, h = page.get_size()
            scale = args.dpi / 72
            if w * h * scale**2 > 64000000:
                raise ValueError(f"page {n} exceeds 64 megapixels, lower --dpi")
            with closing(page.render(scale=scale)) as bitmap:
                image = bitmap.to_pil().convert("RGB")
            tokens = list(words(image, j, args))
            if canvas:
                corrected_page(canvas, image, (w, h), tokens, rules)
            if args.boxes:
                draw = ImageDraw.Draw(image)
                for item in tokens:
                    draw.rectangle(
                        item["box"],
                        outline="red" if item["review"] else "green",
                        width=2,
                    )
                name = f"{j.stem}.boxes-{n}.png"
                image.save(j.tmp / name)
                j.stage(j.tmp / name, name)
            pages.append(
                {
                    "page": n,
                    "type": kind,
                    "pixels": image.size,
                    "words": tokens,
                    "review": not tokens or any(t["review"] for t in tokens),
                }
            )
            page.close()
    kinds = {p["type"] for p in pages} - {"blank_or_vector"}
    j.report.update(
        document_type="hybrid"
        if len(kinds) > 1
        else next(iter(kinds), "blank_or_vector"),
        recognition=pages,
        dpi=args.dpi,
        language=args.lang,
        confidence=args.confidence,
        review_pages=[p["page"] for p in pages if p["review"]],
    )
    if canvas:
        canvas.save()
    else:
        searchable(j, args, result)
    validate(result, len(pages))
    j.stage(result, j.stem + (".corrected.edited.pdf" if rules else ".ocr.edited.pdf"))
