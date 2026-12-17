"""Linux wall time and peak RSS for a fresh CLI run, including interpreter startup."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

examples = Path(__file__).resolve().parents[1] / "examples"
for command, source, options in [
    ("replace", "digital", ["--map", examples / "rules.json"]),
    ("audit", "covered", ["--verify", examples / "verify.json"]),
    ("ocr", "scanned", ["--lang", "eng+spa", "--dpi", "200"]),
]:
    with tempfile.TemporaryDirectory() as work:
        start = time.perf_counter()
        proc = subprocess.Popen(
            ["pdfreaper", command, examples / (source + ".pdf"), *options],
            stdout=subprocess.DEVNULL,
            cwd=work,
        )
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        if proc.returncode:
            raise SystemExit(proc.returncode)
        elapsed = time.perf_counter() - start
        print(
            json.dumps(
                dict(
                    command=command,
                    fixture=source,
                    seconds=round(elapsed, 3),
                    pages_per_second=round(1 / elapsed, 2),
                    max_rss_mib=round(usage.ru_maxrss / 1024, 1),
                )
            )
        )
