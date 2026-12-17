"""Build the small, synthetic demonstration corpus once."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def make(directory):
    image = Image.new("RGB", (1600, 600), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("DejaVuSans.ttf", 92)
    draw.text((90, 110), "HELLO WORLD 2024", font=font, fill="black")
    draw.text((90, 310), "Buenos días España", font=font, fill="black")
    for name in (
        "digital",
        "scanned",
        "hybrid",
        "mixed",
        "covered",
        "redacted",
        "hidden",
        "encoding",
        "vector",
    ):
        with (directory / f"{name}.pdf").open("xb") as stream:
            c = Canvas(stream, pagesize=(480, 300), invariant=1)
            c.setAuthor("Synthetic Example")
            if name in ("digital", "hybrid", "mixed"):
                c.setFont("Courier", 20)
                c.drawString(35, 250, "Blue Lake / Blue / blue / 2024")
            if name == "mixed":
                c.showPage()
            if name in ("scanned", "hybrid", "mixed"):
                c.drawImage(ImageReader(image), 0, 30, width=480, height=180)
            if name in ("covered", "redacted", "hidden"):
                c.drawString(36, 230, "Sample")
                if name != "redacted":
                    run = c.beginText(36, 150)
                    run.setTextRenderMode(3 if name == "hidden" else 0)
                    run.textOut("ORCHID-741")
                    c.drawText(run)
                if name != "hidden":
                    c.rect(32, 145, 100, 22, stroke=0, fill=1)
            if name == "encoding":
                c.setFont("Symbol", 20)
                c.drawString(50, 120, "αβγ")
            if name == "vector":
                c.circle(50, 50, 20)
            c.showPage()
            c.save()
    for name in ("encrypted", "signature-field"):
        writer = PdfWriter(clone_from=directory / "digital.pdf")
        if name == "encrypted":
            writer.encrypt("fixture-only")
        else:
            field = DictionaryObject({NameObject("/FT"): NameObject("/Sig")})
            writer.root_object[NameObject("/AcroForm")] = DictionaryObject(
                {NameObject("/Fields"): ArrayObject([writer._add_object(field)])}
            )
        with (directory / f"{name}.pdf").open("xb") as stream:
            writer.write(stream)


if __name__ == "__main__":
    make(Path("examples"))
