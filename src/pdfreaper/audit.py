"""Read-only heuristics. Findings deliberately omit recovered values."""

import json
import subprocess
import sys
from contextlib import closing

import pypdfium2 as pdfium

from .files import digest, read_json


def external(j):
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "unredact_tools",
            "scan",
            "--fast",
            "--all",
            "--json",
            str(j.path),
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode not in (0, 2):
        raise RuntimeError(
            "local unredact scan failed; check the optional installation"
        )
    (result,) = json.loads(proc.stdout)
    if result.get("error") or result.get("sha256") != digest(j.path):
        raise ValueError("scanner did not verify input")
    return {
        "counts": result["counts"],
        "findings": [
            {"severity": f["severity"], "category": f["category"]}
            for f in result["findings"]
        ],
    }


def overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def normalize(text):
    return "".join(text.casefold().split())


def audit(j, args):
    terms = read_json(args.verify) if args.verify else []
    if args.verify and (
        not isinstance(terms, list)
        or not terms
        or not all(isinstance(t, str) and t.strip() for t in terms)
    ):
        raise ValueError("--verify needs a JSON array of nonblank strings")
    findings = []
    metadata = j.reader.metadata or {}

    def inspect(text, scope):
        compact = normalize(text)
        for i, t in enumerate(terms):
            if normalize(t) in compact:
                finding = {"kind": "term_present", "term_index": i, "scope": scope}
                if finding not in findings:
                    findings.append(finding)

    for key, value in metadata.items():
        inspect(str(value), "metadata")
    root = j.reader.root_object
    if "/Metadata" in root:
        inspect(root["/Metadata"].get_data().decode("utf8", "replace"), "xmp")
    for field in ("/OCProperties", "/OpenAction", "/AcroForm", "/AA"):
        if field in root:
            findings.append({"kind": "interactive_or_layered", "field": field})
    if next(j.reader.attachment_list, None) is not None:
        findings.append({"kind": "attachments"})
    with pdfium.PdfDocument(j.path) as doc:
        for n, page in enumerate(doc, 1):
            pdfpage = j.reader.pages[n - 1]
            for ref in pdfpage.annotations or []:
                subtype = ref.get_object().get("/Subtype")
                findings.append(
                    {
                        "kind": "unapplied_redaction"
                        if subtype == "/Redact"
                        else "annotation",
                        "page": n,
                    }
                )
            with closing(page.get_textpage()) as tp:
                inspect(tp.get_text_bounded(), n)
            if terms:
                inspect(pdfpage.extract_text(), n)
            text = []
            paths = []
            for obj in page.get_objects():
                if obj.type == pdfium.raw.FPDF_PAGEOBJ_TEXT:
                    text.append(obj.get_bounds())
                    if pdfium.raw.FPDFTextObj_GetTextRenderMode(obj) in (3, 7):
                        findings.append({"kind": "invisible_text", "page": n})
                if obj.type == pdfium.raw.FPDF_PAGEOBJ_PATH:
                    paths.append(obj.get_bounds())
            if any(overlap(a, b) for a in text for b in paths):
                findings.append({"kind": "possible_text_under_shape", "page": n})
            page.close()
    if args.unredact:
        j.report["unredact"] = external(j)
    severe = any(
        f["severity"] in ("critical", "high")
        for f in j.report.get("unredact", {}).get("findings", [])
    )
    j.report.update(
        metadata_fields=sorted(metadata),
        xmp="/Metadata" in root,
        findings=findings,
        checked_terms=len(terms),
        verify_sha256=digest(args.verify) if args.verify else None,
        verification="term_found"
        if any(f["kind"] == "term_present" for f in findings)
        else "review"
        if findings or severe
        else "no_hits_in_checked_layers"
        if terms
        else "not_requested",
        limitation="Heuristic only. Inspect visible pixels, metadata, prior revisions and attachments before release.",
    )
