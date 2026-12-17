#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
args=()
case "${1:-}" in
  --audit) args+=(--extra audit) ;;
  "") ;;
  *) echo "usage: ./install.sh [--audit]" >&2; exit 2 ;;
esac
if [ "${PDFREAPER_SKIP_APT:-0}" != 1 ]; then
  admin=()
  if (( EUID != 0 )); then admin=(sudo); fi
  "${admin[@]}" apt-get update
  "${admin[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-venv tesseract-ocr=5.3.4-1build5 tesseract-ocr-eng=1:4.1.0-2 tesseract-ocr-spa=1:4.1.0-2 ghostscript fonts-dejavu-core
fi
python3 -c 'import sys; assert sys.version_info >= (3,12), "Python 3.12+ required"'
if ! command -v uv >/dev/null || [[ "$(uv --version)" != "uv 0.13.9"* ]]; then
  python3 -m venv .uv-bootstrap
  .uv-bootstrap/bin/python -m pip install --disable-pip-version-check uv==0.13.9
  export PATH="$PWD/.uv-bootstrap/bin:$PATH"
fi
UV_PYTHON_DOWNLOADS=never uv sync --locked --python python3 "${args[@]}"
.venv/bin/pdfreaper --version
.venv/bin/ocrmypdf --version
if [[ -f .venv/tessdata/spa.traineddata ]]; then export TESSDATA_PREFIX="${TESSDATA_PREFIX:-$PWD/.venv/tessdata}"; fi
for lang in eng spa; do tesseract --list-langs | grep -Fx "$lang"; done
if (( ${#args[@]} )); then .venv/bin/unredact scan --help >/dev/null; fi
echo 'Run: source .venv/bin/activate'
