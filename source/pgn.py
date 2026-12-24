"""Chess Mono PGN: type the moves of a game and see where it's got to.

movetext.py finds the moves, replay.py plays them, and this file draws the last board and puts the
font together.
"""

import re

from chess import (
    BLEED,
    BOARD,
    PALETTES,
    PIECES,
    SQUARE,
    boxes,
    draw_piece,
    outline,
)
from font import LATIN, Font
from movetext import Parser
from replay import FILES, RANKS, SQUARES, Replay, at, waiting
from rules import feature, glyph_class, lookup, run, seeing, swap, sweep

BY_SQUARE = ("at", "left", "passed", "look", "walk")  # what's kept together for each square
WAITING = {cell: index for index, cell in enumerate(waiting())}
NAMES = [*range(0x100, 0x250), *range(0x1E00, 0x1F00)]  # letters in players' names, like ł and ễ
SPACES = 3  # how many hidden spaces in a row can be closed up


def draw(font):
    """One glyph for every square with every piece, each painting its own square.

    None of them has a width, so they all start from the same place. "end" goes after the last one,
    and is as wide as the board.
    """
    bottom = font.middle - BOARD // 2
    grid = font.put("board.grid", boxes(outline(0, 0, SQUARE, SQUARE)))
    pieces = {char: draw_piece(font, char) for char in PIECES}
    for square in SQUARES:
        file, rank = FILES.index(square[0]), RANKS.index(square[1])
        x, y = file * SQUARE, bottom + rank * SQUARE
        background = draw_square(font, square, x, y)
        for content in ["0", *PIECES]:
            plain, layers = [(grid, x, y)], list(background)
            if content in PIECES:
                side = "white" if content.isupper() else "black"
                plain.append((pieces[content]["plain"], x, y))
                layers += [
                    (font.place(pieces[content]["edge"], x, y), f"{side} edge"),
                    (font.place(pieces[content]["fill"], x, y), side),
                ]
            name = f"draw.{square}.{content}"
            font.combine(name, plain)
            font.paint(name, layers)
    font.combine("end", [], BOARD)


def draw_square(font, square, x, y):
    """Layers for one square, with a bit of the next ones' colour under its right and lower edges.

    That hides the seams. The squares can be painted in any order, because where two of them
    overlap they agree on the colour.
    """
    is_dark = (FILES.index(square[0]) + RANKS.index(square[1])) % 2 == 0
    colours = ("dark square", "light square") if is_dark else ("light square", "dark square")
    under = []
    if square[0] != FILES[-1]:
        under.append((x + SQUARE - BLEED, y, x + SQUARE + BLEED, y + SQUARE))
    if square[1] != RANKS[0]:
        under.append((x, y - BLEED, x + SQUARE, y + BLEED))
    layers = [(font.put(f"under.{square}", boxes(under)), colours[1])] if under else []
    whole = font.put(f"square.{square}", boxes([(x, y, x + SQUARE, y + SQUARE)]))
    return [*layers, (whole, colours[0])]


def drawing():
    """Draw the board after the last good move, from the last thing said about each square."""
    helpers, finders = [], []
    drawn = [(name, f"draw.{square}.{name.split('.')[2][0]}") for square in SQUARES
             for name in at([square])]  # fmt: skip
    drawn += [(f"left.{square}", f"draw.{square}.0") for square in SQUARES]
    drawn += [(f"passed.{file}{rank}", f"draw.{file}{rank}.0") for file in FILES for rank in "45"]
    helpers.append(("paint", sweep("paint", swap(drawn))))
    for square in SQUARES:
        said = [name for name, _ in drawn if name.split(".")[1] == square]
        name = f"last.{square}"
        helpers.append((name, seeing(name, [*said, "shown"], run(said, "paint", after="shown"))))
        finders.append(run(said, name))
    return helpers, [
        # "past" is a good move with another one after it.
        seeing("last", ["good", "bad", "init"], "sub good' good by past;"),
        sweep("show", "sub good by good shown end;"),
        sweep("draw", *finders),
    ]


def rules(font, space):
    """Everything in the order it happens. Helpers come first, since calt only runs the passes."""
    parser, replay = Parser(font), Replay()
    replay.build()
    reading = parser.read()
    adders, finders = parser.moves()

    painters, drawers = drawing()
    text = {}
    for name, body in [*replay.lookups, *reading, *adders, *painters]:
        text[name] = body
    passes = [text.pop("read"), *finders, replay.play(), *drawers, *parser.clean_up()]
    calt = "\n".join(passes)

    # Every glyph the rules mention that isn't in the font yet is a blank one for working with.
    known = set(font.glyph_order)
    words = re.findall(r"(?<![@.])\b[A-Za-z][\w.]*", re.sub(r"\blookup [\w.]+|^} [\w.]+;", "", "\n".join(
        [*text.values(), calt]), flags=re.M))  # fmt: skip
    keywords = {"sub", "by", "ignore", "rsub", "subtable", "lookupflag", "IgnoreBaseGlyphs",
                "IgnoreLigatures", "UseMarkFilteringSet", "NULL"}  # fmt: skip
    working = [name for name in dict.fromkeys(words) if name not in known | keywords]
    hidden = [f"hidden.{count}" for count in range(SPACES + 1)]
    marks = [name for name in working if name not in hidden]
    for name in sorted(marks, key=glyph_order_key) + hidden:
        font.combine(name, [])

    leftover = [name for name in marks if name not in parser.plain]
    passes.append(sweep("tidy", f"sub {glyph_class(leftover)} by NULL;"))
    letters = [name for name in font.glyph_order if name not in set(marks)]
    classes = f"table GDEF {{\nGlyphClassDef {glyph_class(letters)},, {glyph_class(marks)},;\n}} GDEF;"
    nearby = f"@waiting = {glyph_class(waiting())};"
    closing = [f"pos hidden.{count} <0 0 {-count * space} 0>;" for count in range(1, SPACES + 1)]
    return "\n".join(
        [nearby, classes, *text.values(), feature("calt", *passes), feature("kern", lookup("close", *closing))]
    )


def glyph_order_key(name):
    """Where a working glyph goes in the font.

    A lookup that asks about a square sees everything in BY_SQUARE for that square. Browsers skip
    the rest about twice as fast when those are all next to each other.
    """
    if name in WAITING:
        return ("", [-1, WAITING[name], 0], name)
    kind, *parts = name.split(".")
    places = {square: index for index, square in enumerate(SQUARES)}
    places |= {content: index for index, content in enumerate(["0", *PIECES, *"Kh Rh kh rh".split()])}
    numbers = [int(part) if part.isdigit() else places.get(part, 0) for part in parts]
    if kind in BY_SQUARE and parts:
        square = numbers.pop(1 if kind == "walk" else 0)
        return ("", [square, BY_SQUARE.index(kind), *numbers, 0][:3], name)
    if kind == "met":  # by piece, then square
        numbers.reverse()
    return (kind, [*numbers, 0, 0, 0][:3], name)


def build():
    font = Font(
        "Chess Mono PGN",
        "Type the moves of a game and see the board.",
        PALETTES,
        tables=("GSUB", "GPOS", "GDEF"),
        letters=[*LATIN, *NAMES],
    )
    draw(font)
    font.rules.append(rules(font, font.width(font.glyph(" "))))
    return font
