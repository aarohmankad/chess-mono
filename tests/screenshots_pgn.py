"""Checks the PGN font in real browsers: the right pieces show, copying works, and it's quick.

python tests/screenshots_pgn.py

This matters most for WebKit. On a Mac it uses Apple's own text engine, so test_pgn.py says
nothing about it. The pictures go in screenshots/, for you to look at.
"""

import random
import sys
import textwrap
from concurrent.futures import ProcessPoolExecutor

from playwright.sync_api import sync_playwright
from screenshots import BROWSERS, OUT, ROOT, THEMES, wrong_squares
from test_pgn import (
    CHESS_COM,
    FAMOUS,
    KASPAROV_TOPALOV,
    TAGS,
    moves_of,
    one_line,
    paste,
    played,
    random_game,
    san_text,
)

FONT = (ROOT / "fonts" / "woff2" / "ChessMonoPGN.woff2").as_uri()
COMMENTED = "1. e4 {best  by test} e5 (1... c5 2. Nf3 {(open)}) 2. Nf3 $1 Nc6 3. Bb5!? a6 "
UNFINISHED = "1. e4 e5 2. Nf3 Nc6 3. Ba"
TIGHT_GAMES = 12
LENGTHS = (20, 80, 200, 400)  # plies, for timing

PAGE = """<!DOCTYPE html><meta charset="utf-8">
<style>
  @font-face {{ font-family: "Chess Mono PGN"; src: url("{font}"); }}
  @font-palette-values --dark {{ font-family: "Chess Mono PGN"; base-palette: 1; }}
  body {{ margin: 24px; background: {page}; color: {ink}; }}
  .pgn {{ font-family: "Chess Mono PGN"; line-height: 5.2; white-space: {space}; {palette} }}
  div {{ font-size: {size}px; overflow: hidden; }}
  textarea {{ font-size: 28px; width: 640px; height: 170px; background: none; color: inherit; }}
</style>
<div class="pgn" id="pgn">{text}</div>
<textarea class="pgn" id="box">{text}</textarea>
"""

# Asking where the last character is makes any browser shape the whole line. With a board and a
# space before it, it should be nine characters along. (WebKit measures a whole line another way.)
MEASURE = """texts => {
  const box = document.createElement("div");
  box.style.fontSize = "20px";
  document.getElementById("pgn").replaceChildren(box);
  const range = document.createRange();
  const times = [];
  let missing = 0;
  for (const text of texts) {
    box.textContent = "";
    box.offsetWidth;
    const start = performance.now();
    box.textContent = text + " z";
    range.setStart(box.firstChild, text.length + 1);
    range.setEnd(box.firstChild, text.length + 2);
    const along = range.getBoundingClientRect().left - box.getBoundingClientRect().left;
    times.push(performance.now() - start);
    if (Math.abs(along - 108) > 1) missing++;
  }
  return {missing, time: times.sort((a, b) => a - b)[times.length >> 1]};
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
    texts += [(one_line(paste(tags, moves)), moves) for tags in TAGS for _, moves in texts[:3]]
    return [(text, played(moves).board_fen().split("/")) for text, moves in texts]


def pasted_lines(name):
    """A paste with its line breaks still in it, which needs white-space: nowrap.

    WebKit shapes the text on each side of a blank line separately, so there it has to go.
    """
    moves = moves_of(KASPAROV_TOPALOV)
    pgn = paste(CHESS_COM, moves)
    wrapped = "\n".join([CHESS_COM, "", *textwrap.wrap(pgn.split("\n\n")[1], 80)])
    texts = [pgn, wrapped]
    if name == "webkit":
        texts = [text.replace("\n\n", "\n") for text in texts]
    return [(text, played(moves).board_fen().split("/")) for text in texts]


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
        for index, (text, ranks) in enumerate(pasted_lines(name)):
            show(page, text, 40, THEMES["light"], name, space="nowrap")
            file = OUT / f"pgn-{name}-lines-{index}.png"
            page.screenshot(path=file)
            wrong = wrong_squares(file, page.locator("#pgn").bounding_box(), 40, scale, ranks)
            if wrong:
                problems.append(f"line breaks {index}: {len(wrong)} wrong squares")
        times = [timing(page, plies) for plies in LENGTHS]
        times.append(timing(page, 80, pasted=True))
        missing = out_of_steps(page)
        if missing:
            problems.append(f"{missing} tightly written positions aren't drawn")
        page.close()

        copied = copy(new_page(), name)
        if copied != KASPAROV_TOPALOV:
            problems.append(f"copying gives {copied!r}")
        problems += example_page(new_page())
        speed = ", ".join(f"{plies}: {ms:.0f} ms" for plies, ms in zip([*LENGTHS, "80 pasted"], times))
        print(f"{name:13} {browser.version:14} plies {speed}   {'; '.join(problems) or 'ok'}")
        browser.close()
    return not problems


def example_page(page):
    """On the example page, one click selects a whole game, and copying gives all of it."""
    page.goto((ROOT / "examples" / "pgn.html").as_uri())
    page.evaluate("document.fonts.ready")
    page.set_viewport_size({"width": 1000, "height": 1200})
    problems = []
    for index in range(page.locator(".board").count()):
        game = page.locator(".board").nth(index)
        area = game.bounding_box()
        for share in (0.05, 0.5, 0.95):
            page.mouse.click(5, 5)
            page.mouse.click(area["x"] + area["width"] * share, area["y"] + area["height"] / 2)
            page.wait_for_timeout(50)  # WebKit takes a moment to select it
            page.keyboard.press("ControlOrMeta+c")
            page.locator("#try").fill("")
            page.locator("#try").focus()
            page.keyboard.press("ControlOrMeta+v")
            copied = page.locator("#try").input_value()
            if copied != game.text_content():
                problems.append(f"clicking game {index} at {share} copies {copied!r}")
    return problems


def out_of_steps(page):
    """Chromium limits how much looking back a font can do, for the length of the text.

    So write games as tightly as possible, and make sure there's a board after every move. Leaving
    the move numbers out isn't real PGN, but it's even tighter.
    """
    failed = 0
    for seed in range(TIGHT_GAMES):
        moves = [move.strip("+#") for move in random_game(random.Random(500 + seed), 160)]
        numbered, bare = "", "1."
        texts = []
        for index, move in enumerate(moves):
            numbered += f"{index // 2 + 1}.{move}" if index % 2 == 0 else f" {move} "
            bare += f"{move} "
            texts += [numbered.strip(), bare.strip()]
        failed += page.evaluate(MEASURE, texts)["missing"]
    return failed


def timing(page, plies, pasted=False):
    moves = [("Nf3", "Nf6", "Ng1", "Ng8")[index % 4] for index in range(plies)]
    text = one_line(paste(CHESS_COM, moves, result="")).strip() if pasted else san_text(moves)
    return page.evaluate(MEASURE, [text + "!" * extra for extra in range(5)])["time"]


def show(page, text, size, colours, name, space="pre"):
    file = OUT / f"pgn-{name}.html"  # a page has to be a file itself to load a font from one
    file.write_text(PAGE.format(font=FONT, size=size, text=text, space=space, **colours))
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
