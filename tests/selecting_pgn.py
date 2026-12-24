"""Checks that a drawn game in a text box selects and copies as one thing, in real browsers.

python tests/selecting_pgn.py [folder for pictures]
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHORT = "1. e4 e5 2. Nf3"
COMMENTED = "1. e4 {best  by test} e5 (1... c5 2. Nf3 {(open)}) 2. Nf3 $1 Nc6"
SHUFFLE = ("Nf3 Nf6", "Nc3 Nc6", "Ng1 Ng8", "Nb1 Nb8")
LONG = " ".join(f"{turn + 1}. {SHUFFLE[turn % 4]}" for turn in range(100))
CASES = {  # name: (text before the game, the game, text after it)
    "short": ("", SHORT, ""),
    "commented": ("", COMMENTED, " z"),
    "illegal move": ("", "1. e4 e5", " 2. Ke3 Nc6"),
    "result": ("", SHORT, " 1-0"),
    "remark": ("Look: ", SHORT, " and so on"),
    "wide remark": ("", SHORT, " 好棋 ok"),
    "second line": ("1. d4 d5\n", SHORT, " 1-0\n1. c4"),
    "200 half-moves": ("", LONG, " 1-0"),
}
ACROSS = (0.1, 0.3, 0.5, 0.7, 0.95)  # where to click, as a share of the board's width
DRAGS = ((0.9, 0.2), (0.9, 0.6), (0.3, 0.8), (0.1, 0.4))
SIZE = 40
LEFT, TOP = 30, 20

PAGE = f"""<!DOCTYPE html><meta charset="utf-8">
<link rel="stylesheet" href="chess-mono.css">
<link rel="stylesheet" href="examples/example.css">
<style>
  body {{ margin: 0; }}
  textarea {{ position: absolute; left: 0; top: 0; box-sizing: border-box; width: 900px; height: 700px;
    padding: {TOP}px {LEFT}px; border: 0; font-size: {SIZE}px; }}
</style>
<textarea class="pgn" spellcheck="false"></textarea>
"""

# Notes what would be copied, and stops there, so nobody's clipboard changes.
CATCH_COPY = """addEventListener("copy", (event) => {
  const box = document.querySelector("textarea");
  window.copied = box.value.slice(box.selectionStart, box.selectionEnd);
  event.preventDefault();
});"""


def check(name, script=True, pictures=None):
    problems = []

    def expect(what, found, wanted):
        if found != wanted:
            problems.append(f"{what}: wanted {wanted[:60]!r}, got {found[:60]!r}")

    with sync_playwright() as playwright:
        browser = getattr(playwright, name).launch()
        page = browser.new_page(viewport={"width": 1000, "height": 720})
        page.route("**/selecting.html", lambda route: route.fulfill(body=PAGE, content_type="text/html"))
        page.route("**/*.*css", lambda route: route.fulfill(path=ROOT / route.request.url.split("/", 3)[3]))
        page.route("**/*.woff2", lambda route: route.fulfill(path=ROOT / route.request.url.split("/", 3)[3]))
        page.goto("http://chess.test/selecting.html")
        page.evaluate("document.fonts.load('40px \"Chess Mono PGN\"')")
        page.evaluate(CATCH_COPY)
        if script:
            page.add_script_tag(path=ROOT / "select-board.js")
        box = page.locator("textarea")

        def selected():
            return box.evaluate("box => box.value.slice(box.selectionStart, box.selectionEnd)")

        def copied():
            page.evaluate("window.copied = ''")
            page.keyboard.press("ControlOrMeta+c")
            return page.evaluate("window.copied")

        def caret(at):
            box.focus()
            box.evaluate("(box, at) => box.setSelectionRange(at, at)", at)

        def click(x, y):
            page.mouse.click(x, y)
            page.wait_for_timeout(20)

        def drag(start, end, y):
            page.mouse.move(start, y)
            page.mouse.down()
            page.mouse.move(end, y, steps=5)
            page.mouse.up()
            page.wait_for_timeout(20)

        # One case is enough to show that the checks fail without the script.
        cases = CASES if script else {"result": CASES["result"]}
        for what, (before, game, after) in cases.items():
            text = before + game + after
            box.fill(text)
            box.evaluate("box => box.scrollTo(0, 0)")
            # The lines are 5.2em apart and letters are 0.6em wide.
            y = TOP + (before.count("\n") + 0.5) * 5.2 * SIZE
            prefix = before.rsplit("\n", 1)[-1]
            left = LEFT + len(prefix) * 0.6 * SIZE
            right = left + 4.8 * SIZE

            few = slice(0, 2) if game == LONG else slice(None)  # WebKit takes a while over long lines
            for share in ACROSS[few]:
                caret(0)
                click(left + (right - left) * share, y)
                expect(f"{what}: click at {share}", selected(), game)
                expect(f"{what}: copy after a click at {share}", copied(), game)
            for start, end in DRAGS[few]:
                caret(0)
                drag(left + (right - left) * start, left + (right - left) * end, y)
                expect(f"{what}: drag {start} to {end}", copied(), game)
            if pictures:
                page.screenshot(path=pictures / f"{name}-{what.replace(' ', '-')}.png")

            line_after = after.split("\n")[0]
            if line_after:
                part = line_after[:2]
                caret(0)
                drag(right + 2, right + 1.2 * SIZE - 2, y)
                expect(f"{what}: drag over the text after", copied(), part)
                caret(0)
                click(right + 0.6 * SIZE - 3, y)
                expect(f"{what}: click after the board", selected(), "")
                at = box.evaluate("box => box.selectionStart")
                expect(f"{what}: caret after the board", str(at), str(len(before + game) + 1))
                for inside in (0.2, 0.8):
                    drag(right + 1.2 * SIZE - 2, left + (right - left) * inside, y)
                    expect(f"{what}: drag from after to {inside}", copied(), game + part)
                    caret(0)
                    drag(left + (right - left) * inside, right + 1.2 * SIZE - 2, y)
                    expect(f"{what}: drag from {inside} to after", copied(), game + part)
                    caret(0)
            if prefix:
                drag(LEFT + 2, left - 0.6 * SIZE + 2, y)
                expect(f"{what}: drag over the text before", copied(), prefix[:-1])

            end = len(before + game)
            caret(end)
            page.keyboard.press("Shift+ArrowLeft")
            expect(f"{what}: Shift and left", selected(), game[-1])
            expect(f"{what}: copy part of the game", copied(), game)
            caret(end)
            page.keyboard.press("ArrowLeft")
            at = box.evaluate("box => box.selectionStart")
            expect(f"{what}: left", str(at), str(end - 1))
            caret(end)
            page.keyboard.press("Backspace")
            expect(f"{what}: backspace", box.input_value(), before + game[:-1] + after)

        # Without a game there's nothing to grow to.
        box.fill("1. Ke3 e5 11. e4")
        click(LEFT + 100, TOP + 2.6 * SIZE)
        expect("no game: click", selected(), "")
        drag(LEFT + 2, LEFT + 2.4 * SIZE, TOP + 2.6 * SIZE)
        expect("no game: drag", copied(), "1. K")
        browser.close()
    return name, problems


def main():
    pictures = Path(sys.argv[1]).resolve() if sys.argv[1:] else None
    names = ("chromium", "firefox", "webkit")
    with ProcessPoolExecutor() as pool:
        without = pool.map(partial(check, script=False), names)
        good = True
        for name, problems in pool.map(partial(check, pictures=pictures), names):
            print("\n  ".join([f"{name}: {'ok' if not problems else 'FAILED'}", *problems]))
            good = good and not problems
        for name, problems in without:
            print(f"{name} without the script: {len(problems)} checks fail, as they should")
            good = good and any("click at" in problem for problem in problems)
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
