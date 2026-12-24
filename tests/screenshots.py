"""Takes pictures of the font in real browsers, and checks the pieces show and copying works.

python tests/screenshots.py

Chromium runs twice, because it draws text differently with the GPU, which is what people have.
The pictures go in screenshots/, for you to look at. Needs `playwright install` first.
"""

import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FONT = (ROOT / "fonts" / "woff2" / "ChessMonoFEN.woff2").as_uri()
OUT = ROOT / "screenshots"

ITALIAN = "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
RANKS = ITALIAN.split()[0].split("/")
EVERY_PIECE = "kqbnrpkq/bnrpkqbn/8/1p1P1p1P/P1p1P1p1/8/KQBNRPKQ/BNRPKQBN"

PAGE = """<!DOCTYPE html><meta charset="utf-8">
<style>
  @font-face {{ font-family: "Chess Mono FEN"; src: url("{font}"); }}
  @font-palette-values --dark {{ font-family: "Chess Mono FEN"; base-palette: 1; }}
  body {{ margin: 24px; background: {page}; color: {ink}; }}
  .fen {{ font-family: "Chess Mono FEN"; line-height: 5.2; white-space: nowrap; {palette} }}
  div {{ font-size: {size}px; }}
  textarea {{ font-size: 28px; width: 640px; height: 150px; background: none; color: inherit; }}
</style>
<div class="fen" id="fen">{italian}</div>
<div class="fen">{every_piece}</div>
<p class="fen" style="font-size: 28px">Before 8/8/8/8/8/8/8/8 after</p>
<textarea class="fen">{italian}</textarea>
"""

GPU = ["--enable-gpu-rasterization", "--ignore-gpu-blocklist", "--use-angle=metal"]
BROWSERS = {  # name: which browser, how to start it, and pixels per CSS pixel
    "chromium": ("chromium", {}, 1),
    "chromium-gpu": ("chromium", {"channel": "chromium", "args": GPU}, 2),
    "firefox": ("firefox", {}, 2),
    "webkit": ("webkit", {}, 2),
}
SIZES = (28, 80, 160)  # big text matters, as browsers draw large glyphs in another way

THEMES = {
    "light": {"page": "#ffffff", "ink": "#1c2430", "palette": ""},
    "dark": {"page": "#10151d", "ink": "#e9ecf1", "palette": "font-palette: --dark;"},
}


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool:  # one process per browser
        results = list(pool.map(check, BROWSERS))
    sys.exit(0 if all(results) else 1)


def check(name):
    kind, options, scale = BROWSERS[name]
    problems = []
    with sync_playwright() as playwright:
        browser = getattr(playwright, kind).launch(**options)
        for theme, colours in THEMES.items():
            for size in SIZES:
                page = browser.new_page(
                    viewport={"width": 1100, "height": 700}, device_scale_factor=scale
                )
                show(page, size, colours, name)
                file = OUT / f"{name}-{theme}-{size}.png"
                page.screenshot(path=file, full_page=True)
                box = page.locator("#fen").bounding_box()
                wrong = wrong_squares(file, box, size, scale)
                if wrong:
                    problems.append(f"{theme} at {size}px is wrong on {len(wrong)} squares")
                page.close()
        copied = copy_board(browser, name)
        if copied != ITALIAN:
            problems.append(f"copying gives {copied!r}")
        print(f"{name:13} {browser.version:14} {'; '.join(problems) or 'ok'}")
        browser.close()
    return not problems


def wrong_squares(file, box, size, scale, ranks=RANKS):
    """Squares that look empty and shouldn't, or the other way round.

    Pieces are the only thing with near-white or near-black in the middle of a square.
    """
    picture = Image.open(file).convert("L")
    square = 0.6 * size * scale
    left = box["x"] * scale
    top = (box["y"] + box["height"] / 2) * scale - 4 * square
    rows = [re.sub(r"\d", lambda gap: " " * int(gap[0]), row) for row in ranks]
    wrong = []
    for rank, row in enumerate(rows):
        for file_, piece in enumerate(row):
            x, y = left + file_ * square, top + rank * square
            edges = (x + square / 4, y + square / 4, x + square * 3 / 4, y + square * 3 / 4)
            middle = picture.crop([round(edge) for edge in edges])
            found = piece_colour(list(middle.getdata()))
            expected = " " if piece == " " else "white" if piece.isupper() else "black"
            if found != expected:
                wrong.append((rank, file_, expected, found))
    return wrong


def piece_colour(shades):
    """Which colour fills most of these pixels, or a space if neither does."""
    white = sum(shade > 245 for shade in shades) / len(shades)
    black = sum(shade < 60 for shade in shades) / len(shades)
    if max(white, black) < 0.15:
        return " "
    return "white" if white > black else "black"


def show(page, size, colours, name):
    html = PAGE.format(
        font=FONT, size=size, italian=ITALIAN, every_piece=EVERY_PIECE, **colours
    )
    file = OUT / f"{name}.html"  # a page has to be a file itself to load a font from one
    file.write_text(html)
    page.goto(file.as_uri())
    page.evaluate("document.fonts.ready")
    file.unlink()


def copy_board(browser, name):
    """Select the drawn board, copy it, and paste it into an empty box."""
    page = browser.new_page()
    show(page, 28, THEMES["light"], name)
    page.evaluate("getSelection().selectAllChildren(document.getElementById('fen'))")
    page.keyboard.press("ControlOrMeta+c")
    page.locator("textarea").fill("")
    page.locator("textarea").focus()
    page.keyboard.press("ControlOrMeta+v")
    return page.locator("textarea").input_value()


if __name__ == "__main__":
    main()
