"""Geist Chess PGN: type the moves of a game and see where it's got to.

movetext.py finds the moves, replay.py plays them, and this file draws the last board and puts the
font together.
"""

import re

from chess import (
    BOARD,
    LAST,
    PALETTES,
    PIECES,
    SQUARE,
    boxes,
    draw_piece,
    draw_squares,
    outline,
)
from font import Font
from movetext import Parser
from replay import CONTENTS, FILES, RANKS, SQUARES, Replay, at, waiting
from rules import feature, glyph_class, lookup, seeing, swap, sweep

BY_SQUARE = ("at", "left", "passed", "look", "walk")  # what's kept together for each square
SPACES = 3  # how many hidden spaces in a row can be closed up


def draw(font):
    """One glyph for every square with every piece, each painting its own square.

    Only the last has a width, so they all start from the same place. See draw() in chess.py.
    """
    bottom = font.middle - BOARD // 2
    grid = font.put("board.grid", boxes(outline(0, 0, SQUARE, SQUARE)))
    pieces = {char: draw_piece(font, char) for char in PIECES}
    for square in SQUARES:
        file, row = FILES.index(square[0]), LAST - RANKS.index(square[1])
        x, y = file * SQUARE, bottom + (LAST - row) * SQUARE
        background = draw_squares(font, bottom, row, file, file + 1)
        for content in CONTENTS:
            plain, layers = [(grid, x, y)], list(background)
            if content in PIECES:
                side = "white" if content.isupper() else "black"
                plain.append((pieces[content]["plain"], x, y))
                layers += [
                    (font.place(pieces[content]["edge"], x, y), f"{side} edge"),
                    (font.place(pieces[content]["fill"], x, y), side),
                ]
            name = f"draw.{square}.{content}"
            font.combine(name, plain, BOARD if square == SQUARES[-1] else 0)
            font.paint(name, layers)


def drawing():
    """Keep the board after the last good move, and draw it."""
    drawn = [name.replace("at.", "draw.", 1) for name in at()]
    before = ["good", *(name for name in drawn if not name.startswith("draw.h1."))]
    return [
        # "past" is a good move with another one after it.
        seeing("last", ["good", "bad", "init"], "sub good' good by past;"),
        sweep("draw", f"sub {glyph_class(before)} [{' '.join(at())}]' by [{' '.join(drawn)}];"),
    ]


def rules(font, space):
    """Everything in the order it happens. Helpers come first, since calt only runs the passes."""
    parser, replay = Parser(font), Replay()
    replay.build()
    reading = parser.read()
    adders, finders = parser.moves()

    text = {}
    for name, body in [*replay.lookups, *reading, *adders]:
        text[name] = body
    passes = [text.pop("read"), *finders, replay.play(), *drawing(), *parser.clean_up()]
    calt = "\n".join(passes)

    # Every glyph the rules mention that isn't in the font yet is a blank one for working with.
    known = set(font.glyph_order)
    words = re.findall(r"(?<!@)\b[A-Za-z][\w.]*", re.sub(r"\blookup [\w.]+|^} [\w.]+;", "", "\n".join(
        [*text.values(), calt]), flags=re.M))  # fmt: skip
    keywords = {"sub", "by", "ignore", "rsub", "subtable", "lookupflag", "IgnoreBaseGlyphs",
                "IgnoreLigatures", "UseMarkFilteringSet"}  # fmt: skip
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
    kind, *parts = name.split(".")
    places = {square: index for index, square in enumerate(SQUARES)}
    places |= {content: index for index, content in enumerate(CONTENTS)}
    numbers = [int(part) if part.isdigit() else places.get(part, 0) for part in parts]
    if kind in BY_SQUARE and parts:
        square = numbers.pop(1 if kind == "walk" else 0)
        return ("", [square, BY_SQUARE.index(kind), *numbers, 0][:3], name)
    if kind == "met":  # by piece, then square
        numbers.reverse()
    return (kind, [*numbers, 0, 0, 0][:3], name)


def build():
    font = Font(
        "Geist Chess PGN",
        "Type the moves of a game and see the board.",
        PALETTES,
        tables=("GSUB", "GPOS", "GDEF"),
    )
    draw(font)
    font.rules.append(rules(font, font.width(font.glyph(" "))))
    return font
