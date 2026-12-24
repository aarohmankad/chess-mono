"""Checks what draws a board, what stays text, and that every piece lands on its square.

python tests/test_font.py

Real strings go through HarfBuzz, which is what Chrome, Firefox and Android use to turn text into
glyphs.
"""

import random
import re
import sys
import tempfile
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "source"))

from chess import BLEED, BOARD, PIECES, SQUARE, build  # noqa: E402 (needs the line above)

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
FUZZ_ROUNDS = 20_000

STAYS_TEXT = [
    "pink w KQkq - 0 1",
    "Bring 8 knights/bishops 1/2",
    "rnbqkbnr",
    "rnbqkbn/",
    "rnbqkbnrr/",
    "44/pppppppp/",
    "8/10",
    "8/8/2026",
    "8/8/8/8/8/8/8/",
    "and/or",
    "https://x.com/" + START,
    "a" + START,
    "é" + START,
    "-" + START,
    "_" + START,
    "." + START,
]

DRAWS_SOME = [  # the text, and how much of it is drawn
    ("rnbqkbnr/", 9),
    ("rnbqkbnr/ppp", 9),
    ("rnbqkbnr/pppppppp", 9),
    ("rnbqkbnr/pppppppp/", 18),
    ("rnbqkbnr/ppp/8/", 9),
    ("8/8/1k6/", 8),
    (START[:-1], 35),
    (START + "x", 35),
    (START + "/", 35),
    (START + "1", 35),
    (START + "é", 35),
    (START[:20] + " " + START[20:], 35),  # two unfinished boards
    (START.replace("8", "44", 1), 18),
    (START.replace("8", "9", 1), 18),
    (START.replace("8", "", 1), 18),
    (START.replace("/8", "", 1), 33),
]

DRAWS = [  # what comes before, the board, and what comes after
    ("", START, ""),
    ("", "8/8/8/8/8/8/8/8", ""),
    ("", START, " w KQkq - 0 1"),
    ("The game starts at ", START, " every time."),
    ("(", START, ")"),
    ('"', START, '"'),
    ("“", START, "”"),
    ("Look: ", START, "."),
    ("", "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR", " w KQkq - 4 4"),
]


class Checker:
    def __init__(self):
        font = build()
        with tempfile.TemporaryDirectory() as folder:
            ttf, _ = font.save(Path(folder))
            self.data = ttf.read_bytes()
            self.saved = TTFont(ttf)
        # The built font leaves its glyph names out to save space, so ask the builder for them.
        self.names = font.glyph_order
        self.shaper = hb.Font(hb.Face(self.data))
        self.passed = 0
        self.problems = []

    def check(self, passed, message):
        if passed:
            self.passed += 1
        else:
            self.problems.append(message)

    def shape(self, text, **features):
        """The glyphs, which character each came from, and how wide each one is."""
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self.shaper, buffer, features)
        glyphs = [self.names[info.codepoint] for info in buffer.glyph_infos]
        clusters = [info.cluster for info in buffer.glyph_infos]
        widths = [position.x_advance for position in buffer.glyph_positions]
        return glyphs, clusters, widths

    def check_text(self, text):
        smart, plain = self.shape(text), self.shape(text, calt=False)
        self.check(smart == plain, f"{text!r} should stay text")

    def check_board(self, before, board, after):
        text = before + board + after
        glyphs, clusters, widths = self.shape(text)
        self.check(clusters == list(range(len(text))), f"{text!r} isn't one glyph per character")

        start, end = len(before), len(before) + len(board)
        endings = [glyph.partition(".")[2] for glyph in glyphs[start:end]]
        self.check(endings == expected_endings(board), f"{text!r} draws {endings}")
        self.check(sum(widths[start:end]) == BOARD, f"{text!r} isn't one board wide")

        plain, _, _ = self.shape(text, calt=False)
        around = glyphs[:start] + glyphs[end:]
        self.check(around == plain[:start] + plain[end:], f"{text!r} changes the text around it")


    def check_line(self, text):
        """Any text at all, against what expected_line says it should turn into."""
        glyphs, clusters, widths = self.shape(text)
        plain, _, plain_widths = self.shape(text, calt=False)
        expected = expected_line(text)
        self.check(clusters == list(range(len(text))), f"{text!r} isn't one glyph per character")
        found = [
            None if glyph == before else glyph.partition(".")[2]
            for glyph, before in zip(glyphs, plain)
        ]
        self.check(found == expected, f"{text!r} draws {found}")
        for index, ending in enumerate(expected):
            if ending is None:
                right = plain_widths[index]
            else:
                last = index + 1 == len(expected) or expected[index + 1] is None
                right = BOARD if last else 0
            self.check(widths[index] == right, f"{text!r} is {widths[index]} wide at {index}")


# An independent reading of FEN, which shares nothing with the font's rules


def is_valid(board):
    ranks = board.split("/")
    if len(ranks) != 8 or not re.fullmatch(r"[pnbrqkPNBRQK1-8/]*", board):
        return False
    if re.search(r"\d\d", board):
        return False
    return all(sum(int(c) if c.isdigit() else 1 for c in rank) == 8 for rank in ranks)


def expected_endings(board):
    endings = []
    for number, rank in enumerate(board.split("/")):
        if number:
            endings.append(f"r{number}f0.draw")
        for index in range(len(rank)):
            filled = sum(int(c) if c.isdigit() else 1 for c in rank[: index + 1])
            endings.append(f"r{number}f{filled}.draw")
    return endings


def expected_line(text):
    """What each character turns into, or None where it stays as it is."""
    expected = [None] * len(text)
    for start in range(len(text)):
        if start and (text[start - 1].isalnum() or text[start - 1] in "/-_."):
            continue
        [run] = re.match(r"([pnbrqkPNBRQK1-8/]*)", text[start:]).groups()
        after = text[start + len(run) :][:1]
        if is_valid(run) and not after.isalnum():
            length, last = len(run), "draw"
        else:
            length, last = finished(run), "end"
        if length:
            endings = expected_endings(run[:length])
            endings[-1] = endings[-1].replace("draw", last)
            expected[start : start + length] = endings
    return expected


def finished(run):
    """How many characters of an unfinished board are in full ranks, counting their slashes."""
    ranks = run.split("/")[:-1][:7]
    good = 0
    for rank in ranks:
        if re.search(r"\d\d", rank) or sum(int(c) if c.isdigit() else 1 for c in rank) != 8:
            break
        good += 1
    if set(ranks[:good]) <= {"8"}:
        return 0
    return sum(len(rank) + 1 for rank in ranks[:good])


def random_board(pick):
    ranks = []
    for _ in range(8):
        rank, filled = "", 0
        while filled < 8:
            if pick.random() < 0.4 and not rank[-1:].isdigit():
                gap = pick.randint(1, 8 - filled)
                rank, filled = rank + str(gap), filled + gap
            else:
                rank, filled = rank + pick.choice(PIECES), filled + 1
        ranks.append(rank)
    return "/".join(ranks)


def corrupted(pick, board):
    """Add, remove, replace or swap a character or two. Sometimes the result is still valid."""
    chars = list(board)
    for _ in range(pick.randint(1, 2)):
        at = pick.randrange(len(chars) - 1)
        extra = pick.choice(PIECES + "12345678/90xa ")
        kind = pick.choice(("add", "remove", "replace", "swap"))
        if kind == "add":
            chars.insert(at, extra)
        elif kind == "remove":
            del chars[at]
        elif kind == "replace":
            chars[at] = extra
        else:
            chars[at], chars[at + 1] = chars[at + 1], chars[at]
    return "".join(chars)


def check_random_boards(checker):
    pick = random.Random(64)
    valid = invalid = partial = 0
    for index in range(FUZZ_ROUNDS):
        board = random_board(pick)
        if index % 2:
            board = corrupted(pick, board)
        if is_valid(board.strip()):  # a space at either end does no harm
            before = " " * (len(board) - len(board.lstrip()))
            after = " " * (len(board) - len(board.rstrip()))
            checker.check_board(before, board.strip(), after)
            valid += 1
        else:
            checker.check_line(board)
            invalid += 1
            partial += any(expected_line(board))
    print(f"{valid} random boards, {invalid} broken ones, {partial} of which draw some ranks")


def check_typing(checker):
    """Every step of typing a board out."""
    pick = random.Random(8)
    for board in [START, DRAWS[-1][1], *(random_board(pick) for _ in range(100))]:
        for length in range(1, len(board) + 1):
            checker.check_line(board[:length])


def check_squares(checker):
    """Each piece's layers have to sit on the square that its glyph is named after."""
    font = checker.saved
    order = font.getGlyphOrder()
    middle = (font["hhea"].ascent + font["hhea"].descent) // 2
    painted = 0
    for glyph, layers in font["COLR"].ColorLayers.items():
        name = checker.names[order.index(glyph)]
        letter, place, _ = name.split(".")
        if letter not in PIECES:
            continue
        rank, file = int(place[1]), int(place[3]) - 1
        expected = (file * SQUARE, middle + (3 - rank) * SQUARE)
        checker.check(len(layers) == 3, f"{name} has {len(layers)} layers")
        check_background(checker, name, font["glyf"][layers[0].name], expected)
        for layer in layers[1:]:
            [part] = font["glyf"][layer.name].components
            source = checker.names[order.index(part.glyphName)]
            checker.check((part.x, part.y) == expected, f"{name} is at {part.x}, {part.y}")
            checker.check(source.startswith(f"piece.{letter}."), f"{name} shows {source}")
        painted += 1
    checker.check(painted == 64 * len(PIECES), f"only {painted} pieces are painted")


def check_background(checker, name, square, corner):
    """A piece has to bring its own square, and not reach far into the ones beside it."""
    x, y = corner
    covers = square.xMin == x and square.yMax == y + SQUARE
    covers = covers and x + SQUARE <= square.xMax <= x + SQUARE + BLEED
    covers = covers and y - BLEED <= square.yMin <= y
    checker.check(covers, f"{name} doesn't paint its own square")


def main():
    checker = Checker()
    built = ROOT / "fonts" / "ttf" / "ChessMonoFEN.ttf"
    checker.check(built.read_bytes() == checker.data, "The built font is out of date")
    web_font = ROOT / "fonts" / "woff2" / "ChessMonoFEN.woff2"
    checker.check(web_font.stat().st_size < 100 * 1024, "The woff2 is over 100 KB")

    for text in STAYS_TEXT:
        checker.check_text(text)
    for before, board, after in DRAWS:
        checker.check_board(before, board, after)
    for text, length in DRAWS_SOME:
        drawn = sum(ending is not None for ending in expected_line(text))
        checker.check(drawn == length, f"{text!r} should draw {length}, not {drawn}")
        checker.check_line(text)
    check_squares(checker)
    check_typing(checker)
    check_random_boards(checker)

    for problem in checker.problems[:20]:
        print(f"✗ {problem}")
    print(f"{checker.passed} of {checker.passed + len(checker.problems)} passed")
    sys.exit(1 if checker.problems else 0)


if __name__ == "__main__":
    main()
