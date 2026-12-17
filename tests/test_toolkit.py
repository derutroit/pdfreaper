import json
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from pypdf import PdfReader

from pdfreaper.files import digest
from pdfreaper.replace import Rules

EX = Path(__file__).resolve().parents[1] / "examples"
RULES = EX / "rules.json"


class Matching(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(
            Rules({"ab": "x", "bcde": "y"}).matches("abcde"), [(1, 5, "bcde", "y")]
        )
        self.assertEqual(Rules({"aa": "b"}).matches("aaa"), [(0, 2, "aa", "b")])

    def test_bad_rules(self):
        for mapping in ({"A": "1", "a": "2"}, {"": "x"}, {}, {"foo": 23}):
            with self.assertRaises(ValueError):
                Rules(mapping, True)


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, fail=False):
        proc = subprocess.run(
            ["pdfreaper", *map(str, args)],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(proc.returncode, int(fail), proc.stderr + proc.stdout)
        if fail:
            return json.loads(proc.stderr.splitlines()[-1])
        results = []
        for line in proc.stdout.splitlines():
            result = json.loads(line)
            for file in [result["report"], *result["outputs"]]:
                self.assertEqual(digest(self.root / file["path"]), file["sha256"])
            results.append(
                json.loads((self.root / result["report"]["path"]).read_text())
            )
        return results[0] if len(results) == 1 else results

    def test_replace(self):
        source = EX / "digital.pdf"
        initial = digest(source)
        args = ("replace", source, "--map", RULES)
        r = self.call(*args)
        self.assertEqual(r["matches"], 3)
        path = self.root / r["outputs"][0]["path"]
        doc = PdfReader(path)
        self.assertIn("EDITED COPY", doc.metadata.title)
        text = doc.pages[0].extract_text()
        for term in ("Oak Bay", "Sky", "blue", "2026"):
            self.assertIn(term, text)
        self.assertNotIn("Sun", text)

        def last_x(file):
            with pdfium.PdfDocument(file) as pdf:
                page = pdf[0]
                tp = page.get_textpage()
                return tp.get_charbox(tp.count_chars() - 1)[0]

        self.assertAlmostEqual(last_x(path), last_x(source), delta=2)
        self.assertEqual(self.call(*args, fail=True)["type"], "FileExistsError")
        self.assertEqual(digest(path), r["outputs"][0]["sha256"])
        self.assertEqual(digest(source), initial)
        repeat = self.call(*args, "--workdir", "second")
        self.assertEqual(repeat["outputs"][0]["sha256"], digest(path))

    def test_preview(self):
        for cmd in ("preview", "replace"):
            r = self.call(
                cmd, EX / "digital.pdf", "--map", RULES, "--ignore-case", "--dry-run"
            )
            self.assertEqual(r["matches"], 4)
            self.assertFalse(r["outputs"])
        self.assertFalse((self.root / "output").exists())

    def test_overflow_encoding(self):
        (self.root / "r.json").write_text('{"Blue":"oversized text","2024":"漢"}')
        r = self.call("replace", EX / "digital.pdf", "--map", "r.json")
        self.assertEqual(
            {e["status"] for e in r["events"]}, {"overflow", "unsupported_encoding"}
        )
        self.assertFalse(r["outputs"])
        r = self.call("preview", EX / "encoding.pdf", "--map", RULES)
        self.assertTrue(r["review"])

    def test_batch(self):
        folder = self.root / "input"
        folder.mkdir()
        for name in ("digital", "hybrid"):
            shutil.copy(EX / (name + ".pdf"), folder)
        reports = self.call("batch", folder, "--map", RULES)
        self.assertEqual([r["matches"] for r in reports], [3, 3])
        self.assertEqual(len(list((self.root / "output").glob("*.pdf"))), 2)

    def test_guards(self):
        for name in ("signature-field", "encrypted"):
            for cmd in (("replace", "--map", RULES), ("ocr",)):
                error = self.call(cmd[0], EX / (name + ".pdf"), *cmd[1:], fail=True)
                self.assertIn("PDF", error["message"])
        self.assertFalse((self.root / "output").exists())
        self.assertEqual(list((self.root / "temp").iterdir()), [])

    def test_audit(self):
        for name, expected in [
            ("covered", "term_found"),
            ("hidden", "term_found"),
            ("redacted", "no_hits_in_checked_layers"),
        ]:
            path = EX / (name + ".pdf")
            before = digest(path)
            r = self.call("audit", path, "--verify", EX / "verify.json")
            self.assertEqual(r["verification"], expected)
            self.assertNotIn("ORCHID", json.dumps(r))
            self.assertEqual(digest(path), before)
            self.assertIn("/Author", r["metadata_fields"])
            if name == "hidden":
                self.assertIn("invisible_text", [f["kind"] for f in r["findings"]])
            if name == "covered":
                self.assertIn(
                    "possible_text_under_shape", [f["kind"] for f in r["findings"]]
                )

    @unittest.skipUnless(shutil.which("unredact"), "install --audit")
    def test_optional(self):
        r = self.call("audit", EX / "covered.pdf", "--unredact")
        self.assertGreater(r["unredact"]["counts"]["critical"], 0)
        self.assertNotIn("ORCHID", json.dumps(r))

    def test_art(self):
        for ext in ("svg", "png", "pdf"):
            name = "art." + ext
            args = ("hexart", "--palette", EX / "palette.json", "--output", name)
            self.call(*args, "--ascii", "--text", "<&>")
            self.assertEqual(self.call(*args, fail=True)["type"], "FileExistsError")
        self.assertIn("<", list(ET.parse(self.root / "art.svg").getroot().itertext()))
        with Image.open(self.root / "art.png") as img:
            self.assertEqual(img.size, (640, 40))
            img.verify()
        self.assertEqual(len(PdfReader(self.root / "art.pdf").pages), 1)
        self.call(
            "hexart",
            "--palette",
            EX / "palette.json",
            "--output",
            "grid.svg",
            "--hex",
            "41 42",
        )
        self.assertIn(">41<", (self.root / "grid.svg").read_text())
        r = self.call(
            "hexart", "--palette", EX / "palette.json", "--output", "default.svg"
        )
        self.assertEqual(r["byte_count"], 256)

    def test_classify(self):
        from pdfreaper.ocr import classify

        for name, kind in [
            ("vector", "blank_or_vector"),
            ("digital", "digital"),
            ("hybrid", "hybrid"),
            ("scanned", "scanned"),
        ]:
            with pdfium.PdfDocument(EX / (name + ".pdf")) as doc:
                self.assertEqual(classify(doc[0]), kind)

    def test_bilingual(self):
        for name in ("mixed", "hybrid"):
            r = self.call(
                "ocr",
                EX / (name + ".pdf"),
                "--lang",
                "eng+spa",
                "--dpi",
                200,
                "--confidence",
                100,
                "--boxes",
            )
            self.assertEqual(r["document_type"], "hybrid")
            self.assertTrue(r["review_pages"])
            self.assertTrue((self.root / r["outputs"][0]["path"]).is_file())
            doc = PdfReader(self.root / r["outputs"][-1]["path"])
            self.assertIn("Blue Lake", doc.pages[0].extract_text())
            self.assertIn("HELLO", doc.pages[-1].extract_text())
            self.assertIn("EDITED COPY", doc.metadata.title)

    def test_spanish(self):
        args = ("ocr", EX / "scanned.pdf", "--lang", "spa", "--dpi", 200)
        r = self.call(*args)
        doc = PdfReader(self.root / r["outputs"][0]["path"])
        self.assertIn("España", doc.pages[0].extract_text())
        repeat = self.call(*args, "--workdir", "repeat")
        self.assertEqual(r["outputs"][0]["sha256"], repeat["outputs"][0]["sha256"])

    def test_corrections(self):
        for threshold in (10, 100):
            r = self.call(
                "ocr",
                EX / "scanned.pdf",
                "--corrections",
                EX / "corrections.json",
                "--dpi",
                200,
                "--confidence",
                threshold,
                "--workdir",
                threshold,
            )
            text = (
                PdfReader(self.root / r["outputs"][0]["path"]).pages[0].extract_text()
            )
            self.assertIn("HOLA" if threshold == 10 else "HELLO", text)
