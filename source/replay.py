"""Plays through a game of chess with substitution rules.

Every move has a block of cells after it (see block()). One lookup, "play", goes along the line and
puts each cell through a list of smaller lookups. A cell can read anything to its left, including
what earlier cells have just become, so one set of rules plays every move, however long the game.

There's no board being updated. There's a list of what was put where: at.e4.N means "a white knight
is on e4 now". To find out what's on e4, look back for the last glyph that says anything about e4.
A lookup can be told to see only some glyphs, so that takes one step however far back it is.

    at.<square>.<piece>     what's on a square now, or 0 for nothing
    left.<square>           a piece has just moved away from here
    walk.<way>.<square>     a cell walking across the board, about to look at this square
    met.<square>.<piece>    where a walk ended, and what it ran into
    to.<square>             where this move goes
    fromFile, fromRank      a hint about where it's from, as in Nbd2 and R1e2
    pin.<square>.<line>     a piece that can't leave this line, or its king could be taken
    fail                    something is wrong with this move
    good, bad               whether the game is still legal after this move
"""

import rules
from rules import glyph_class, run, swap, sweep

FILES = "abcdefgh"
RANKS = "12345678"
SQUARES = [file + rank for rank in reversed(RANKS) for file in FILES]  # a8 to h1
START = {
    **{file + "8": piece for file, piece in zip(FILES, "rnbqkbnr")},
    **{file + "7": "p" for file in FILES},
    **{file + "2": "P" for file in FILES},
    **{file + "1": piece for file, piece in zip(FILES, "RNBQKBNR")},
}
PIECES = "PNBRQKpnbrqk"
CONTENTS = "0" + PIECES
SIDES = "WB"

# Ways to walk: eight directions, clockwise from north, then the eight knight's jumps.
WAYS = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
WAYS += [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
LINES, JUMPS = range(8), range(8, 16)
NORTH, SOUTH = 0, 4
FARTHEST = 7  # squares from one side of the board to the other

RIGHTS = {"K": ("e1", "h1"), "Q": ("e1", "a1"), "k": ("e8", "h8"), "q": ("e8", "a8")}


def beside(square, way):
    """The next square that way, or None at the edge."""
    across, up = WAYS[way]
    file, rank = FILES.index(square[0]) + across, RANKS.index(square[1]) + up
    return FILES[file] + RANKS[rank] if 0 <= file < 8 and 0 <= rank < 8 else None


def coloured(pieces, side):
    return pieces.upper() if side == "W" else pieces.lower()


def other(side):
    return "B" if side == "W" else "W"


def seeing(name, glyphs, *lines):
    """A lookup that only sees these glyphs, and a few still to come. See Replay."""
    return rules.seeing(name, [*glyphs, "@waiting"], *lines)


# The cells


def kinds():
    """Every kind of move. x is a capture, and a letter after a P is what the pawn becomes."""
    pieces = [piece + takes for piece in "NBRQK" for takes in ("", "x")]
    pawns = ["P" + takes + becomes for takes in ("", "x") for becomes in ("", *"NBRQ")]
    return [*pieces, *pawns, "OO", "OOO"]


def seekers(kind, side):
    """The ways to look, from where a piece is going, to find where it could have come from."""
    straight, slanted = LINES[::2], LINES[1::2]
    if kind[0] == "P":
        back = SOUTH if side == "W" else NORTH
        return [(back - 1) % 8, back + 1] if "x" in kind else [back]
    return {"N": JUMPS, "B": slanted, "R": straight, "Q": LINES, "K": LINES}[kind[0]]


def block(kind, side):
    """The cells for one move, in the order they're worked out."""
    attacks = [f"king{side}", *(f"danger{side}.{way}" for way in (*LINES, *JUMPS))]
    if kind.startswith("O"):
        return ["maybe", "head", *castle(kind, side), *attacks, "tail"]
    cells = ["to", "fromFile", "fromRank", "maybe", "head"]
    takes = "takes" if "x" in kind else "quiet"
    cells.append(f"pawnTakes{side}" if kind == "Px" else f"{takes}{side}")
    if kind[0] in "NBRQ":
        cells.append(f"king{side}")
        for way in LINES:
            cells += [f"shield{side}.{way}", f"pinner{side}.{way}"]
    cells += [f"seek{side}{kind[0]}.{way}" for way in seekers(kind, side)]
    becomes = kind[1:].removeprefix("x") if kind[0] == "P" else ""
    cells.append(f"put.{coloured(becomes or kind[0], side)}")
    if kind == "P":
        cells.append(f"passing{side}")
    return [*cells, *attacks, "tail"]


def castle(kind, side):
    """Castling has no choices to make, so its squares are written out."""
    rank = "1" if side == "W" else "8"
    right = coloured("K" if kind == "OO" else "Q", side)
    between, across = ("fg", "f") if kind == "OO" else ("bcd", "d")
    rook, king = ("h", "g") if kind == "OO" else ("a", "c")
    cells = [f"may.{right}", *(f"clear.{file}{rank}" for file in between)]
    for file in ("e", across):
        cells += [f"safe{side}.{file}{rank}.{way}" for way in castle_dangers(file + rank)]
    return [
        *cells,
        f"left.e{rank}",
        f"at.{king}{rank}.{coloured('K', side)}",
        f"left.{rook}{rank}",
        f"at.{across}{rank}.{coloured('R', side)}",
    ]


def castle_dangers(square):
    return [way for way in (*LINES, *JUMPS) if beside(square, way)]


def tail():
    """The end of every block: can each side still castle, was the move legal, and the board.

    The whole board is written out again each time, so nothing ever has to look back very far.
    """
    return [*(f"right.{right}" for right in RIGHTS), "check", *each("look")]


def opening():
    """What comes before the first move."""
    board = [f"at.{square}.{START.get(square, '0')}" for square in SQUARES]
    return ["init", *board, *(f"right.{right}.y" for right in RIGHTS)]


# Groups of glyphs


def at(squares=SQUARES, contents=CONTENTS):
    return [f"at.{square}.{content}" for square in squares for content in contents]


def met(contents, squares=SQUARES):
    return [f"met.{square}.{content}" for square in squares for content in contents]


def each(prefix):
    return [f"{prefix}.{square}" for square in SQUARES]


def on_file(prefix, file):
    return [f"{prefix}.{file}{rank}" for rank in RANKS]


def on_rank(prefix, rank):
    return [f"{prefix}.{file}{rank}" for file in FILES]


def walks():
    return [(way, square) for square in SQUARES for way in range(16) if beside(square, way ^ 4
            if way in LINES else 8 + (way + 4) % 8)]  # fmt: skip


def walk(way, square):
    """Leave this square, unless it's at the edge and there's nowhere to go."""
    following = beside(square, way)
    return f"walk.{way}.{following}" if following else "done"


def straight_lines():
    """Every line across the board: its number, which is the way it goes, and its squares."""
    for way in range(4):
        for square in SQUARES:
            if beside(square, way + 4):
                continue
            line = [square]
            while following := beside(line[-1], way):
                line.append(following)
            yield way, line


# The lookups


def waiting():
    """Some cells that are never far ahead of the one "play" has got to. See Replay."""
    return ["check", *(f"look.h{rank}" for rank in RANKS)]


class Replay:
    """The "play" lookup, and the smaller ones that it's made of.

    Every one that skips glyphs can also see a few of the cells still to come. Browsers peek at the
    next glyph a lookup can see before they try its rules, and without one close by they'd search
    the rest of the game, every time. Chromium gives up on the text if that takes too long.
    """

    def __init__(self):
        self.lookups = []  # (name, text), each one after the ones it uses
        self.actions = {}  # {cell: the lookups it goes through}

    def add(self, name, text):
        self.lookups.append((name, text))

    def build(self):
        self.reading()
        self.walking()
        self.finding()
        self.pinning()
        self.checking()
        self.recording()
        self.plan()

    def reading(self):
        """Asking what's on a square."""
        starts = [f"go.{way}" for way in range(16)]
        for square in SQUARES:
            pairs = [(f"go.{way}", walk(way, square)) for way in range(16)]
            pairs += [(f"put.{piece}", f"at.{square}.{piece}") for piece in PIECES]
            pairs += [("look", f"look.{square}"), ("kingHere", f"king.{square}")]
            pairs += [(f"pinned.{line}", f"maybePin.{square}.{line}") for line in range(4)]
            self.add(f"place.{square}", sweep(f"place.{square}", swap(pairs)))

        starters = [*starts, "look", *(f"put.{piece}" for piece in PIECES)]
        self.place("fromTo", starters, {square: f"to.{square}" for square in SQUARES})
        self.place("fromKing", starts, {square: f"king.{square}" for square in SQUARES})
        for side in SIDES:
            king = coloured("K", side)
            kings = {square: f"at.{square}.{king}" for square in SQUARES}
            self.place(f"findKing{side}", ["kingHere"], kings, "good", "bad", "init")

        walking = [f"walk.{way}.{square}" for way, square in walks()]
        self.add("onward", sweep("onward", swap([
            *((f"walk.{way}.{square}", walk(way, square) if way in LINES else "done")
              for way, square in walks()),
            *zip(each("look"), at(contents="0")),
        ])))  # fmt: skip
        for piece in PIECES:
            stops = [f"met.{square}.{piece}" for _, square in walks()]
            self.add(f"meet.{piece}", sweep(f"meet.{piece}",
                swap([*zip(walking, stops), *zip(each("look"), at(contents=piece))])))  # fmt: skip

        reachable = {square: [f"look.{square}"] for square in SQUARES}
        for way, square in walks():
            reachable[square].append(f"walk.{way}.{square}")
        for square, cells in reachable.items():
            empty = [f"at.{square}.0", f"left.{square}"]
            if square[1] in "45":
                empty.append(f"passed.{square}")
            seen = [*at([square]), *empty, *cells]
            lines = [run(cells, "onward", before=glyph_class(empty))]
            for side in SIDES:  # in two steps, so there are fewer rules to try
                own, name = coloured("PNBRQK", side), f"ask{side}.{square}"
                which = [run(cells, f"meet.{p}", before=f"at.{square}.{p}") for p in own]
                self.add(name, seeing(name, seen, *which))
                lines.append(run(cells, name, before=glyph_class(at([square], own))))
            self.add(f"ask.{square}", seeing(f"ask.{square}", seen, *lines))
        self.add("step", sweep("step", *(run(cells, f"ask.{s}") for s, cells in reachable.items())))

    def place(self, name, cells, marks, *stops):
        """Move these cells to wherever the nearest of these marks is: first its rank, then file."""
        seen = [*marks.values(), *cells, *stops]
        ranks = []
        for rank in RANKS:
            row = [square for square in marks if square[1] == rank]
            files = [run(cells, f"place.{square}", before=marks[square]) for square in row]
            self.add(f"{name}.{rank}", seeing(f"{name}.{rank}", seen, *files))
            before = glyph_class(marks[square] for square in row)
            ranks.append(run(cells, f"{name}.{rank}", before=before))
        self.add(name, seeing(name, seen, *ranks))

    def walking(self):
        """Getting a cell ready to walk, and tidying it away afterwards."""
        pairs = []
        for side in SIDES:
            pairs += [(f"shield{side}.{way}", f"go.{way}") for way in LINES]
            pairs += [(f"pinner{side}.{way}", f"go.{way}") for way in LINES]
            pairs += [(f"danger{side}.{way}", f"go.{way}") for way in range(16)]
            pairs += [(f"{cell}{side}", "look") for cell in ("quiet", "takes", "pawnTakes")]
            pairs += [(f"king{side}", "kingHere")]
            for piece in "PNBRQK":
                ways = sorted({w for takes in ("", "x") for w in seekers(piece + takes, side)})
                pairs += [(f"seek{side}{piece}.{way}", f"go.{way}") for way in ways]
            for square, way in self.castle_checks(side):
                pairs.append((f"safe{side}.{square}.{way}", walk(way, square)))
            rank = "1" if side == "W" else "8"
            pairs += [(f"clear.{file}{rank}", f"look.{file}{rank}") for file in "bcdfg"]
        self.add("ready", sweep("ready", swap(pairs)))
        used = [*(f"walk.{way}.{square}" for way, square in walks())]
        used += [f"go.{way}" for way in range(16)]
        self.add("rest", sweep("rest", f"sub {glyph_class(used)} by done;"))

    def castle_checks(self, side):
        rank = "1" if side == "W" else "8"
        return [(f + rank, way) for f in "edf" for way in castle_dangers(f + rank)]

    def finding(self):
        """Is the piece we met the one that's moving?"""
        wrong_file = [
            f"sub fromFile.{file} "
            f"{glyph_class(c for f in FILES if f != file for c in on_file('found', f))}' by done;"
            for file in FILES
        ]
        wrong_rank = [
            f"sub fromRank.{rank} "
            f"{glyph_class(c for r in RANKS if r != rank for c in on_rank('found', r))}' by done;"
            for rank in RANKS
        ]
        found = each("found")
        files = ["fromFile", *(f"fromFile.{file}" for file in FILES)]
        ranks = ["fromRank", *(f"fromRank.{rank}" for rank in RANKS)]
        self.add("fileHint", seeing("fileHint", [*files, *found], *wrong_file))
        self.add("rankHint", seeing("rankHint", [*ranks, *found], *wrong_rank))

        for square in SQUARES:
            pins = [f"pin.{square}.{line}" for line in range(4)]
            name = f"held.{square}"
            self.add(name, seeing(name, [*pins, "head", f"found.{square}"],
                f"sub {glyph_class(pins)} found.{square}' by done;"))  # fmt: skip
        self.add("held", sweep("held", *(run([f"found.{s}"], f"held.{s}") for s in SQUARES)))
        # Two pieces that could both have moved is a mistake in the PGN.
        self.add("leave", seeing("leave", [*each("left"), "fail", "head", *found],
            f"sub {glyph_class([*each('left'), 'fail'])} {glyph_class(found)}' by fail;",
            swap(zip(found, each("left")), beside_others=True)))  # fmt: skip
        for piece in PIECES:
            self.add(f"find.{piece}", sweep(f"find.{piece}",
                swap(zip(met(piece), found))))  # fmt: skip
        for side in SIDES:
            rank = "2" if side == "W" else "7"  # it's just looked at the rank before
            way = SOUTH if side == "W" else NORTH
            cells = [f"walk.{way}.{file}{rank}" for file in FILES]
            self.add(f"double{side}", sweep(f"double{side}", run(cells, "step")))

    def pinning(self):
        """From the king, look for one of our own pieces, then past it for one that attacks.

        A pinned piece can still move along the line it's on.
        """
        for side in SIDES:
            starts = [f"go.{way}" for way in LINES]
            own = coloured("PNBRQ", side)
            self.add(f"beyond{side}", sweep(f"beyond{side}", *(
                run(starts, f"place.{s}", before=glyph_class(met(own, [s]))) for s in SQUARES
            )))  # fmt: skip
            for line in range(4):
                sliders = coloured("BQ" if line % 2 else "RQ", other(side))
                name = f"pins{side}.{line}"
                self.add(name, sweep(name, f"sub {glyph_class(met(sliders))} by pinned.{line};"))
        pinned = [f"pinned.{line}" for line in range(4)]
        self.add("mark", sweep("mark", *(
            run(pinned, f"place.{s}", before=glyph_class(met(PIECES, [s]))) for s in SQUARES
        )))  # fmt: skip
        guesses = [f"maybePin.{square}.{line}" for square in SQUARES for line in range(4)]
        pins = [f"pin.{square}.{line}" for square in SQUARES for line in range(4)]
        along = [
            f"sub {glyph_class(f'to.{s}' for s in line)} "
            f"{glyph_class(f'maybePin.{s}.{way}' for s in line)}' by done;"
            for way, line in straight_lines()
        ]
        self.add("along", seeing("along", [*each("to"), *guesses], *along, swap(zip(guesses, pins), beside_others=True)))

    def checking(self):
        """Anything that makes a move illegal."""
        full = at(contents=PIECES)
        self.add("mustBeEmpty", sweep("mustBeEmpty", f"sub {glyph_class(full)} by fail;"))
        for side in SIDES:
            enemy = other(side)
            allowed = coloured("PNBRQ", enemy)
            wrong = at(contents=[c for c in CONTENTS if c not in allowed])
            self.add(f"mustTake{side}", sweep(f"mustTake{side}",
                f"sub {glyph_class(wrong)} by fail;"))  # fmt: skip

            # En passant: the square is empty, but a pawn has just gone past it.
            rank, behind = ("6", "5") if side == "W" else ("3", "4")
            squares = [file + rank for file in FILES]
            cells = [f"empty.{square}" for square in squares]
            self.add(f"isEmpty{side}", sweep(f"isEmpty{side}",
                swap(zip(at(squares, "0"), cells))))  # fmt: skip
            self.add(f"enPassant{side}", seeing(f"enPassant{side}",
                [*(f"passing.{file}" for file in FILES), "head", *cells],
                *(f"sub passing.{f} head empty.{f}{rank}' by passed.{f}{behind};" for f in FILES),
                f"sub {glyph_class(cells)}' by fail;"))  # fmt: skip

            near = "K"
            pawn_ways = (1, 7) if side == "W" else (3, 5)
            self.add(f"near{side}", sweep(f"near{side}",
                f"sub {glyph_class(met(coloured(near, enemy)))} by fail;"))  # fmt: skip
            self.add(f"nearPawn{side}", sweep(f"nearPawn{side}",
                f"sub {glyph_class(met(coloured('KP', enemy)))} by fail;"))  # fmt: skip
            for name, pieces in {"straight": "RQ", "slanted": "BQ", "jump": "N"}.items():
                self.add(f"{name}{side}", sweep(f"{name}{side}",
                    f"sub {glyph_class(met(coloured(pieces, enemy)))} by fail;"))  # fmt: skip
            for way in range(16):
                self.actions[f"danger{side}.{way}"] = [
                    "ready", "fromKing", *self.danger(side, way, pawn_ways)
                ]  # fmt: skip
            for square, way in self.castle_checks(side):
                self.actions[f"safe{side}.{square}.{way}"] = [
                    "ready", *self.danger(side, way, pawn_ways)
                ]  # fmt: skip

    def danger(self, side, way, pawn_ways):
        """Look one way from the king. Anything that could take it there is a fail."""
        if way in JUMPS:
            return ["step", f"jump{side}", "rest"]
        near = f"nearPawn{side}" if way in pawn_ways else f"near{side}"
        far = f"slanted{side}" if way % 2 else f"straight{side}"
        return ["step", near, *["step"] * (FARTHEST - 1), far, "rest"]

    def recording(self):
        """What the next moves need to know."""
        for right, (king, rook) in RIGHTS.items():
            name, cell = f"keep.{right}", f"right.{right}"
            lost = [f"left.{king}", f"left.{rook}", f"to.{rook}", f"{cell}.n"]
            self.add(name, seeing(name, [*lost, f"{cell}.y", cell],
                f"sub {glyph_class(lost)} {cell}' by {cell}.n;",
                f"sub {cell}' by {cell}.y;"))  # fmt: skip
            self.actions[cell] = [name]
            name = f"allowed.{right}"
            self.add(name, seeing(name, [f"{cell}.y", f"{cell}.n", f"may.{right}"],
                f"sub {cell}.y may.{right}' by done;",
                f"sub may.{right}' by fail;"))  # fmt: skip
            self.actions[f"may.{right}"] = [name]

        for side in SIDES:
            start, end = ("2", "4") if side == "W" else ("7", "5")
            name = f"passing{side}"
            self.add(name, seeing(name, [*each("left"), *each("to"), name],
                *(f"sub to.{f}{end} left.{f}{start} {name}' by passing.{f};" for f in FILES),
                f"sub {name}' by done;"))  # fmt: skip
            self.actions[name] = [name]

        self.add("wasBad", seeing("wasBad", ["good", "bad", "init", "check"],
            "sub bad check' by bad;"))  # fmt: skip
        self.add("anyFail", seeing("anyFail", ["fail", "head", "check"],
            "sub fail check' by bad;"))  # fmt: skip
        self.add("noPiece", seeing("noPiece", [*each("left"), "head", "check"],
            "sub head check' by bad;"))  # fmt: skip
        self.add("isGood", sweep("isGood", "sub check by good;"))
        self.actions["check"] = ["wasBad", "anyFail", "noPiece", "isGood"]

    def plan(self):
        """What each cell does, in order."""
        for side in SIDES:
            look = ["ready", "fromTo", "step"]
            self.actions[f"quiet{side}"] = [*look, "mustBeEmpty"]
            self.actions[f"takes{side}"] = [*look, f"mustTake{side}"]
            self.actions[f"pawnTakes{side}"] = [
                *look, f"isEmpty{side}", f"enPassant{side}", f"mustTake{side}"
            ]  # fmt: skip
            self.actions[f"king{side}"] = ["ready", f"findKing{side}"]
            for way in LINES:
                walk_on = ["step"] * FARTHEST
                self.actions[f"shield{side}.{way}"] = ["ready", "fromKing", *walk_on, "rest"]
                self.actions[f"pinner{side}.{way}"] = [
                    "ready", f"beyond{side}", *walk_on[1:], "rest",
                    f"pins{side}.{way % 4}", "mark", "along",
                ]  # fmt: skip
            for piece in "PNBRQK":
                walk_on = ["step"] * (FARTHEST if piece in "BRQ" else 1)
                for way in sorted({w for t in ("", "x") for w in seekers(piece + t, side)}):
                    far = [f"double{side}"] if piece == "P" and way in (NORTH, SOUTH) else []
                    self.actions[f"seek{side}{piece}.{way}"] = [
                        "ready", "fromTo", *walk_on, *far, "rest",
                        f"find.{coloured(piece, side)}", "fileHint", "rankHint", "held", "leave",
                    ]  # fmt: skip
        for piece in PIECES:
            self.actions[f"put.{piece}"] = ["fromTo"]
        for rank in "18":
            for file in "bcdfg":
                self.actions[f"clear.{file}{rank}"] = ["ready", "step", "mustBeEmpty"]
        for square in SQUARES:
            self.actions[f"look.{square}"] = ["step"]

    def play(self):
        """The one pass that plays the whole game."""
        return sweep("play", *(run([cell], *steps) for cell, steps in self.actions.items()))
