"""Input snapshots, edit guards and exclusive publication."""

import hashlib
import json
import os
import shutil
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_json(path):
    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("duplicate JSON key")
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def publish(src, dest):
    """Hard-link a complete file on the target volume, never replace a name."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent) as f:
        with src.open("rb") as stream:
            shutil.copyfileobj(stream, f)
        f.flush()
        os.link(f.name, dest)
    return {"path": str(dest), "sha256": digest(dest)}


def validate(path, count):
    with pdfium.PdfDocument(path) as doc:
        if len(doc) != count:
            raise ValueError("output page count changed")
        for page in doc:
            with closing(
                page.render(scale=min(1, 1200 / max(page.get_size())))
            ) as bitmap:
                bitmap.to_pil().load()
            page.close()


def protected(reader):
    # Also walk form children and annotations for indirect and inherited fields.
    pending = [reader.root_object]
    visited = set()
    while pending:
        obj = pending.pop()
        if isinstance(obj, IndirectObject):
            if obj in visited:
                continue
            visited.add(obj)
            obj = obj.get_object()
        if isinstance(obj, DictionaryObject):
            if (
                obj.get("/Type") in ("/Sig", "/DocTimeStamp")
                or obj.get("/FT") == "/Sig"
                or any(k in obj for k in ("/Perms", "/ByteRange", "/SigFlags"))
            ):
                return True
            pending.extend(obj.values())
        elif isinstance(obj, ArrayObject):
            pending.extend(obj)
    return False


def mark(writer, action):
    writer.add_metadata(
        {"/Title": f"EDITED COPY - pdfreaper {action}", "/Producer": "pdfreaper 2.0.2"}
    )


class Job:
    def __init__(self, root, tmp, action, stem):
        self.root = root
        self.tmp = tmp
        self.action = action
        self.stem = stem
        self.report = {"action": action, "outputs": []}
        self.pending = []

    def stage(self, path, name=None, *, destination=None):
        dest = destination if destination is not None else self.root / "output" / name
        self.pending.append((path, dest))

    def finish(self):
        suffix = self.action
        if self.report.get("dry_run") and self.action != "preview":
            suffix += ".dry-run"
        report_path = self.root / "reports" / f"{self.stem}.{suffix}.json"
        for dest in [report_path, *(p for _, p in self.pending)]:
            if os.path.lexists(dest):
                raise FileExistsError(f"refusing to overwrite {dest}")
        for path, dest in self.pending:
            self.report["outputs"].append(publish(path, dest))
        report = self.tmp / "report.json"
        report.write_text(
            json.dumps(self.report, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )
        return {
            "report": publish(report, report_path),
            "outputs": self.report["outputs"],
        }


@contextmanager
def job(args, source=None):
    root = args.workdir
    temp = root / "temp"
    temp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as tmp:
        j = Job(
            root, Path(tmp), args.command, source.stem if source else args.output.name
        )
        if source is None:
            yield j
            return
        if not source.is_file():
            raise ValueError(f"expected a file: {source}")
        j.path = j.tmp / "source.pdf"
        shutil.copyfile(source, j.path)
        j.report["input"] = {"path": str(source), "sha256": digest(j.path)}
        with j.path.open("rb") as stream:
            j.reader = PdfReader(stream)
            if j.reader.is_encrypted:
                raise ValueError("encrypted PDF: no decryption attempted")
            if not len(j.reader.pages):
                raise ValueError("empty PDF")
            guarded = protected(j.reader)
            j.report.update(pages=len(j.reader.pages), protected=guarded)
            if guarded and args.command not in ("audit", "preview"):
                raise ValueError("signed or protected PDF: refusing edits")
            yield j
