"""Conservative edits to simple PDF text-showing operators."""

import math
import re

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, ByteStringObject, FloatObject, TextStringObject
from reportlab.pdfbase import pdfmetrics

from .files import digest, mark, read_json, validate


class Rules:
    def __init__(self, mapping, ignore_case=False):
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("expected nonempty JSON object")
        self.patterns = []
        seen = set()
        for key in sorted(mapping, key=lambda k: (-len(k), k)):
            value = mapping[key]
            if not key or not isinstance(value, str):
                raise ValueError("requires nonempty keys and string values")
            canonical = key.casefold() if ignore_case else key
            if canonical in seen:
                raise ValueError("ambiguous case-insensitive map")
            seen.add(canonical)
            self.patterns.append(
                (
                    re.compile(
                        "(?=" + re.escape(key) + ")", re.I if ignore_case else 0
                    ),
                    key,
                    value,
                )
            )

    def matches(self, text):
        occupied = bytearray(len(text))
        hits = []
        for pattern, key, value in self.patterns:
            for match in pattern.finditer(text):
                i = match.start()
                end = i + len(key)
                if not any(occupied[i:end]):
                    occupied[i:end] = b"\1" * len(key)
                    hits.append((i, end, key, value))
        return sorted(hits)


def encoded(text):
    raw = text.encode("cp1252")
    if not all(c.isprintable() for c in text):
        raise UnicodeError
    return ByteStringObject(raw)


def font_widths(info, font):
    """Map WinAnsi bytes to PDF advances in thousandths of an em."""
    if info.get("/Subtype") != "/Type1":
        return None, "unsupported_font_type"
    if (
        info.get("/Encoding") != "/WinAnsiEncoding"
        or "/ToUnicode" in info
        or font in ("Symbol", "ZapfDingbats")
    ):
        return None, "unsupported_encoding"

    if "/Widths" in info:
        first, last = info.get("/FirstChar"), info.get("/LastChar")
        values = info["/Widths"]
        if not (
            isinstance(first, int)
            and isinstance(last, int)
            and 0 <= first <= last <= 255
            and isinstance(values, ArrayObject)
            and len(values) == last - first + 1
        ):
            return None, "invalid_widths"
        widths = {}
        for code, entry in enumerate(values, first):
            advance = entry.get_object()
            if (
                not isinstance(advance, (int, float))
                or not math.isfinite(advance)
                or advance < 0
            ):
                return None, "invalid_widths"
            if advance > 0:
                widths[code] = float(advance)
    elif font in pdfmetrics.standardFonts and "/FontDescriptor" not in info:
        widths = {i: w for i, w in enumerate(pdfmetrics.getFont(font).widths) if w > 0}
    else:
        return None, "missing_widths"

    descriptor = info["/FontDescriptor"] if "/FontDescriptor" in info else {}
    if "/CharSet" in descriptor:
        names = set(re.findall(r"/([^/\s]+)", str(descriptor["/CharSet"])))
        vector = pdfmetrics.getEncoding("WinAnsiEncoding").vector
        widths = {code: w for code, w in widths.items() if vector[code] in names}
    elif re.match(r"^[A-Z]{6}\+", font):
        return None, "unverified_subset"
    return widths, None


def rewrite(obj, widths, rules, log, location):
    if isinstance(obj, TextStringObject):
        raw = obj.original_bytes
    elif isinstance(obj, ByteStringObject):
        raw = bytes(obj)
    else:
        return [obj]
    try:
        text = raw.decode("cp1252")
        encoded(text)
    except UnicodeError:
        log.append(dict(location, status="unsupported_encoding"))
        return [obj]
    parts = []
    pos = 0
    for i, end, key, value in rules.matches(text):
        event = dict(location, offset=i, rule=key, replacement=value)
        log.append(event)
        try:
            new = encoded(value)
        except UnicodeError:
            event["status"] = "unsupported_encoding"
            continue
        try:
            old_width = sum(widths[code] for code in raw[i:end])
            width = sum(widths[code] for code in new)
        except KeyError as exc:
            event.update(status="missing_glyph_metrics", code=exc.args[0])
            continue
        if width > old_width + 0.01:
            event.update(status="overflow", available=old_width, required=width)
            continue
        event["status"] = "replace"
        if pos < i:
            parts.append(encoded(text[pos:i]))
        parts.append(new)
        # TJ advances in thousandths of an em. Keep following glyph origins fixed.
        if width != old_width:
            parts.append(FloatObject(width - old_width))
        pos = end
    if not parts:
        return [obj]
    if pos < len(text):
        parts.append(encoded(text[pos:]))
    return parts


def edit_page(page, n, rules, log):
    content = page.get_contents()
    if content is None:
        return False
    fonts = (
        page.get("/Resources", {}).get_object().get("/Font", {})
        if "/Resources" in page
        else {}
    )
    if hasattr(fonts, "get_object"):
        fonts = fonts.get_object()
    state = {"/font": None, b"Tw": 0, b"Tc": 0, b"Tr": 0}
    metrics = {}
    stack = []
    changed = False
    for index, (args, op) in enumerate(content.operations):
        loc = {"page": n, "operator": index}
        if op == b"q":
            stack.append(state.copy())
        elif op == b"Q":
            state = stack.pop()
        elif op == b"Tf":
            state["/font"] = args[0]
        elif op in (b"Tw", b"Tc", b"Tr"):
            state[op] = args[0]
        elif op in (b"'", b'"', b"gs"):
            if op == b'"':
                state[b"Tw"], state[b"Tc"] = args[:2]
            if op == b"gs":
                state["/font"] = None
            log.append(dict(loc, status="unsupported_operator"))
        elif op == b"Do":
            resources = page["/Resources"]
            if resources["/XObject"][args[0]].get("/Subtype") == "/Form":
                log.append(dict(loc, status="unsupported_form"))
        elif op in (b"Tj", b"TJ"):
            ref = state["/font"]
            info = fonts[ref] if ref in fonts else {}
            font = str(info.get("/BaseFont", "")).lstrip("/")
            loc["font"] = font
            if ref not in metrics:
                metrics[ref] = font_widths(info, font)
            widths, reason = metrics[ref]
            if reason:
                log.append(dict(loc, status=reason))
                continue
            if any(state[k] for k in [b"Tw", b"Tc", b"Tr"]):
                log.append(dict(loc, status="unsupported_text_state"))
                continue
            pieces = args[0] if op == b"TJ" else args
            out = ArrayObject()
            start = len(log)
            for part, obj in enumerate(pieces):
                out.extend(rewrite(obj, widths, rules, log, dict(loc, part=part)))
            if any(x["status"] == "replace" for x in log[start:]):
                content.operations[index] = ([out], b"TJ")
                changed = True
    if changed:
        page.replace_contents(content)
    return changed


def replace(j, args):
    rules = Rules(read_json(args.map), args.ignore_case)
    dry = args.command == "preview" or args.dry_run
    writer = PdfWriter(clone_from=j.reader)
    events = []
    for n, page in enumerate(writer.pages, 1):
        edit_page(page, n, rules, events)
    count = sum(e["status"] == "replace" for e in events)
    j.report.update(
        events=events,
        matches=count,
        dry_run=dry,
        map_sha256=digest(args.map),
        review=len(events) - count,
        ignore_case=args.ignore_case,
    )
    if count and not dry:
        mark(writer, "replacement")
        path = j.tmp / "result.pdf"
        writer.write(path)
        validate(path, len(writer.pages))
        j.stage(path, j.stem + ".edited.pdf")
