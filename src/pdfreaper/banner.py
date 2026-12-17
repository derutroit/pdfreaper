"""Render the bundled logo on graphical or character-cell terminals."""

import base64
import os
import shutil
import sys
from pathlib import Path


LOGO = Path(__file__).with_name("pdfreaper-dark.png")
CREDIT = "by ketr0it"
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


# Fixed ten-row rendition of the jester. Keep the mascot independent of
# font metrics, terminal width and the graphical banner's pixel dimensions.
JESTER = (
    "           ⠠⠤⢀⣤⣤⡀",
    " ⣀⣀⣀⣀⣀⣀⣀⠤⢒⠶⠚⢪⣿⢯⣿⣧⡤",
    "  ⠈⠉⢒⣢⠄ ⣰⠗⠒⢒⣾⡯⣽⡟ ⠃",
    " ⢀⣠⡪⠥⠤⡄ ⣿⡄⣀⣸⡿⣷⡿",
    " ⠚⠁   ⣇ ⠈⠛⢟⣹⣿⢿⣇",
    "      ⡇⠳⣦⡤⣮⠟⣯⠘⠉",
    "      ⡇ ⢰⣇⠈⠓⢦⡀",
    "      ⢸ ⢸⠃⠙⣤⣜⡇",
    "    ⣀⣠⣯⡀⢺ ⠴⣿⠆",
    "    ⠈⠟⠑⠿⠇",
)


def cells(width, height, color):
    def tint(text, shade=217):
        if not color:
            return text
        return f"\033[38;5;{shade}m{text}\033[0m"

    if width < 56 or height < 8:
        return "PDFREAPER  " + CREDIT + ("\n" + tint(HEX) if width >= len(HEX) else "")

    show_jester = width >= 76 and height >= 10
    lines = [s.ljust(18) + "  " for s in JESTER] if show_jester else [""] * 8
    top = 1 if show_jester else 0
    for i in range(5):
        # A thin shadow in the gap keeps the nine letters visually separate.
        pixels = "".join(f"{GLYPHS[ch][i]:05b}0" for ch in "PDFREAPER")
        row = pixels.replace("10", "1>" if color else "10")
        word = row.replace("1", "█").replace("0", " ").replace(">", tint("▎", 131))
        lines[top + i] += word + (tint(" █") if i >= 3 else "")
    if color:
        base = "".join(f"{GLYPHS[ch][-1]:05b}0" for ch in "PDFREAPER")
        lines[top + 5] += tint(base.replace("1", "▔").replace("0", " "), 131)
    lines[top + 6] += "     " + tint(HEX) + "   " + CREDIT
    return "\n".join(line.rstrip() for line in lines).rstrip()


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
        cols = min(width, height * 9, 80)
        if cols >= 38:
            if term == "xterm-kitty" or os.getenv("KITTY_WINDOW_ID"):
                return graphics("kitty", cols)
            if os.getenv("TERM_PROGRAM") == "iTerm.app":
                return graphics("iterm", cols)
    if not interactive or sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        return f"PDFREAPER  {HEX}   {CREDIT}"
    return cells(width, height, color)
