"""Builds both fonts into fonts/ttf and fonts/woff2.

python source/build.py
"""

from pathlib import Path

import chess
import pgn

ROOT = Path(__file__).resolve().parent.parent


def main():
    for font in (chess.build(), pgn.build()):
        ttf, woff2 = font.save(ROOT / "fonts")
        sizes = f"ttf {size(ttf)}   woff2 {size(woff2)}"
        print(f"{font.family}   {len(font.glyph_order)} glyphs   {sizes}")


def size(path):
    return f"{path.stat().st_size / 1024:.1f} KB"


if __name__ == "__main__":
    main()
