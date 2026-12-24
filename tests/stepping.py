"""Checks that step-game.js steps through games, in real browsers.

python tests/stepping.py [folder for pictures]

What's on the board is compared, pixel by pixel, with python-chess's position in the FEN font.
At the end it breaks the script in a few ways, to make sure that these checks notice.
"""

import io
import json
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "step-game.js").read_text()
SIZE = {"width": 900, "height": 800}
START = chess.STARTING_BOARD_FEN

OPERA = (
    "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 "
    "9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6 "
    "15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0"
)
COMMENTED = (
    "1. e4 {best (by) 2. test} 1... e5 (1... c5 2. Nf3 {a ) in here} (2. c3 d5)) 2. Nf3!? $1 "
    "2... Nc6 3.Bb5 {Ruy Lopez} a6! 1/2-1/2"
)
BAD = "1. e4 e5 2. Ke3 Nc6 3. Nf3"  # the king can't go that far

# Text, and the moves the font should accept
GAMES = [
    (OPERA, [word for word in OPERA.split() if word[0].isalpha()]),
    (COMMENTED, ["e4", "e5", "Nf3!?", "Nc6", "Bb5", "a6!"]),
    (BAD, ["e4", "e5"]),
    ("1. e4 e5 2. N", ["e4", "e5"]),
    ("1. e4 Nf6 2. e5 d5 3. exd6 Qxd6", ["e4", "Nf6", "e5", "d5", "exd6", "Qxd6"]),
    ("1. a4 b5 2. axb5 a6 3. bxa6 Nc6 4. a7 Rb8 5. a8=Q", "a4 b5 axb5 a6 bxa6 Nc6 a7 Rb8 a8=Q".split()),
    ("1. Nf3 Nf6 2. g3 g6 3. Bg2 Bg7 4. 0-0 0-0 0-1", "Nf3 Nf6 g3 g6 Bg2 Bg7 0-0 0-0".split()),
    ("1. e5 e5", []),
    ("1. Nb1d5 e5", []),  # as plain text, up to the first move is just as wide as a board
    ("1. Nb1c3 e5", ["Nb1c3", "e5"]),
    ("1. e4 e5abc 2. Nf3", ["e4"]),
    ("1. e4=Q e5", ["e4"]),
    ("1. e4 e5\n2. Nf3", ["e4", "e5", "Nf3"]),
    ('[Event "1. Liga 1. d4"]\r\n[White "Иван \\"Ivan\\""]\r\n\r\n1. e4 {[%clk 0:03:00]} 1... e5\r\n2. Nf3  Nc6 1-0', ["e4", "e5", "Nf3", "Nc6"]),
    ('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/4K2R w K - 0 1"]\n\n1. e4 e5', []),
    ("1. e4 {not finished e5", ["e4"]),
    ("1. e4 (1. d4 (1. c4 (1. b4 (1. a4)))) e5", ["e4"]),  # too deep
    ("1. e4 {two\nlines} e5", ["e4", "e5"]),
    ("1. e4 (1. d4 {two\nlines}) e5", ["e4", "e5"]),
    ("1. e4 e5 2. Bxe5", ["e4", "e5"]),
    ("Hello", []),
    ("", []),
]  # fmt: skip

PAGE = """<!DOCTYPE html><html lang="en"><meta charset="utf-8">
<link rel="stylesheet" href="{root}/chess-mono.css">
<link rel="stylesheet" href="{root}/examples/example.css">
<style>
  :root {{ color-scheme: light dark; }}
  body {{ margin: 30px; font: 16px/1.5 monospace; }}
  .pgn, .fen {{ width: 4.8em; }}
  .wide {{ width: auto; }}
  .row {{ display: flex; gap: 30px; }}
  [hidden] {{ display: none; }}
</style>
<p id="before">Before</p>
<div class="row">
  <div><div class="pgn board" id="game" data-step>{opera}</div><div class="fen" id="check" hidden></div></div>
  <div class="pgn" id="commented" data-step data-move="3">{commented}</div>
</div>
<p id="after">After</p>
<div class="pgn wide" id="bad" data-step data-move="0">{bad}</div>
<button id="next">Next</button> <textarea id="paste"></textarea>
<script>
  window.events = [];
  addEventListener("step", ({{ target, detail }}) => events.push([target.id, detail.move, detail.total]));
</script>
<script>{script}</script>
<script>
  document.getElementById("next").onclick = () => StepGame.for(document.getElementById("game")).next();
</script>"""

# Ways to break the script, and the check that should notice
BREAKS = {
    "halves swapped": ("across < 0.5 ? -1 : 1", "across < 0.5 ? 1 : -1", "click at 0.02"),
    "copies what's shown": ("this.#node.data = this.#text;", "", "copy across"),
    "never asks the font": ('if (!drawsGame("1. e4"))', "if (true)", "bad game"),
    "board moves at the start": (
        "element.style.fontFamily = atStart",
        "element.style.paddingLeft = atStart ? '1px' : ''; element.style.fontFamily = atStart",
        "places at the start",
    ),
    "wrong palette at the start": ('"Chess Mono PGN", "Chess Mono FEN"', '"", ""', "dark start: not like"),
}


class Checks:
    def __init__(self, browser, folder, script=SCRIPT, pictures=None):
        self.problems = []
        self.pictures = pictures
        file = Path(folder) / "page.html"
        html = PAGE.format(root=ROOT.as_uri(), opera=OPERA, commented=COMMENTED, bad=BAD, script=script)
        file.write_text(html)
        self.page = browser.new_page()
        self.page.on("pageerror", lambda error: self.problems.append(f"error: {error}"))
        self.page.goto(file.as_uri())
        self.page.evaluate("document.fonts.ready.then(() => new Promise(done => setTimeout(done, 50)))")

    def expect(self, what, found, wanted):
        if found != wanted:
            self.problems.append(f"{what}: wanted {wanted!r}, got {found!r}")

    def get(self, what, board="game"):
        return self.page.evaluate(f"StepGame.for(document.getElementById('{board}')).{what}")

    def do(self, what, board="game"):
        self.page.evaluate(f"{{ StepGame.for(document.getElementById('{board}')).{what} }}")

    def move(self, board="game"):
        return self.get("move", board)

    def click(self, share, board="game", **options):
        area = self.page.locator(f"#{board}").bounding_box()
        self.page.mouse.click(area["x"] + 192 * share, area["y"] + area["height"] / 2, **options)

    def selected(self):
        return self.page.evaluate("getSelection().toString()")

    def picture(self, area):
        clip = {"x": area["x"] - 12, "y": area["y"] - 12, "width": 216, "height": area["height"] + 24}
        return Image.open(io.BytesIO(self.page.screenshot(clip=clip))).convert("RGB")

    def same_as(self, what, fen, same_font=True):
        """The board should look as it does in the FEN font, in exactly the same place.

        Browsers soften the lines between squares a little differently for each font. That's under
        4% of the pixels, and faint. Even half a pixel of movement changes the pieces far more.
        """
        self.page.evaluate("document.activeElement.blur()")
        area = self.page.locator("#game").bounding_box()
        found = self.picture(area)
        if self.pictures:
            found.save(Path(self.pictures) / f"{what.replace(' ', '-')}.png")
        swap = """([shown, fen]) => {
          document.getElementById("game").hidden = !shown;
          const check = document.getElementById("check");
          check.hidden = shown;
          check.textContent = fen;
        }"""
        self.page.evaluate(swap, [False, fen])
        wanted = self.picture(area)
        self.page.evaluate(swap, [True, ""])
        off = [max(pixel) for pixel in ImageChops.difference(found, wanted).get_flattened_data()]
        share = sum(value > 2 for value in off) / len(off)
        exact = fen == START and same_font
        if share > (0 if exact else 0.04) or max(off) > 60:
            self.problems.append(f"{what}: not like {fen}: {share:.1%} differs, by up to {max(off)}")

    def copied(self):
        self.page.keyboard.press("ControlOrMeta+c")
        self.page.wait_for_timeout(30)
        box = self.page.locator("#paste")
        box.fill("")
        box.focus()
        self.page.keyboard.press("ControlOrMeta+v")
        return box.input_value()

    # The checks

    def clicking(self):
        total = len(GAMES[0][1])
        self.expect("starts at", self.move(), total)
        self.expect("data-move", self.move("commented"), 3)
        self.expect("data-move=0", self.move("bad"), 0)
        self.click(0.9)
        self.expect("right half at the end", self.move(), total)
        for index, share in enumerate((0.02, 0.25, 0.48)):
            self.click(share)
            self.expect(f"click at {share}", self.move(), total - 1 - index)
        for index, share in enumerate((0.52, 0.75, 0.98)):
            self.click(share)
            self.expect(f"click at {share}", self.move(), total - 2 + index)
        self.do("move = 1")
        self.click(0.2, click_count=2)  # a double click is two clicks, and this stops at 0
        self.expect("left half at the start", self.move(), 0)
        self.click(0.8, click_count=2)
        self.expect("double click", self.move(), 2)
        self.expect("selected after clicking", self.selected(), "")
        self.expect("focus after a click", self.page.evaluate("document.activeElement.id"), "game")
        outline = "getComputedStyle(document.activeElement).outlineStyle"
        self.expect("focus ring after a click", self.page.evaluate(outline), "none")
        self.click(0.8, button="right")
        self.expect("right button", self.move(), 2)
        self.page.keyboard.press("Escape")

        area = self.page.locator("#game").bounding_box()
        middle = area["y"] + 100
        self.page.mouse.move(area["x"] + 110, middle)
        self.page.mouse.down()
        self.expect("selected while pressing", self.selected(), "")
        self.page.mouse.move(area["x"] + 180, middle, steps=4)
        self.page.mouse.up()
        self.expect("drag", self.move(), 2)

        wide = self.page.locator("#bad").bounding_box()
        self.page.mouse.click(wide["x"] + 400, wide["y"] + 100)
        self.expect("click beside the board", self.move("bad"), 0)

    def keys(self):
        total = len(GAMES[0][1])
        self.page.evaluate("document.getElementById('game').focus()")
        for key, wanted in (
            ("Home", 0), ("ArrowLeft", 0), ("ArrowRight", 1), ("ArrowRight", 2), ("ArrowLeft", 1),
            ("End", total), ("ArrowRight", total), ("Shift+ArrowLeft", total),
        ):  # fmt: skip
            self.page.keyboard.press(key)
            self.expect(key, self.move(), wanted)

        game = self.page.locator("#game")
        outline = "game => getComputedStyle(game).outlineStyle"
        self.expect("focus ring", game.evaluate(outline), "solid")
        self.expect("role", game.get_attribute("role"), "slider")
        self.expect("tabindex", game.get_attribute("tabindex"), "0")
        self.expect("announced", game.get_attribute("aria-valuetext"), "Move 17, white, Rd8#")
        self.page.keyboard.press("Home")
        self.expect("announced at 0", game.get_attribute("aria-valuetext"), "Starting position")
        self.page.locator("#next").click()
        status = self.page.locator("[role=status]").text_content()
        self.expect("announced from a button", status, "Move 1, white, e4")

    def looks(self, theme="light", only=None):
        self.page.emulate_media(color_scheme=theme)
        for index, (text, moves) in enumerate(GAMES[:7]):
            if only is not None and index != only:
                continue
            self.do(f"load({json.dumps(text)})")
            board = chess.Board()
            fens = [START]
            for move in moves:
                board.push_san(move.rstrip("!?").replace("0", "O"))
                fens.append(board.board_fen())
            steps = range(len(fens))
            if index == 0:
                steps = (0, 1, len(moves) // 2, len(moves))
            for step in steps:
                self.do(f"move = {step}")
                self.same_as(f"{theme} game {index} move {step}", fens[step])

    def start(self, theme="light"):
        """Going back to the start shouldn't change the size of anything."""
        self.page.emulate_media(color_scheme=theme)
        self.do(f"load({json.dumps(OPERA)})")
        places = "['game', 'after', 'bad'].map(id => JSON.stringify(document.getElementById(id).getBoundingClientRect()))"
        before = self.page.evaluate(places)
        self.do("move = 0")
        self.expect("places at the start", self.page.evaluate(places), before)
        self.same_as(f"{theme} start", START)
        self.do("load('1. Nf3 Nf6 2. Ng1 Ng8')")  # the same position, from the PGN font
        self.same_as(f"{theme} start again", START, same_font=False)

    def reading(self):
        for text, wanted in GAMES:
            self.do(f"load({json.dumps(text)})")
            moves = self.get("moves")
            self.expect(f"moves in {text!r}", [move["san"] for move in moves], wanted)
            self.expect("text", self.get("text"), text)
            self.expect(f"at the end of {text!r}", self.move(), len(wanted))
            for index, move in enumerate(moves):
                self.expect("start and end", text[move["start"] : move["end"]], move["san"])
                turn = (move["number"], move["side"])
                self.expect("turn", turn, (index // 2 + 1, ("white", "black")[index % 2]))
            shown = text
            if moves:
                shown = re.sub(r"\s+", " ", text[: moves[-1]["end"]])
                shown = re.sub(r'^\[Event.*\] (?=1\. e4)', "", shown)
            self.expect("shown", self.page.locator("#game").text_content(), shown)
            self.click(0.2)
            self.expect(f"clicking back in {text!r}", self.move(), max(len(wanted) - 1, 0))
            self.click(0.8)
            self.expect(f"clicking on in {text!r}", self.move(), len(wanted))

    def copying(self):
        self.do(f"load({json.dumps(OPERA)})")
        for step in (0, 3):
            self.do(f"move = {step}")
            self.page.evaluate("getSelection().removeAllRanges()")
            self.page.locator("#game").focus()
            self.expect(f"copy at {step}", self.copied(), OPERA)
            self.expect("still at", self.move(), step)
        self.do("move = 2", "commented")

        def select(start, start_at, end, end_at):
            self.page.evaluate(f"""() => {{
              const at = id => document.getElementById(id).firstChild;
              document.activeElement.blur();
              getSelection().setBaseAndExtent(at("{start}"), {start_at}, at("{end}"), {end_at});
            }}""")

        select("before", 2, "after", 3)
        found = self.copied()
        expected = ["fore", OPERA, COMMENTED, "Aft"]
        self.expect("copy across", [line for line in found.split("\n") if line], expected)
        shown = self.page.locator("#game").text_content()
        self.expect("shown after copying", shown, "1. e4 e5 2. Nf3")
        select("before", 2, "commented", 4)  # ends part of the way through a board
        found = [line for line in self.copied().split("\n") if line]
        self.expect("copy into a board", found, ["fore", OPERA, COMMENTED])
        self.page.evaluate("document.activeElement.blur()")
        found = [line for line in self.copied().split("\n") if line]
        self.expect("copy it again", found, ["fore", OPERA, COMMENTED])
        select("commented", 1, "commented", 4)
        self.expect("copy inside a board", self.copied(), COMMENTED)
        select("before", 0, "before", 6)
        self.expect("copy something else", self.copied(), "Before")
        select("before", 0, "game", 0)  # what a triple click on the paragraph does
        self.expect("copy up to a board", self.copied().strip(), "Before")

    def events(self):
        self.page.evaluate("events.length = 0")
        self.do("load('1. d4 d5')")
        for what in ("next()", "previous()", "move = -5", "move = 0", "move = 99", "move = 2"):
            self.do(what)
        wanted = [["game", 2, 2], ["game", 1, 2], ["game", 0, 2], ["game", 2, 2]]
        self.expect("events", self.page.evaluate("events"), wanted)

    def bad_move(self):
        self.expect("bad game", self.get("moves.length", "bad"), 2)
        for _ in range(4):
            self.click(0.8, "bad")
        self.expect("clicking to a bad move", self.move("bad"), 2)
        self.expect("shown", self.page.locator("#bad").text_content(), "1. e4 e5")

    def long_game(self):
        moves = [("Nf3", "Nf6", "Ng1", "Ng8")[index % 4] for index in range(400)] + ["Ke4"]
        text = " ".join(f"{i // 2 + 1}. {move}" if i % 2 == 0 else move for i, move in enumerate(moves))
        self.do(f"load({json.dumps(text)})")
        self.expect("long game", self.get("moves.length"), 400)

    def everything(self):
        self.clicking()
        self.keys()
        self.reading()
        self.looks()
        self.looks("dark", only=1)
        self.start()
        self.start("dark")
        self.copying()
        self.events()
        self.bad_move()
        self.long_game()


def check(name):
    pictures = None
    if len(sys.argv) > 1:
        pictures = Path(sys.argv[1]) / name
        pictures.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright, tempfile.TemporaryDirectory() as folder:
        program = getattr(playwright, name).launch()
        browser = program.new_context(viewport=SIZE)
        checks = Checks(browser, folder, pictures=pictures)
        checks.everything()
        problems = checks.problems

        # Without the FEN font it should stop at move 1.
        only_pgn = Checks(browser, folder, SCRIPT.replace('"Chess Mono FEN"', '"Nothing"'))
        only_pgn.do("move = 0")
        only_pgn.expect("without the FEN font", only_pgn.move(), 1)
        only_pgn.expect("data-move=0 without it", only_pgn.move("bad"), 1)
        problems += only_pgn.problems

        # A phone
        phone = program.new_context(has_touch=True, viewport=SIZE)
        touch = Checks(phone, folder)
        area = touch.page.locator("#game").bounding_box()
        touch.page.touchscreen.tap(area["x"] + 40, area["y"] + 100)
        touch.page.touchscreen.tap(area["x"] + 40, area["y"] + 100)
        touch.page.touchscreen.tap(area["x"] + 150, area["y"] + 100)
        touch.expect("taps", touch.move(), 32)
        problems += touch.problems

        noticed = 0
        for what, (old, new, check_name) in BREAKS.items():
            assert old in SCRIPT, old
            broken = Checks(browser, folder, SCRIPT.replace(old, new))
            broken.clicking()
            broken.start("dark")
            broken.copying()
            broken.bad_move()
            if any(problem.startswith(check_name) for problem in broken.problems):
                noticed += 1
            else:
                problems.append(f"didn't notice when broken: {what}")
        program.close()
    result = "FAILED" if problems else f"ok, and noticed {noticed} of {len(BREAKS)} breaks"
    print("\n  ".join([f"{name}: {result}", *problems]))
    return not problems


def main():
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(check, ("chromium", "firefox", "webkit")))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
