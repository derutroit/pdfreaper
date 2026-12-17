"""Render the bundled logo on graphical or character-cell terminals."""

import base64
import os
import shutil
import sys
from pathlib import Path

from PIL import Image

LOGO = Path(__file__).with_name("pdfreaper-dark.png")
HEX = "[ " + b"PDFREAPER".hex(" ") + " ]"
# Five columns per letter, one bit per pixel in each row.
GLYPHS = {
    "P": (30, 17, 30, 16, 16),
    "D": (30, 17, 17, 17, 30),
    "F": (31, 16, 30, 16, 16),
    "R": (30, 17, 30, 18, 17),
    "E": (31, 16, 30, 16, 31),
    "A": (14, 17, 31, 17, 17),
}


def mascot(cols, rows):
    # Sample the line art to a 2x4 dot grid per Unicode braille cell.
    with Image.open(LOGO) as logo:
        alpha = logo.getchannel("A").crop((0, 0, 617, 724))
        dots = alpha.resize((2 * cols, 4 * rows), Image.Resampling.BOX)
    bits = ((1, 8), (2, 16), (4, 32), (64, 128))
    for y in range(0, dots.height, 4):
        line = ""
        for x in range(0, dots.width, 2):
            mask = sum(
                bit
                for dy, pair in enumerate(bits)
                for dx, bit in enumerate(pair)
                if dots.getpixel((x + dx, y + dy)) >= 36
            )
            line += chr(0x2800 + mask) if mask else " "
        yield line


def cells(width, height, color):
    def green(s):
        return f"\033[92m{s}\033[0m" if color else s

    if width < 57 or height < 8:
        return "PDFREAPER" + ("\n" + green(HEX) if width >= len(HEX) else "")
    cols = min(34, width - 57, int(height * 1.75))
    rows = round(cols * 0.57)
    if cols < 16:
        cols, rows = 0, 8
    left = list(mascot(cols, rows)) if cols else [""] * rows
    top = (rows - 8) // 2
    for i in range(5):
        row = " ".join(f"{GLYPHS[ch][i]:05b}" for ch in "PDFREAPER")
        word = row.replace("0", " ").replace("1", "█")
        left[top + i] += "  " + word + (green(" █") if i >= 2 else "")
    left[top + 6] += "  " + green(HEX.center(53))
    return "\n".join(line.rstrip() for line in left).rstrip()


def graphics(protocol, cols):
    data = base64.b64encode(LOGO.read_bytes()).decode("ascii")
    if protocol == "iterm":
        return f"\033]1337;File=inline=1;width={cols};preserveAspectRatio=1:{data}\a"
    # Kitty graphics protocol. Carry image data through the terminal, including SSH.
    chunks = []
    for i in range(0, len(data), 4096):
        head = f"a=T,f=100,c={cols},q=2," if i == 0 else ""
        more = int(i + 4096 < len(data))
        chunks.append(f"\033_G{head}m={more};{data[i : i + 4096]}\033\\")
    return "".join(chunks)


def banner():
    size = shutil.get_terminal_size()
    width = size.columns - 1
    height = size.lines - 8
    term = os.getenv("TERM", "")
    interactive = sys.stdout.isatty() and term != "dumb"
    color = interactive and not os.getenv("NO_COLOR")
    if color and not (
        os.getenv("TMUX") or os.getenv("STY") or term.startswith(("screen", "tmux"))
    ):
        cols = min(width, height * 6, 120)
        if cols >= 38:
            if term == "xterm-kitty" or os.getenv("KITTY_WINDOW_ID"):
                return graphics("kitty", cols)
            if os.getenv("TERM_PROGRAM") == "iTerm.app":
                return graphics("iterm", cols)
    if not interactive or sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        return "PDFREAPER  " + HEX
    return cells(width, height, color)
