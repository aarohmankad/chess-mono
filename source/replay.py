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
    seen.<square>           a piece that could be the one that's moving
    pin.<square>.<line>     a piece that can't leave this line, or its king could be taken
    fail                    something is wrong with this move
    good, bad               whether the game is still legal after this move
    gone                    a cell that's finished with, and about to be deleted

Browsers limit how much looking back a font can do. Chromium counts every glyph that's skipped, and
allows about 4000 for each character of text. After that it stops, and nothing is drawn. So most of
the choices here are about leaving few glyphs behind, and trying few rules.
"""

import rules
from rules import glyph_class, run, swap, sweep

FILES = "abcdefgh"
RANKS = "12345678"
SQUARES = [file + rank for rank in reversed(RANKS) for file in FILES]  # a8 to h1
PIECES = "PNBRQKpnbrqk"
HOME = {"e1": "Kh", "a1": "Rh", "h1": "Rh", "e8": "kh", "a8": "rh", "h8": "rh"}  # never moved
START = {
    **{file + "8": piece for file, piece in zip(FILES, "rnbqkbnr")},
    **{file + "7": "p" for file in FILES},
    **{file + "2": "P" for file in FILES},
    **{file + "1": piece for file, piece in zip(FILES, "RNBQKBNR")},
    **HOME,
}
SIDES = "WB"

# Ways to walk: eight directions, clockwise from north, then the eight knight's jumps.
WAYS = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
WAYS += [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
LINES, JUMPS = range(8), range(8, 16)
NORTH, SOUTH = 0, 4
FARTHEST = 7  # squares from one side of the board to the other
PARTS = 8  # each move writes out an eighth of the board again. More than that runs out of steps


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
    """A lookup that only sees these glyphs, and the cells still to come. See Replay."""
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
    cells += [f"seek{side}{kind[0]}.{way}" for way in seekers(kind, side)]
    cells.append("only")
    if kind[0] in "NBRQ":  # if there's more than one, all but one had better be pinned
        cells.append(f"pinKing{side}")
        for way in LINES:
            cells += [f"shield{side}.{way}", f"pinner{side}.{way}"]
        cells += [f"again{side}{kind[0]}.{way}" for way in seekers(kind, side)]
    becomes = kind[1:].removeprefix("x") if kind[0] == "P" else ""
    cells.append(f"put.{coloured(becomes or kind[0], side)}")
    if kind == "P":
        cells.append(f"passing{side}")
    return [*cells, *attacks, "tail"]


def castle(kind, side):
    """Castling has no choices to make, so its squares are written out."""
    rank = "1" if side == "W" else "8"
    between, across = ("fg", "f") if kind == "OO" else ("bcd", "d")
    rook, king = ("h", "g") if kind == "OO" else ("a", "c")
    cells = [f"home.e{rank}", f"home.{rook}{rank}"]
    cells += [f"clear.{file}{rank}" for file in between]
    for file in ("e", across):
        cells += [f"safe{side}.{file}{rank}.{way}" for way in castle_dangers(file + rank)]
    return [*cells, *castled(side, f"e{rank}", king), *castled(side, f"{rook}{rank}", across)]


def castled(side, start, file):
    """The king or rook leaves its square, and appears on another one."""
    piece = coloured("K" if start[0] == "e" else "R", side)
    return [f"castle.left.{start}", f"castle.at.{file}{start[1]}.{piece}"]


def castle_dangers(square):
    return [way for way in (*LINES, *JUMPS) if beside(square, way)]


def tail(part):
    """The end of a block: was the move legal? Then part of the board again.

    The parts take turns, so that nothing ever has to look back more than a few moves.
    """
    return ["check", *(f"look.{square}" for square in SQUARES[part::PARTS])]


def opening():
    """What comes before the first move."""
    return ["init", *(f"at.{square}.{START.get(square, '0')}" for square in SQUARES)]


def waiting():
    """Every cell that "play" hasn't got to yet. None of them look like this afterwards."""
    found = {cell for kind in kinds() for side in SIDES for cell in block(kind, side)}
    found -= {"to", "fromFile", "fromRank", "maybe", "head", "tail"}
    return sorted(found | {"check", *each("look")})


# Groups of glyphs


def contents(square):
    """Everything that can be on a square."""
    return ["0", *PIECES, *([HOME[square]] if square in HOME else [])]


def at(squares=SQUARES, only=None):
    """What's on these squares, or just some pieces. An unmoved rook is still a rook."""
    return [
        f"at.{square}.{content}"
        for square in squares
        for content in contents(square)
        if only is None or content[0] in only
    ]


def met(pieces, squares=SQUARES):
    return [f"met.{square}.{piece}" for square in squares for piece in pieces]


def each(prefix, squares=SQUARES):
    return [f"{prefix}.{square}" for square in squares]


def on_file(prefix, file):
    return [f"{prefix}.{file}{rank}" for rank in RANKS]


def on_rank(prefix, rank):
    return [f"{prefix}.{file}{rank}" for file in FILES]


def walks():
    """Every (way, square) where a walk can be heading."""
    return [
        (way, square)
        for square in SQUARES
        for way in range(16)
        if any(beside(start, way) == square for start in SQUARES)
    ]


def walk(way, square):
    """Leave this square, unless it's at the edge and there's nowhere to go."""
    following = beside(square, way)
    return f"walk.{way}.{following}" if following else "gone"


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


class Replay:
    """The "play" lookup, and the smaller ones that it's made of.

    Every one that skips glyphs can also see the cells still to come. Browsers peek at the next
    glyph a lookup can see before they try its rules, and without one close by they'd search the
    rest of the game, every time.
    """

    def __init__(self):
        self.lookups = []  # (name, text), each one after the ones it uses
        self.actions = {}  # {cell: the lookups it goes through}

    def add(self, name, text):
        self.lookups.append((name, text))

    def build(self):
        self.asking()
        self.placing()
        self.starting()
        self.finding()
        self.pinning()
        self.checking()
        self.castling()
        self.recording()

    def asking(self):
        """What's on a square? Take one step of a walk, or write the square out again."""
        walking = [f"walk.{way}.{square}" for way, square in walks()]
        onward = [walk(way, square) if way in LINES else "gone" for way, square in walks()]
        self.add("onward", sweep("onward",
            swap([*zip(walking, onward), *((f"look.{s}", f"at.{s}.0") for s in SQUARES)])))  # fmt: skip
        for content in (*PIECES, *dict.fromkeys(HOME.values())):
            stops = [f"met.{square}.{content[0]}" for _, square in walks()]
            looks = [
                (f"look.{s}", f"at.{s}.{content}") for s in SQUARES if content in contents(s)
            ]
            self.add(f"meet.{content}", sweep(f"meet.{content}",
                swap([*zip(walking, stops), *looks])))  # fmt: skip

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
                own = [c for c in contents(square) if c != "0" and c[0] in coloured("PNBRQK", side)]
                name = f"ask{side}.{square}"
                which = [run(cells, f"meet.{c}", before=f"at.{square}.{c}") for c in own]
                self.add(name, seeing(name, seen, *which))
                before = glyph_class(f"at.{square}.{content}" for content in own)
                lines.append(run(cells, name, before=before))
            self.add(f"ask.{square}", seeing(f"ask.{square}", seen, *lines))
        self.add("step", sweep("step", *(run(cells, f"ask.{s}") for s, cells in reachable.items())))
        for square in SQUARES:
            self.actions[f"look.{square}"] = ["step"]

    def placing(self):
        """Moving a cell to the square that another glyph is about."""
        starts = [f"go.{way}" for way in range(16)]
        for square in SQUARES:
            pairs = [(f"go.{way}", walk(way, square)) for way in range(16)]
            pairs += [(f"put.{piece}", f"at.{square}.{piece}") for piece in PIECES]
            pairs += [("look", f"look.{square}"), ("kingHere", f"king.{square}")]
            pairs += [("only", f"left.{square}")]
            pairs += [(f"pinned.{line}", f"maybePin.{square}.{line}") for line in range(4)]
            self.add(f"place.{square}", sweep(f"place.{square}", swap(pairs)))
        puts = [f"put.{piece}" for piece in PIECES]
        self.place("fromTo", [*starts, "look", *puts], each("to"))
        self.place("fromKing", starts, each("king"))
        for side in SIDES:
            king = coloured("K", side)
            self.place(f"findKing{side}", ["kingHere"], [at([s], king) for s in SQUARES], "init")

    def place(self, name, cells, marks, *stops, before=""):
        """Move these cells to wherever the nearest of these marks is: first its rank, then file."""
        marks = [[mark] if isinstance(mark, str) else mark for mark in marks]
        seen = [*(glyph for mark in marks for glyph in mark), *cells, *stops]
        ranks = []
        for start in range(0, len(SQUARES), len(FILES)):
            row = slice(start, start + len(FILES))
            files = [
                run(cells, f"place.{square}", before=glyph_class(mark))
                for square, mark in zip(SQUARES[row], marks[row])
            ]
            part = f"{name}.{SQUARES[start][1]}"
            self.add(part, seeing(part, seen, *files))
            whole = glyph_class(glyph for mark in marks[row] for glyph in mark)
            ranks.append(run(cells, part, before=f"{before} {whole}"))
        self.add(name, seeing(name, seen, *ranks))

    def starting(self):
        """Getting a cell ready, and clearing it away afterwards."""
        pairs = []
        for side in SIDES:
            pairs += [(f"danger{side}.{way}", f"go.{way}") for way in range(16)]
            pairs += [(f"{cell}{side}", "look") for cell in ("quiet", "takes", "pawnTakes")]
            pairs += [(f"king{side}", "kingHere")]
            for piece in "PNBRQK":
                ways = sorted({w for takes in ("", "x") for w in seekers(piece + takes, side)})
                pairs += [(f"seek{side}{piece}.{way}", f"go.{way}") for way in ways]
            rank = "1" if side == "W" else "8"
            for file in "edf":
                for way in castle_dangers(file + rank):
                    pairs.append((f"safe{side}.{file}{rank}.{way}", walk(way, file + rank)))
            pairs += [(f"clear.{file}{rank}", f"look.{file}{rank}") for file in "bcdfg"]
            pairs += [(f"home.{file}{rank}", f"look.{file}{rank}") for file in "eah"]
        self.add("ready", sweep("ready", swap(pairs)))

        # Pins only matter if two pieces could have moved. If not, these cells aren't needed.
        unclear = []
        for side in SIDES:
            unclear.append((f"pinKing{side}", "kingHere"))
            unclear += [(f"shield{side}.{way}", f"go.{way}") for way in LINES]
            unclear += [(f"pinner{side}.{way}", f"go.{way}") for way in LINES]
            for piece in "NBRQ":
                unclear += [(f"again{side}{piece}.{w}", f"go.{w}") for w in seekers(piece, side)]
        before, after = zip(*unclear)
        self.add("ifUnclear", seeing("ifUnclear", ["unclear", "head", *before],
            f"sub unclear [{' '.join(before)}]' by [{' '.join(after)}];",
            f"sub {glyph_class(before)}' by gone;"))  # fmt: skip

        used = [f"walk.{way}.{square}" for way, square in walks()]
        used += ["gone", "only", *(f"go.{way}" for way in range(16)), *each("found"), *met(PIECES)]
        self.add("clear", sweep("clear", f"sub {glyph_class(used)} by NULL;"))

    def finding(self):
        """Is the piece we met the one that's moving?"""
        found = each("found")
        files, ranks = [f"fromFile.{file}" for file in FILES], [f"fromRank.{r}" for r in RANKS]
        wrong_file = [
            f"sub {hint} {glyph_class(g for g in found if g[-2] != hint[-1])}' by gone;"
            for hint in files
        ]
        wrong_rank = [
            f"sub {hint} {glyph_class(g for g in found if g[-1] != hint[-1])}' by gone;"
            for hint in ranks
        ]
        self.add("fileHint", seeing("fileHint", [*files, *each("to"), *found], *wrong_file))
        self.add("rankHint", seeing("rankHint", [*ranks, *each("to"), *found], *wrong_rank))
        for piece in PIECES:
            self.add(f"find.{piece}", sweep(f"find.{piece}", swap(zip(met(piece), found))))
        self.add("notice", sweep("notice", swap(zip(found, each("seen")))))

        # One piece, and nothing wrong so far: that's the one. It leaves its square.
        self.place("isOnly", ["only"], each("seen"), "head", "fail", before="head")
        seen = glyph_class(each("seen"))
        self.add("isUnclear", seeing("isUnclear", [*each("seen"), "head", "fail", "only"],
            f"sub {seen} {seen} only' by unclear;"))  # fmt: skip
        self.actions["only"] = ["isOnly", "isUnclear", "clear"]

        for side in SIDES:
            # A pawn's first move can be two squares, if the one it's passing is empty.
            rank, way = ("2", SOUTH) if side == "W" else ("7", NORTH)
            cells = [f"walk.{way}.{file}{rank}" for file in FILES]
            self.add(f"double{side}", sweep(f"double{side}", run(cells, "step")))
            for piece in "PNBRQK":
                steps = ["step"] * (FARTHEST if piece in "BRQ" else 1)
                match = [f"find.{coloured(piece, side)}", "fileHint", "rankHint"]
                for way in sorted({w for t in ("", "x") for w in seekers(piece + t, side)}):
                    far = [f"double{side}"] if piece == "P" and way in (NORTH, SOUTH) else []
                    self.actions[f"seek{side}{piece}.{way}"] = [
                        "ready", "fromTo", *steps, *far, *match, "notice", "clear"
                    ]  # fmt: skip
                    if piece in "NBRQ":
                        self.actions[f"again{side}{piece}.{way}"] = [
                            "ifUnclear", "fromTo", *steps, *match, "held", "leave", "clear"
                        ]  # fmt: skip

    def pinning(self):
        """From the king, look for one of our own pieces, then past it for one that attacks.

        A pinned piece can still move along the line it's on.
        """
        starts, pinned = [f"go.{way}" for way in LINES], [f"pinned.{line}" for line in range(4)]
        for side in SIDES:
            own = coloured("PNBRQ", side)
            self.add(f"beyond{side}", sweep(f"beyond{side}", *(
                run(starts, f"place.{s}", before=glyph_class(met(own, [s]))) for s in SQUARES
            )))  # fmt: skip
            for line in range(4):
                sliders = coloured("BQ" if line % 2 else "RQ", other(side))
                name = f"pins{side}.{line}"
                self.add(name, sweep(name, f"sub {glyph_class(met(sliders))} by pinned.{line};"))
        self.add("mark", sweep("mark", *(
            run(pinned, f"place.{s}", before=glyph_class(met(PIECES, [s]))) for s in SQUARES
        )))  # fmt: skip
        guesses = [f"maybePin.{square}.{line}" for square in SQUARES for line in range(4)]
        pins = [f"pin.{square}.{line}" for square in SQUARES for line in range(4)]
        along = [
            f"sub {glyph_class(each('to', line))} "
            f"{glyph_class(f'maybePin.{s}.{way}' for s in line)}' by gone;"
            for way, line in straight_lines()
        ]
        self.add("along", seeing("along", [*each("to"), *guesses],
            *along, swap(zip(guesses, pins), beside_others=True)))  # fmt: skip

        for square in SQUARES:
            pins = [f"pin.{square}.{line}" for line in range(4)]
            name = f"held.{square}"
            self.add(name, seeing(name, [*pins, "head", f"found.{square}"],
                f"sub {glyph_class(pins)} found.{square}' by gone;"))  # fmt: skip
        self.add("held", sweep("held", *(run([f"found.{s}"], f"held.{s}") for s in SQUARES)))
        # Two pieces that could both have moved is a mistake in the PGN.
        found = each("found")
        self.add("leave", seeing("leave", [*each("left"), "head", *found],
            f"sub {glyph_class(each('left'))} {glyph_class(found)}' by fail;",
            swap(zip(found, each("left")), beside_others=True)))  # fmt: skip

        for side in SIDES:
            self.actions[f"pinKing{side}"] = ["ifUnclear", f"findKing{side}", "clear"]
            for way in LINES:
                # The shield stays, even if it's nothing, because the pinner looks right beside it.
                self.actions[f"shield{side}.{way}"] = ["ifUnclear", "fromKing", *["step"] * FARTHEST]
                self.actions[f"pinner{side}.{way}"] = [
                    "ifUnclear", f"beyond{side}", *["step"] * (FARTHEST - 1),
                    f"pins{side}.{way % 4}", "mark", "along", "clear",
                ]  # fmt: skip

    def checking(self):
        """Anything that makes a move illegal."""
        self.add("mustBeEmpty", sweep("mustBeEmpty",
            f"sub {glyph_class(at(only=PIECES))} by fail;"))  # fmt: skip
        for side in SIDES:
            enemy = other(side)
            wrong = at(only=[c for c in "0" + PIECES if c not in coloured("PNBRQ", enemy)])
            self.add(f"mustTake{side}", sweep(f"mustTake{side}",
                f"sub {glyph_class(wrong)} by fail;"))  # fmt: skip

            # En passant: the square is empty, but a pawn has just gone past it.
            rank, behind = ("6", "5") if side == "W" else ("3", "4")
            cells = [f"empty.{file}{rank}" for file in FILES]
            empty = [f"at.{file}{rank}.0" for file in FILES]
            self.add(f"isEmpty{side}", sweep(f"isEmpty{side}", swap(zip(empty, cells))))
            self.add(f"enPassant{side}", seeing(f"enPassant{side}",
                [*(f"passing.{file}" for file in FILES), "head", *cells],
                *(f"sub passing.{f} head empty.{f}{rank}' by passed.{f}{behind};" for f in FILES),
                f"sub {glyph_class(cells)}' by fail;"))  # fmt: skip

            look = ["ready", "fromTo", "step"]
            self.actions[f"quiet{side}"] = [*look, "mustBeEmpty"]
            self.actions[f"takes{side}"] = [*look, f"mustTake{side}"]
            self.actions[f"pawnTakes{side}"] = [
                *look, f"isEmpty{side}", f"enPassant{side}", f"mustTake{side}"
            ]  # fmt: skip
            self.actions[f"king{side}"] = ["ready", f"findKing{side}"]

            attackers = {"near": "K", "nearPawn": "KP", "straight": "RQ", "slanted": "BQ", "jump": "N"}
            for name, pieces in attackers.items():
                self.add(f"{name}{side}", sweep(f"{name}{side}",
                    f"sub {glyph_class(met(coloured(pieces, enemy)))} by fail;"))  # fmt: skip
            for way in range(16):
                self.actions[f"danger{side}.{way}"] = ["ready", "fromKing", *self.danger(side, way)]
            for file in "edf":
                square = file + ("1" if side == "W" else "8")
                for way in castle_dangers(square):
                    self.actions[f"safe{side}.{square}.{way}"] = ["ready", *self.danger(side, way)]

    def danger(self, side, way):
        """Look one way from the king. Anything that could take it there is a fail."""
        if way in JUMPS:
            return ["step", f"jump{side}", "clear"]
        pawns = (1, 7) if side == "W" else (3, 5)
        near = f"nearPawn{side}" if way in pawns else f"near{side}"
        far = f"slanted{side}" if way % 2 else f"straight{side}"
        return ["step", near, *["step"] * (FARTHEST - 1), far, "clear"]

    def castling(self):
        """The king and rook can't have moved, or have anything between them."""
        moved = [name for square in HOME for name in at([square]) if not name.endswith("h")]
        self.add("mustBeHome", sweep("mustBeHome", f"sub {glyph_class(moved)} by fail;"))
        for square in HOME:
            self.actions[f"home.{square}"] = ["ready", "step", "mustBeHome"]
        for rank in "18":
            for file in "bcdfg":
                self.actions[f"clear.{file}{rank}"] = ["ready", "step", "mustBeEmpty"]
        # Nothing moves if anything was wrong. So there's always a king of each colour to find.
        moves = [
            cell for kind in ("OO", "OOO") for side in SIDES for cell in castle(kind, side)
            if cell.startswith("castle.")
        ]  # fmt: skip
        moves = list(dict.fromkeys(moves))
        self.add("castle", seeing("castle", ["fail", "head", *moves],
            f"sub fail {glyph_class(moves)}' by gone;",
            swap(((name, name.removeprefix("castle.")) for name in moves), beside_others=True),
        ))  # fmt: skip
        for cell in moves:
            self.actions[cell] = ["castle", "clear"]

    def recording(self):
        """Put the piece down, and note what the next moves need to know."""
        puts = [f"put.{piece}" for piece in PIECES]
        self.add("hasLeft", seeing("hasLeft", [*each("left"), "head", *puts],
            f"sub head {glyph_class(puts)}' by gone;"))  # fmt: skip
        for cell in puts:
            self.actions[cell] = ["hasLeft", "fromTo", "clear"]
        for side in SIDES:
            start, end = ("2", "4") if side == "W" else ("7", "5")
            name = f"passing{side}"
            self.add(name, seeing(name, [*each("left"), *each("to"), name],
                *(f"sub to.{f}{end} left.{f}{start} {name}' by passing.{f};" for f in FILES),
                f"sub {name}' by gone;"))  # fmt: skip
            self.actions[name] = [name, "clear"]

        self.add("wasBad", seeing("wasBad", ["good", "bad", "init", "check"],
            "sub bad check' by bad;"))  # fmt: skip
        self.add("anyFail", seeing("anyFail", ["fail", "head", "check"],
            "sub fail check' by bad;"))  # fmt: skip
        self.add("noPiece", seeing("noPiece", [*each("left"), "head", "check"],
            "sub head check' by bad;"))  # fmt: skip
        self.add("isGood", sweep("isGood", "sub check by good;"))
        self.actions["check"] = ["wasBad", "anyFail", "noPiece", "isGood"]

    def play(self):
        """The one pass that plays the whole game."""
        return sweep("play", *(run([cell], *steps) for cell, steps in self.actions.items()))
