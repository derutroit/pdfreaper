import base64
import os
import re
import subprocess
import unittest
from unittest.mock import patch

from pdfreaper.banner import HEX, LOGO, banner, cells


class BannerTests(unittest.TestCase):
    def test_startup(self):
        def run(*args):
            return subprocess.check_output(["pdfreaper", *args], text=True)

        home = run()
        self.assertIn(HEX, home)
        self.assertIn("pdfreaper --help", home)
        self.assertNotIn("\033", home)
        self.assertEqual(run("--logo").strip(), "PDFREAPER  " + HEX + "   by ketr0it")
        self.assertNotIn(HEX, run("--help"))
        self.assertTrue(run("--version").startswith("pdfreaper 2."))

    def test_text_layout(self):
        for width in [32, 57, 72, 79, 120]:
            text = cells(width, 16, False)
            self.assertLessEqual(max(map(len, text.splitlines())), width)
            self.assertIn(HEX, text)
            self.assertIn("by ketr0it", text)
            if width >= 79:
                self.assertIn("█", text)
                self.assertRegex(text, "[⠁-⣿]")
        for width in (56, 75, 76, 79, 120):
            rows = cells(width, 24, True).splitlines()
            self.assertLessEqual(len(rows), 10)
            self.assertLessEqual(
                max(len(re.sub(r"\x1b\[[0-9;]+m", "", r)) for r in rows), width
            )
            self.assertIn("\033[38;5;131m", "".join(rows))
            if width >= 76:
                self.assertTrue(all("\033" not in row[:18] for row in rows))

    def test_compact_artwork(self):
        from PIL import Image

        self.assertEqual(bytes.fromhex(HEX[1:-1]), b"PDFREAPER")
        with Image.open(LOGO) as image:
            self.assertEqual(image.size, (2400, 510))
            self.assertEqual(image.mode, "RGBA")
            mascot = image.crop((0, 0, 480, 510))
            self.assertTrue(
                all(r == g == b for r, g, b, a in mascot.get_flattened_data() if a)
            )
            self.assertTrue(
                any(r > g + 25 and a for r, g, b, a in image.get_flattened_data())
            )

    @patch("sys.stdout.isatty", return_value=True)
    def test_terminal_protocols(self, _):
        with patch.dict(
            os.environ,
            {"TERM": "xterm-kitty", "COLUMNS": "80", "LINES": "24"},
            clear=True,
        ):
            kitty = banner()
            parts = re.findall(r";([A-Za-z0-9+/=]+)\x1b", kitty)
            self.assertTrue(kitty.startswith("\033_Ga=T,f=100,c=79,"))
            self.assertLessEqual(max(map(len, parts)), 4096)
            self.assertEqual(base64.b64decode("".join(parts)), LOGO.read_bytes())
            os.environ.update(TERM="xterm-256color", TERM_PROGRAM="iTerm.app")
            iterm = banner()
            self.assertTrue(iterm.startswith("\033]1337;File=inline=1;"))
            self.assertEqual(
                base64.b64decode(iterm.rsplit(":", 1)[1][:-1]), LOGO.read_bytes()
            )
            os.environ["NO_COLOR"] = "1"
            self.assertNotIn("\033", banner())
