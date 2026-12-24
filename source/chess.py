"""Chess Mono: type a FEN string and see the board.

A rule can't count, but a glyph can stand for a number. Every FEN character has a copy for each
place it could end up, named <glyph>.r<rank>f<file>. Rank 0 is the top one, and file is how many
files are filled once this character is done. So n.r2f3 is a knight on the third file of the third
rank. Each copy comes twice: .live while the string is still being checked, and .draw once it has
turned out to be part of a board.

A board draws a rank at a time. A slash only gets a place if the rank before it was full, so each
one is a safe place to stop. Slashes have two more copies: .end for the last one in a board that
isn't finished, and .bare for one with nothing but 8s before it, which could just be a date.
"""

from typing import NamedTuple

from fontTools.pens.ttGlyphPen import TTGlyphPen

import icons
from font import Font
from rules import feature, glyph_class, lookup

PIECES = "PNBRQKpnbrqk"
DIGITS = "12345678"
SIZE = 8  # ranks, and files
LAST = SIZE - 1

SQUARE = icons.ICON_SIZE  # the board is eight of these across, so 4.8 em
BOARD = SIZE * SQUARE
GRID = 12  # the line inside each square's edge, where colour isn't supported
BLEED = 24  # how far a square runs on under the next ones, so no seam shows between them

WHITE_EDGE = 34  # how far a white piece's dark outline reaches past it
BLACK_EDGE = 20  # and a black piece's light rim

PALETTES = [
    {  # for light pages
        "light square": "#ebecd0",
        "dark square": "#739552",
        "white": "#ffffff",
        "white edge": "#302e2b",
        "black": "#302e2b",
        "black edge": "#f7f7f2",
    },
    {  # for dark pages, a little dimmer
        "light square": "#d9dbbc",
        "dark square": "#66874a",
        "white": "#ffffff",
        "white edge": "#262421",
        "black": "#262421",
        "black edge": "#f0f0e6",
    },
]


class Step(NamedTuple):
    """One character of a FEN string, somewhere it's allowed to be."""

    char: str
    glyph: str
    rank: int
    before: int  # files filled before it
    after: int  # and once it's done

    @property
    def live(self):
        return f"{self.glyph}.r{self.rank}f{self.after}.live"

    @property
    def draw(self):
        return f"{self.glyph}.r{self.rank}f{self.after}.draw"

    @property
    def end(self):
        return f"{self.glyph}.r{self.rank}f{self.after}.end"

    @property
    def bare(self):
        return f"{self.glyph}.r{self.rank}f{self.after}.bare"

    @property
    def is_first(self):
        return self.rank == 0 and self.before == 0

    @property
    def is_last(self):
        return self.rank == LAST and self.after == SIZE


def every_step(font):
    steps = []
    for rank in range(SIZE):
        for char in PIECES:
            steps += [Step(char, font.glyph(char), rank, file, file + 1) for file in range(SIZE)]
        for char in DIGITS:
            files = range(SIZE - int(char) + 1)
            steps += [Step(char, font.glyph(char), rank, file, file + int(char)) for file in files]
        if rank > 0:
            steps.append(Step("/", font.glyph("/"), rank, SIZE, 0))
    return steps


# Drawing


def draw(font, steps):
    """Everything is drawn from where the board starts.

    Only the last glyph drawn has a width, so they all start from the same place. Each glyph paints its
    own squares, and never relies on one glyph being on top of another: browsers that draw text on
    the GPU can paint big glyphs after small ones, whatever order they were typed in.
    """
    bottom = font.middle - BOARD // 2
    grid = font.put("board.grid", boxes(outline(0, 0, SQUARE, SQUARE)))
    pieces = {char: draw_piece(font, char) for char in PIECES}
    squares = {}

    for step in steps:
        font.combine(step.live, [], font.width(step.glyph))

        y = bottom + (LAST - step.rank) * SQUARE
        plain = [(grid, file * SQUARE, y) for file in range(step.before, step.after)]
        layers = []
        if step.char != "/":
            place = (step.rank, step.before, step.after)
            if place not in squares:
                squares[place] = draw_squares(font, bottom, *place)
            layers += squares[place]
        if step.char in PIECES:
            x = step.before * SQUARE
            piece = pieces[step.char]
            side = "white" if step.char.isupper() else "black"
            plain.append((piece["plain"], x, y))
            layers += [
                (font.place(piece["edge"], x, y), f"{side} edge"),
                (font.place(piece["fill"], x, y), side),
            ]
        font.combine(step.draw, plain, BOARD if step.is_last else 0)
        if layers:
            font.paint(step.draw, layers)
        if step.char == "/":
            font.combine(step.end, [], BOARD)
            font.combine(step.bare, [], font.width(step.glyph))


def draw_squares(font, bottom, rank, start, end):
    """Layers for some squares in a row: one strip, then the dark squares on top of it."""
    top = bottom + (SIZE - rank) * SQUARE
    low = top - SQUARE - (BLEED if rank < LAST else 0)

    def strip(first, last):
        bleed = BLEED if last == end < SIZE else 0
        return (first * SQUARE, low, last * SQUARE + bleed, top)

    name = f"board.r{rank}f{start}to{end}"
    dark = [file for file in range(start, end) if (rank + file) % 2]
    layers = []
    if len(dark) < end - start:
        layers.append((font.put(f"{name}.light", boxes([strip(start, end)])), "light square"))
    if dark:
        shape = boxes([strip(file, file + 1) for file in dark])
        layers.append((font.put(f"{name}.dark", shape), "dark square"))
    return layers


def outline(left, bottom, right, top):
    """Four thin boxes around the inside of a square."""
    return [
        (left, bottom, left + GRID, top),
        (right - GRID, bottom, right, top),
        (left + GRID, bottom, right - GRID, bottom + GRID),
        (left + GRID, top - GRID, right - GRID, top),
    ]


def boxes(corners):
    """A glyph made of boxes, each one (left, bottom, right, top)."""
    pen = TTGlyphPen(None)
    for left, bottom, right, top in corners:
        pen.moveTo((left, bottom))
        pen.lineTo((left, top))
        pen.lineTo((right, top))
        pen.lineTo((right, bottom))
        pen.closePath()
    return pen.glyph()


def draw_piece(font, char):
    """A piece's two layers, and what shows without colour: hollow for white, solid for black."""
    icon = icons.load(char)
    is_white = char.isupper()
    edge = icons.grown(icon.body, WHITE_EDGE if is_white else BLACK_EDGE)
    plain = icons.without(edge, icon.fill) if is_white else icon.fill
    return {
        "edge": font.put(f"piece.{char}.edge", icons.glyph(edge)),
        "fill": font.put(f"piece.{char}.fill", icons.glyph(icon.fill)),
        "plain": font.put(f"piece.{char}.plain", icons.glyph(plain)),
    }


# Rules


def rules(font, steps):
    """Check the string going forwards, then turn it into a board going backwards."""
    live = [step.live for step in steps]
    drawn = [step.draw for step in steps]
    ends = [step for step in steps if step.is_last]
    slashes = [step for step in steps if step.char == "/"]
    bare = [step.bare for step in slashes]
    stops = [step.end for step in slashes]
    end = glyph_class(step.live for step in ends)
    word = glyph_class([*font.letters_and_digits(), font.glyph("/")])

    return feature(
        "calt",
        lookup("chessTrack", *track(steps), *start(font, steps)),
        lookup(
            "chessEnd",
            f"ignore sub {end}' {word};",
            f"sub {end}' by {glyph_class(step.draw for step in ends)};",
        ),
        lookup("chessBare", *find_bare(steps, slashes)),
        # From the end: anything before a drawn character is drawn too. If nothing has been drawn
        # yet, the first slash this meets is where the finished ranks stop.
        lookup(
            "chessBack",
            f"rsub {glyph_class(live + bare)}' {glyph_class(drawn + stops)}"
            f" by [{' '.join(drawn + [step.draw for step in slashes])}];",
            f"rsub {glyph_class(step.live for step in slashes)}' by {glyph_class(stops)};",
        ),
        # Anything left over isn't in a finished rank, so it goes back to being plain letters.
        lookup(
            "chessTidy",
            f"sub [{' '.join(live + bare)}]"
            f" by [{' '.join(step.glyph for step in [*steps, *slashes])}];",
        ),
    )


def track(steps):
    """Each character reads where the one before it got to, and carries on from there.

    This has to stay in one lookup, because each step reads what the last one just made.
    """
    found = []
    for rank in range(SIZE):
        for file in range(SIZE + 1):
            here = [step for step in steps if (step.rank, step.after) == (rank, file)]
            if file == SIZE:
                following = [step for step in steps if step.char == "/" and step.rank == rank + 1]
                found += carry_on(here, following)
                continue
            following = [step for step in steps if (step.rank, step.before) == (rank, file)]
            found += carry_on(here, [step for step in following if step.char in PIECES])
            not_digits = [step for step in here if step.char not in DIGITS]
            found += carry_on(not_digits, [step for step in following if step.char in DIGITS])
    return found


def find_bare(steps, slashes):
    """Mark each slash that has only 8s before it. 8/10 and 8/8/2026 shouldn't draw empty ranks."""
    eights = {step.rank: step.live for step in steps if step.char == "8"}
    found = []
    for step in slashes:
        before = f"{slashes[step.rank - 2].bare} " if step.rank > 1 else ""
        found.append(f"sub {before}{eights[step.rank - 1]} {step.live}' by {step.bare};")
    return found


def carry_on(here, following):
    if not here or not following:
        return []
    return [f"sub {glyph_class(step.live for step in here)} {becomes(following)};"]


def start(font, steps):
    """The first character of a board. It can't be in the middle of a word, a path or a link."""
    first = [step for step in steps if step.is_first]
    before = [*font.letters_and_digits(), *font.glyphs("/-_."), *(step.live for step in steps)]
    return [
        f"ignore sub {glyph_class(before)} {glyph_class(step.glyph for step in first)}';",
        f"sub {becomes(first)};",
    ]


def becomes(steps):
    """The end of a rule that moves any of these characters to its step."""
    typed = glyph_class(step.glyph for step in steps)
    return f"{typed}' by {glyph_class(step.live for step in steps)}"


def build():
    font = Font("Chess Mono FEN", "Type a FEN string and see the board.", PALETTES)
    steps = every_step(font)
    draw(font, steps)
    font.rules.append(rules(font, steps))
    return font
