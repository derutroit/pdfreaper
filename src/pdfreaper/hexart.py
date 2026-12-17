"""A deterministic mosaic of bytes and ASCII glyphs."""

import re
from html import escape

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from .files import digest, read_json, validate


def art(j, args):
    palette = read_json(args.palette)
    if (
        not isinstance(palette, list)
        or not palette
        or not all(
            isinstance(c, str) and re.fullmatch("#[a-fA-F0-9]{6}", c) for c in palette
        )
    ):
        raise ValueError("palette must be a JSON list of #RRGGBB strings")
    cols = args.columns
    if not 1 <= cols <= 64:
        raise ValueError("columns must be 1–64")
    if args.hex is not None:
        data = bytes.fromhex(args.hex)
    elif args.text is not None:
        data = args.text.encode("utf8")
    else:
        data = bytes(((x ^ y) * 17) % 256 for y in range(cols) for x in range(cols))
    if not data or len(data) > cols * 64:
        raise ValueError("expected 1–64 rows of bytes")
    size = 40
    width, height = cols * size, ((len(data) + cols - 1) // cols) * size
    ext = args.output.suffix.lower()
    target = j.tmp / ("art" + ext)
    if ext == ".png":
        image = Image.new("RGB", (width, height), "#101421")
        draw = ImageDraw.Draw(image)
        font = ImageFont.load_default(size=16)
    elif ext == ".pdf":
        c = Canvas(str(target), pagesize=(width, height), invariant=1)
        c.setTitle("pdfreaper | byte art")
        c.setFillColor(HexColor("#101421"))
        c.rect(0, 0, width, height, stroke=0, fill=1)
        c.setFont("Courier-Bold", 16)
    elif ext == ".svg":
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="monospace" font-size="16" text-anchor="middle"><rect width="100%" height="100%" fill="#101421"/>'
        ]
    else:
        raise ValueError("choose .svg, .png or .pdf")
    for i, b in enumerate(data):
        x, y = (i % cols) * size, (i // cols) * size
        color = palette[b % len(palette)]
        label = (chr(b) if 32 <= b < 127 else ".") if args.ascii else f"{b:02X}"
        r, g, blue = bytes.fromhex(color[1:])
        ink = "#101421" if 3 * r + 6 * g + blue > 1400 else "#FFFFFF"
        if ext == ".png":
            draw.rounded_rectangle((x + 1, y + 1, x + 38, y + 38), radius=6, fill=color)
            draw.text((x + 20, y + 20), label, font=font, fill=ink, anchor="mm")
        elif ext == ".pdf":
            c.setFillColor(HexColor(color))
            c.roundRect(x + 1, height - y - 39, 38, 38, 6, stroke=0, fill=1)
            c.setFillColor(HexColor(ink))
            c.drawCentredString(x + 20, height - y - 25, label)
        else:
            svg.append(
                f'<rect x="{x + 1}" y="{y + 1}" width="38" height="38" rx="6" fill="{color}"/><text x="{x + 20}" y="{y + 25}" fill="{ink}">{escape(label)}</text>'
            )
    if ext == ".png":
        image.save(target)
    elif ext == ".pdf":
        c.showPage()
        c.save()
        validate(target, 1)
    else:
        target.write_text("\n".join(svg + ["</svg>"]), encoding="utf8")
    j.report.update(
        palette_sha256=digest(args.palette),
        columns=cols,
        byte_count=len(data),
        ascii=args.ascii,
    )
    j.stage(target, destination=args.output)
