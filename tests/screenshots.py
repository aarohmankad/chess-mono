"""Takes pictures of the font in Chromium, Firefox and WebKit, and checks that copying works.

python tests/screenshots.py

The pictures go in screenshots/, for you to look at. Needs `playwright install` first.
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FONT = (ROOT / "fonts" / "woff2" / "GeistChess.woff2").as_uri()
OUT = ROOT / "screenshots"

ITALIAN = "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
EVERY_PIECE = "kqbnrpkq/bnrpkqbn/8/1p1P1p1P/P1p1P1p1/8/KQBNRPKQ/BNRPKQBN"

PAGE = """<!DOCTYPE html><meta charset="utf-8">
<style>
  @font-face {{ font-family: "Geist Chess"; src: url("{font}"); }}
  @font-palette-values --dark {{ font-family: "Geist Chess"; base-palette: 1; }}
  body {{ margin: 24px; background: {page}; color: {ink}; }}
  .fen {{ font-family: "Geist Chess"; line-height: 5.2; white-space: nowrap; {palette} }}
  div {{ font-size: {size}px; }}
  textarea {{ font-size: 28px; width: 640px; height: 150px; background: none; color: inherit; }}
</style>
<div class="fen" id="fen">{italian}</div>
<div class="fen">{every_piece}</div>
<p class="fen" style="font-size: 28px">Before 8/8/8/8/8/8/8/8 after</p>
<textarea class="fen">{italian}</textarea>
"""

THEMES = {
    "light": {"page": "#ffffff", "ink": "#1c2430", "palette": ""},
    "dark": {"page": "#10151d", "ink": "#e9ecf1", "palette": "font-palette: --dark;"},
}


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool:  # one process per browser
        results = list(pool.map(check, ("chromium", "firefox", "webkit")))
    sys.exit(0 if all(results) else 1)


def check(name):
    with sync_playwright() as playwright:
        browser = getattr(playwright, name).launch()
        for theme, colours in THEMES.items():
            for size in (28, 80):
                page = browser.new_page(viewport={"width": 1100, "height": 700})
                show(page, size, colours, name)
                page.screenshot(path=OUT / f"{name}-{theme}-{size}.png", full_page=True)
                page.close()
        copied = copy_board(browser, name)
        passed = copied == ITALIAN
        print(f"{name:9} {browser.version:14} copy: {'ok' if passed else repr(copied)}")
        browser.close()
    return passed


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
