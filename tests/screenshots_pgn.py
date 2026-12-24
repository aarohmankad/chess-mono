"""Checks the PGN font in real browsers: the right pieces show, copying works, and it's quick.

python tests/screenshots_pgn.py

This matters most for WebKit. On a Mac it uses Apple's own text engine, so test_pgn.py says
nothing about it. The pictures go in screenshots/, for you to look at.
"""

import random
import sys
from concurrent.futures import ProcessPoolExecutor

from playwright.sync_api import sync_playwright
from screenshots import BROWSERS, OUT, ROOT, THEMES, wrong_squares
from test_pgn import FAMOUS, KASPAROV_TOPALOV, moves_of, played, random_game, san_text

FONT = (ROOT / "fonts" / "woff2" / "GeistChessPGN.woff2").as_uri()
COMMENTED = "1. e4 {best  by test} e5 (1... c5 2. Nf3 {(open)}) 2. Nf3 $1 Nc6 3. Bb5!? a6 "
UNFINISHED = "1. e4 e5 2. Nf3 Nc6 3. Ba"
TIGHT_GAMES = 40
LENGTHS = (20, 80, 200, 400)  # plies, for timing

PAGE = """<!DOCTYPE html><meta charset="utf-8">
<style>
  @font-face {{ font-family: "Geist Chess PGN"; src: url("{font}"); }}
  @font-palette-values --dark {{ font-family: "Geist Chess PGN"; base-palette: 1; }}
  body {{ margin: 24px; background: {page}; color: {ink}; }}
  .pgn {{ font-family: "Geist Chess PGN"; line-height: 5.2; white-space: nowrap; {palette} }}
  div {{ font-size: {size}px; overflow: hidden; }}
  textarea {{ font-size: 28px; width: 640px; height: 170px; background: none; color: inherit; }}
</style>
<div class="pgn" id="pgn">{text}</div>
<textarea class="pgn" id="box">{text}</textarea>
"""

# Setting the text and asking for its size makes the browser shape all of it.
TIMING = """text => {
  const box = document.getElementById("pgn");
  const times = [];
  for (let round = 0; round < 5; round++) {
    box.textContent = "";
    box.offsetWidth;
    const start = performance.now();
    box.textContent = text + " ".repeat(round);
    const range = document.createRange();
    range.selectNodeContents(box);
    range.getBoundingClientRect();
    times.push(performance.now() - start);
  }
  return times.sort((a, b) => a - b)[2];
}"""


# How many of these texts aren't exactly one board wide? Only for browsers that measure all of a
# line at once, which WebKit doesn't.
ALL_DRAWN = """texts => {
  const box = document.createElement("span");
  document.getElementById("pgn").replaceChildren(box);
  box.style.fontSize = "10px";
  return texts.filter(text => {
    box.textContent = text;
    return Math.abs(box.getBoundingClientRect().width - 48) > 0.5;
  }).length;
}"""


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool:  # one process per browser
        results = list(pool.map(check, BROWSERS))
    sys.exit(0 if all(results) else 1)


def positions():
    """The text to draw, and the ranks that should show."""
    texts = [(pgn, moves_of(pgn)) for pgn in FAMOUS]
    for seed in range(12):
        moves = random_game(random.Random(seed), 30 + seed * 20)
        texts.append((san_text(moves), moves))
    texts.append((COMMENTED, "e4 e5 Nf3 Nc6 Bb5 a6".split()))
    texts.append((UNFINISHED, "e4 e5 Nf3 Nc6".split()))
    return [(text, played(moves).board_fen().split("/")) for text, moves in texts]


def check(name):
    kind, options, scale = BROWSERS[name]
    problems = []
    with sync_playwright() as playwright:
        browser = getattr(playwright, kind).launch(**options)

        def new_page():
            size = {"width": 1000, "height": 760}
            return browser.new_page(viewport=size, device_scale_factor=scale)

        page = new_page()
        for index, (text, ranks) in enumerate(positions()):
            for theme, size in (("light", 40), ("dark", 80)):
                show(page, text, size, THEMES[theme], name)
                file = OUT / f"pgn-{name}-{theme}-{index}.png"
                page.screenshot(path=file)
                box = page.locator("#pgn").bounding_box()
                wrong = wrong_squares(file, box, size, scale, ranks)
                if wrong:
                    problems.append(f"{text[:30]!r}... at {size}px: {len(wrong)} wrong squares")
        times = [timing(page, plies) for plies in LENGTHS]
        missing = out_of_steps(page) if kind != "webkit" else 0
        if missing:
            problems.append(f"{missing} tightly written positions aren't drawn")
        page.close()

        copied = copy(new_page(), name)
        if copied != KASPAROV_TOPALOV:
            problems.append(f"copying gives {copied!r}")
        speed = ", ".join(f"{plies}: {ms:.0f} ms" for plies, ms in zip(LENGTHS, times))
        print(f"{name:13} {browser.version:14} plies {speed}   {'; '.join(problems) or 'ok'}")
        browser.close()
    return not problems


def out_of_steps(page):
    """Chromium limits how much looking back a font can do, for the length of the text.

    So write games as tightly as possible, and make sure there's a board after every move.
    """
    failed = 0
    for seed in range(TIGHT_GAMES):
        moves = [move.strip("+#") for move in random_game(random.Random(500 + seed), 160)]
        texts, text = [], ""
        for index, move in enumerate(moves):
            text += f"{index // 2 + 1}.{move}" if index % 2 == 0 else f" {move} "
            texts.append(text.strip())
        failed += page.evaluate(ALL_DRAWN, texts)
    return failed


def timing(page, plies):
    moves = [("Nf3", "Nf6", "Ng1", "Ng8")[index % 4] for index in range(plies)]
    return page.evaluate(TIMING, san_text(moves))


def show(page, text, size, colours, name):
    file = OUT / f"pgn-{name}.html"  # a page has to be a file itself to load a font from one
    file.write_text(PAGE.format(font=FONT, size=size, text=text, **colours))
    page.goto(file.as_uri())
    page.evaluate("document.fonts.ready")
    file.unlink()


def copy(page, name):
    """Select the drawn board, copy it, and paste it into an empty box."""
    show(page, KASPAROV_TOPALOV, 28, THEMES["light"], name)
    page.evaluate("getSelection().selectAllChildren(document.getElementById('pgn'))")
    page.keyboard.press("ControlOrMeta+c")
    page.locator("textarea").fill("")
    page.locator("textarea").focus()
    page.keyboard.press("ControlOrMeta+v")
    return page.locator("textarea").input_value()


if __name__ == "__main__":
    main()
