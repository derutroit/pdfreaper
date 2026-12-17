import argparse
import json
import os
import sys
from pathlib import Path

from .audit import audit
from .banner import banner
from .files import job
from .hexart import art
from .ocr import ocr
from .replace import replace


class ShowLogo(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        print(banner())
        parser.exit()


def parser():
    p = argparse.ArgumentParser(
        prog="pdfreaper",
        description="Local PDF processing. Existing files are never replaced.",
    )
    p.add_argument("--version", action="version", version="pdfreaper 2.0.5")
    p.add_argument(
        "--logo", action=ShowLogo, nargs=0, help="Display the PDFREAPER logo and exit"
    )
    sub = p.add_subparsers(dest="command", required=True)
    for cmd, desc in {
        "replace": "Edit supported Type 1 text runs",
        "preview": "Plan edits without writing a PDF",
        "batch": "Process PDFs in one directory",
        "ocr": "Recognize and review pages",
        "audit": "Check an authorized PDF without editing it",
        "hexart": "Draw byte mosaics",
    }.items():
        s = sub.add_parser(cmd, help=desc)
        s.add_argument(
            "--workdir",
            type=Path,
            default=Path("."),
            help="parent of output, reports and temp",
        )
        if cmd != "hexart":
            s.add_argument("input", type=Path)
        if cmd in ("replace", "batch", "preview"):
            s.add_argument("--map", type=Path, required=True)
            s.add_argument("--ignore-case", action="store_true")
            s.add_argument("--dry-run", action="store_true")
        if cmd == "ocr":
            s.add_argument(
                "--lang", default="eng", choices=["eng", "spa", "eng+spa", "spa+eng"]
            )
            s.add_argument("--dpi", type=int, default=300)
            s.add_argument("--confidence", type=float, default=85)
            s.add_argument("--boxes", action="store_true")
            s.add_argument(
                "--corrections",
                type=Path,
                help="whole-word map for a flattened, edited copy",
            )
        if cmd == "audit":
            s.add_argument(
                "--unredact",
                action="store_true",
                help="run optional local unredact scan",
            )
            s.add_argument("--verify", type=Path, help="JSON list of terms to check")
        if cmd == "hexart":
            s.add_argument("--palette", type=Path, required=True)
            s.add_argument("--output", type=Path, required=True)
            g = s.add_mutually_exclusive_group()
            g.add_argument("--hex", help="hexadecimal byte sequence")
            g.add_argument("--text", help="UTF-8 message")
            s.add_argument("--ascii", action="store_true")
            s.add_argument("--columns", type=int, default=16)
    return p


def error(exc, source):
    print(
        json.dumps(
            {
                "level": "error",
                "source": str(source),
                "type": type(exc).__name__,
                "message": str(exc),
            }
        ),
        file=sys.stderr,
    )
    return 1


def main():
    os.umask(0o077)
    if len(sys.argv) == 1:
        print(banner())
        print(
            "\npdfreaper 2.0.5  |  Offline PDF toolkit"
            if sys.stdout.isatty()
            else "\npdfreaper 2.0.5"
        )
        print("  preview   replace   batch   ocr   audit   hexart")
        print("\nRun pdfreaper --help or pdfreaper <command> --help.")
        return 0
    args = parser().parse_args()
    cmd = args.command
    if cmd == "batch":
        try:
            sources = sorted(
                f
                for f in args.input.iterdir()
                if f.is_file() and f.suffix.lower() == ".pdf"
            )
            if not sources:
                raise ValueError("no PDFs in directory")
        except Exception as exc:
            return error(exc, args.input)
    else:
        sources = [getattr(args, "input", None)]
    status = 0
    for source in sources:
        try:
            with job(args, source) as j:
                {"ocr": ocr, "audit": audit, "hexart": art}.get(cmd, replace)(j, args)
                result = j.finish()
                for key in (
                    "verification",
                    "review",
                    "matches",
                    "review_pages",
                    "document_type",
                    "dry_run",
                ):
                    if key in j.report:
                        result[key] = j.report[key]
                print(json.dumps(result, sort_keys=True))
        except Exception as exc:
            status = error(exc, source)
    return status
