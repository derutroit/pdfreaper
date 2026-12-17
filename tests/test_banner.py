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
        self.assertEqual(run("--logo").strip(), "PDFREAPER  " + HEX)
        self.assertNotIn(HEX, run("--help"))
        self.assertTrue(run("--version").startswith("pdfreaper 2."))

    def test_text_layout(self):
        for width in [32, 57, 72, 79, 120]:
            text = cells(width, 16, False)
            self.assertLessEqual(max(map(len, text.splitlines())), width)
            self.assertIn(HEX, text)
            if width >= 79:
                self.assertIn("█", text)
                self.assertRegex(text, "[⠁-⣿]")
        self.assertIn("\033[92m", cells(79, 16, True))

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
