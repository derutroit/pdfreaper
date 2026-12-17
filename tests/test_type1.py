"""Synthetic PDF font dictionaries. No proprietary font programs are included."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    TextStringObject,
)
from pypdf.generic import (
    NameObject as Name,
)
from pypdf.generic import (
    NumberObject as Num,
)

from pdfreaper.replace import font_widths

STYLES = (
    "RomanCondensed",
    "Roman",
    "Bold",
    "BoldCondensed",
    "Italic",
    "ItalicCondensed",
    "Demi",
)


def custom_pdf(path):
    doc = PdfWriter()
    for i, style in enumerate(STYLES):
        page = doc.add_blank_page(width=360, height=120)
        name = Name("/NewsGothicBT-" + style)
        desc = DictionaryObject(
            {
                Name("/Type"): Name("/FontDescriptor"),
                Name("/FontName"): name,
                Name("/Flags"): Num(32),
                Name("/FontBBox"): ArrayObject(map(Num, [-100, -250, 1000, 900])),
                Name("/Ascent"): Num(800),
                Name("/Descent"): Num(-200),
                Name("/CapHeight"): Num(700),
                Name("/ItalicAngle"): Num(0),
                Name("/StemV"): Num(80),
            }
        )
        widths = ArrayObject([Num(500)] * 95)
        widths[ord("W") - 32] = Num(900 + i)
        widths[ord("i") - 32] = Num(200)
        widths[ord("z") - 32] = Num(0)
        font = DictionaryObject(
            {
                Name("/Type"): Name("/Font"),
                Name("/Subtype"): Name("/Type1"),
                Name("/BaseFont"): name,
                Name("/Encoding"): Name("/WinAnsiEncoding"),
                Name("/FirstChar"): Num(32),
                Name("/LastChar"): Num(126),
                Name("/Widths"): doc._add_object(widths),
                Name("/FontDescriptor"): doc._add_object(desc),
            }
        )
        page[Name("/Resources")] = DictionaryObject(
            {Name("/Font"): DictionaryObject({Name("/F1"): doc._add_object(font)})}
        )
        stream = DecodedStreamObject()
        show = b"(WW WW END) Tj" if i % 2 == 0 else b"[(WW) -100 ( WW END)] TJ"
        stream.set_data(b"BT /F1 16 Tf 30 60 Td " + show + b" ET")
        page[Name("/Contents")] = doc._add_object(stream)
    with path.open("xb") as f:
        doc.write(f)


def marker_positions(path):
    positions = []
    with pdfium.PdfDocument(path) as doc:
        for page in doc:
            text = page.get_textpage()
            positions.append(text.get_charbox(text.count_chars() - 1)[0])
            text.close()
            page.close()
    return positions


class CustomType1(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "type1.pdf"
        custom_pdf(self.path)

    def run_map(self, command, rules):
        (self.folder / "rules.json").write_text(json.dumps(rules))
        proc = subprocess.run(
            ["pdfreaper", command, "type1.pdf", "--map", "rules.json"],
            cwd=self.folder,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(
            (self.folder / json.loads(proc.stdout)["report"]["path"]).read_text()
        )

    def test_custom_widths(self):
        rules = {"WW": "iii"}
        preview = self.run_map("preview", rules)
        report = self.run_map("replace", rules)
        self.assertEqual(preview["events"], report["events"])
        self.assertEqual(report["matches"], 14)
        self.assertEqual(report["review"], 0)
        result = self.folder / report["outputs"][0]["path"]
        for i, page in enumerate(PdfReader(result).pages):
            self.assertEqual(page.extract_text().count("iii"), 2)
            self.assertEqual(
                page["/Resources"]["/Font"]["/F1"]["/BaseFont"],
                "/NewsGothicBT-" + STYLES[i],
            )
            numbers = [
                item
                for args, op in page.get_contents().operations
                if op == b"TJ"
                for item in args[0]
                if isinstance(item, (int, float))
            ]
            self.assertEqual(numbers.count(-1200 - 2 * i), 2)
        for old, new in zip(
            marker_positions(self.path), marker_positions(result), strict=True
        ):
            self.assertAlmostEqual(old, new, delta=0.1)

    def test_missing_width_and_overflow(self):
        report = self.run_map("replace", {"WW": "z", "END": "WW"})
        self.assertEqual(report["outputs"], [])
        self.assertEqual(report["review"], 21)
        self.assertEqual(
            {e["status"] for e in report["events"]},
            {"missing_glyph_metrics", "overflow"},
        )

    def test_descriptor_and_invalid_tables(self):
        font = PdfReader(self.path).pages[0]["/Resources"]["/Font"]["/F1"]
        self.assertEqual(font_widths(font, "ABCDEF+Example")[1], "unverified_subset")
        font["/FontDescriptor"][Name("/CharSet")] = TextStringObject("/W/i")
        self.assertEqual(font_widths(font, "Example")[0], {87: 900, 105: 200})
        font[Name("/LastChar")] = Num(125)
        self.assertEqual(font_widths(font, "Example")[1], "invalid_widths")
        del font["/Widths"]
        self.assertEqual(font_widths(font, "Example")[1], "missing_widths")
        font[Name("/Encoding")] = Name("/MacRomanEncoding")
        self.assertEqual(font_widths(font, "Example")[1], "unsupported_encoding")
