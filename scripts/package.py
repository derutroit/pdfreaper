"""Write a reproducible source ZIP. Only include the public project files."""

import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
paths = [
    Path(x)
    for x in (
        "README.md",
        "assets/pdfreaper-preview.png",
        "assets/pdfreaper.svg",
        "src/pdfreaper/pdfreaper-dark.png",
        "LICENSE",
        "install.sh",
        "pyproject.toml",
        "uv.lock",
        ".dockerignore",
        ".gitignore",
        "Dockerfile",
        "docker-compose.yml",
    )
]
for glob in ("src/pdfreaper/*.py", "docs/*.md", "scripts/*.py", "tests/*.py"):
    paths.extend(p.relative_to(root) for p in root.glob(glob))
for name in (
    "digital",
    "scanned",
    "mixed",
    "hybrid",
    "covered",
    "redacted",
    "hidden",
    "vector",
    "encoding",
    "encrypted",
    "signature-field",
):
    paths.append(Path("examples", name + ".pdf"))
for name in ("rules", "corrections", "palette", "verify"):
    paths.append(Path("examples", name + ".json"))
with ZipFile(sys.argv[1], "x") as archive:
    for path in sorted(paths):
        info = ZipInfo("pdfreaper/" + path.as_posix(), (2000, 1, 1, 0, 0, 0))
        info.external_attr = (0o100755 if path.name == "install.sh" else 0o100644) << 16
        archive.writestr(info, (root / path).read_bytes(), compress_type=ZIP_DEFLATED)
