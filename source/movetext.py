"""Reads PGN movetext, and gives every move a block of cells for replay.py to work in.

Each character looks at the one before it and becomes <glyph>.<state><side>. So four.squareW is the
4 of a square that White's piece might be going to. Side is whose move it is. The characters keep
their place in the text, and turn back into plain letters if they don't end up under a board.

When a move is complete, its last character is followed by a block of extra glyphs, laid out by
block(). They belong to that character, so copying the text isn't affected.
"""

from replay import FILES, PARTS, RANKS, SQUARES, block, kinds, opening, tail
from rules import glyph_class, lookup, run, seeing, swap, sweep

SIDES = "WB"
PIECE_LETTERS = "NBRQK"
PROMOTIONS = "NBRQ"
GAPS = ("gap1", "gap2", "gap3")  # spaces in a row. A fourth one ends the game
DEPTHS = (1, 2, 3)  # brackets inside brackets
FIRST = ("first", "led")  # the 1 that starts a game, on its own or after some tags

# What a character becomes: (the state before it, the characters, the new state)
READY = ("dot", *GAPS, "shut")  # places a move can start
MOVE = [
    (READY, PIECE_LETTERS, "piece"),
    (("piece",), FILES, "file"),  # Nf, which could be Nf3 or Nfd2
    (("piece",), RANKS, "fromRank"),
    (("file",), RANKS, "square"),  # Nf3, or the start of Nf3d2
    (("file", "square", "fromRank"), FILES, "toFile"),
    (("piece", "file", "square", "fromRank"), "x", "takes"),
    (("takes",), FILES, "toFile"),
    (("toFile",), RANKS, "toSquare"),
    (READY, FILES, "pawn"),
    (("pawn",), "x", "pawnTakes"),
    (("pawnTakes",), FILES, "pawnTo"),
    (("promotes",), "=", "equals"),
    (("equals",), PROMOTIONS, "promoted"),
    (READY, "O0", "castle1"),
    (("castle1",), "-", "castle2"),
    (("castle2",), "O0", "short"),
    (("short",), "-", "castle4"),
    (("castle4",), "O0", "long"),
]
COMPLETE = ("square", "toSquare", "pawnSquare", "promoted", "short", "long")
SUFFIX = ("check", "mark")  # + and #, then ! and ?
DONE = (*COMPLETE, *SUFFIX)
NUMBERS = [
    ((*FIRST, "number", "dot"), ".", "dot"),
    (("number",), "0123456789", "number"),
    ((*GAPS, "shut"), "123456789", "number"),
    ((*GAPS, "shut"), "$", "note"),  # $1 and so on, which stand for ! and ?
    (("note",), "0123456789", "note"),
    (("dot", "note", "shut"), " ", "gap1"),
    (("gap1",), " ", "gap2"),
    (("gap2",), " ", "gap3"),
]

# Where a piece's letters can be, up to the last one. Those with an x are captures.
SHAPES = {
    "": [("file", "square"), ("fromRank", "toFile", "toSquare"), ("file", "toFile", "toSquare"),
         ("file", "square", "toFile", "toSquare")],
    "x": [("takes", "toFile", "toSquare"), ("fromRank", "takes", "toFile", "toSquare"),
          ("file", "takes", "toFile", "toSquare"),
          ("file", "square", "takes", "toFile", "toSquare")],
}  # fmt: skip
PROMOTING = ("promotes", "equals", "promoted")


def other(side):
    return SIDES[1 - SIDES.index(side)]


class Parser:
    """Makes the glyphs it needs as it writes the rules."""

    def __init__(self, font):
        self.font = font
        self.plain = {}  # {state glyph: the character's own glyph}
        self.states = {}  # {(state, side): its glyphs}
        self.brackets = {}  # {(state, side): glyphs}, for the brackets around comments
        self.comment_gaps = [self.state(" ", f"inside{number}", "W") for number in (1, 2, 3)]
        self.tag_gaps = [self.state(" ", f"tagged{number}", "W") for number in (1, 2, 3)]
        self.between = [self.state(" ", f"between{number}", "W") for number in (1, 2, 3)]
        self.name_gap = self.state(" ", "nameGap", "W")
        # .notdef is any character that isn't in the font. Chromium lets the rules see it.
        self.raw = [*sorted(set(font.characters.values())), ".notdef"]

    # Glyphs

    def state(self, char, state, side):
        glyph = self.font.glyph(char)
        name = f"{glyph}.{state}{side}"
        if name not in self.plain:
            self.plain[name] = glyph
            self.states.setdefault((state, side), []).append(name)
        return name

    def all(self, *states, sides=SIDES):
        return [glyph for state in states for side in sides for glyph in self.find(state, side)]

    def find(self, state, side):
        return self.states.get((state, side), [])

    def only(self, char, *states):
        """The glyphs of one character, in any of these states."""
        glyph = self.font.glyph(char)
        return [name for name in self.all(*states) if self.plain[name] == glyph]

    # The first pass: what is each character?

    def becomes(self, before, chars, state, side):
        old = [self.font.glyph(char) for char in chars]
        new = [self.state(char, state, side) for char in chars]
        return f"sub {glyph_class(before)} [{' '.join(old)}]' by [{' '.join(new)}];"

    def read(self):
        """Every rule here reads the glyph that the one before it just became."""
        # A rule can only list glyphs that exist, and each round makes more. Stop once none do.
        for state in FIRST:
            self.state("1", state, "W")
        made = 0
        while made < len(self.plain):
            made = len(self.plain)
            steps = []
            for side in SIDES:
                last = RANKS[-1] if side == "W" else RANKS[0]
                pawns = [
                    (("pawn", "pawnTo"), RANKS.replace(last, ""), "pawnSquare"),
                    (("pawn", "pawnTo"), last, "promotes"),
                ]
                for before, chars, state in [*MOVE, *pawns, *NUMBERS]:
                    glyphs = self.all(*before, sides=side)
                    steps.append((glyphs, chars, state, side))
                done = self.all(*DONE, sides=side)
                steps.append((self.all(*COMPLETE, sides=side), "+#", "check", side))
                steps.append((done, "!?", "mark", side))
                steps.append((done, " ", "gap1", other(side)))
                openings = [*done, *self.all(*GAPS, "dot", "shut", "note", sides=other(side))]
                steps.append((openings, "{", "brace0", other(side)))
                steps.append((openings, "(", "paren1", other(side)))
            rules = [self.becomes(*step) for step in steps if step[0]]
            brackets = self.bracket_rules()
        return [
            *self.comment_lookups(brackets),
            *self.tag_lookups(),
            ("read", sweep("read", *self.comment_rules(), *rules, *self.tag_rules(),
                *self.start_rules())),
        ]  # fmt: skip

    def start_rules(self):
        """A game starts at 1. but not in the middle of a word, a number, a link or a list."""
        one, dot, bracket = self.font.glyphs("1.[")
        states = [name for name in self.plain if name != self.name_gap]
        before = [*self.wordish(), *states, "comment", bracket]
        return [
            f"ignore sub {glyph_class(before)} {one}' {dot};",
            f"sub {one}' {dot} by {self.state('1', 'first', 'W')};",
        ]

    def wordish(self):
        return [*self.font.letters_and_digits(), *self.font.glyphs("/-_.")]

    # Comments. The characters stay as they are, each followed by a marker. Spaces don't get one,
    # because WebKit would make it as wide as the space.

    def inside(self):
        states = [f"brace{depth}" for depth in (0, *DEPTHS)] + [f"paren{d}" for d in DEPTHS]
        return self.all(*states)

    def comment_rules(self):
        space = self.font.glyph(" ")
        brackets = self.font.glyphs("{}()")
        letters = [glyph for glyph in self.raw if glyph != space and glyph not in brackets]
        within = ["comment", *self.inside()]
        anywhere = glyph_class([*within, *self.comment_gaps])
        one, two, three = self.comment_gaps
        return [
            run(brackets, "bracket", before=anywhere),
            run(letters, "addComment", before=anywhere),
            f"sub {two} {space}' by {three};",
            f"sub {one} {space}' by {two};",
            f"sub {glyph_class(within)} {space}' by {one};",
        ]

    def bracket_rules(self):
        """How deep we are is written on the last bracket."""
        rules = []

        def rule(char, before, after):
            for side in SIDES:
                [new] = [self.state(char, after, side)]
                seen = self.all(before, sides=side)
                if seen:
                    rules.append(f"sub {glyph_class(seen)} {self.font.glyph(char)}' by {new};")

        rule("}", "brace0", "shut")
        rule(")", "paren1", "shut")
        for depth in DEPTHS:
            rule("{", f"paren{depth}", f"brace{depth}")
            rule("}", f"brace{depth}", f"paren{depth}")
            if depth > 1:
                rule("(", f"paren{depth - 1}", f"paren{depth}")
                rule(")", f"paren{depth}", f"paren{depth - 1}")
        braces = self.all(*[f"brace{depth}" for depth in (0, *DEPTHS)])
        parens = self.all(*[f"paren{depth}" for depth in DEPTHS])
        if braces and parens:
            rules.append(run(self.font.glyphs("{()"), "addComment", before=glyph_class(braces)))
            rules.append(run(self.font.glyphs("}"), "addComment", before=glyph_class(parens)))
        return rules

    def comment_lookups(self, bracket_rules):
        letters = [glyph for glyph in self.raw if glyph != self.font.glyph(" ")]
        adding = (f"sub {glyph} by {glyph} comment;" for glyph in letters)
        lookups = [("addComment", sweep("addComment", *adding))]
        seen = [*self.inside(), *self.all("shut")]
        lookups.append(("bracket", seeing("bracket", seen, *bracket_rules)))
        return lookups

    # Tags, like [White "Someone"]. They work like comments, and only count if a game comes next.

    def tag_rules(self):
        bracket, close, quote, slash, space, one, dot = self.font.glyphs('[]"\\ 1.')
        first, following, setup = self.openings()
        opened, closed, end = self.tag_marks()
        letters = [name for code, name in self.font.characters.items() if chr(code).isalpha()]
        within = [opened, "tagged", *self.tag_gaps]
        between = glyph_class([end, *self.between])
        before = [*self.wordish(), *self.plain, "tagName"]
        fen = " ".join(self.font.glyphs("FEN "))

        def spaces(before, gaps):
            return [f"sub {old} {space}' by {new};" for old, new in zip([before, *gaps], gaps)]

        return [
            run([*self.font.letters_and_digits(), self.font.glyph("_")], "addName",
                before=glyph_class([first, following, setup, "tagName"])),
            f"sub tagName {space}' by {self.name_gap};",
            f"sub {self.name_gap} {quote}' by {opened};",
            f"sub {glyph_class(within)} {quote}' by {closed};",
            run([slash], "addEscape", before=glyph_class(within)),
            run([name for name in self.raw if name != space], "addTagged",
                before=glyph_class([*within, "escape"])),
            *spaces(glyph_class([opened, "tagged", "escape"]), self.tag_gaps),
            f"sub {closed} {close}' by {end};",
            *spaces(end, self.between),
            f"sub {between} {bracket}' {fen} by {setup};",
            f"sub {between} {bracket}' {glyph_class(letters)} by {following};",
            f"ignore sub {glyph_class(before)} {bracket}';",
            f"sub {bracket}' {fen} by {setup};",
            f"sub {bracket}' {glyph_class(letters)} by {first};",
            run([one], "lead", before=between, after=dot),
        ]  # fmt: skip

    def openings(self):
        """The [ of the first tag, of one after it, and of a tag that sets up another position."""
        return [self.state("[", state, "W") for state in ("tagFirst", "tagNext", "setup")]

    def tag_marks(self):
        return self.state('"', "opened", "W"), self.state('"', "closed", "W"), self.state("]", "tagEnd", "W")

    def tag_lookups(self):
        """A game from a set-up position isn't one we can play, so it doesn't start."""
        def adding(name, marker):
            letters = [glyph for glyph in self.raw if glyph != self.font.glyph(" ")]
            return name, sweep(name, *(f"sub {glyph} by {glyph} {marker};" for glyph in letters))

        one, [first, _, setup] = self.font.glyph("1"), self.openings()
        lead = seeing("lead", [first, setup], f"ignore sub {setup} {one}';",
            f"sub {one}' by {self.state('1', 'led', 'W')};")  # fmt: skip
        return [adding("addName", "tagName"), adding("addTagged", "tagged"),
            adding("addEscape", "escape"), ("lead", lead)]  # fmt: skip

    # The next passes: give each move a block

    def moves(self):
        """Lookups that find complete moves, and add a block after each one."""
        adders, finders = [], []
        for kind in kinds():
            for side in SIDES:
                ends, befores = self.shapes(kind, side)
                name = f"add{kind}{side}"
                adders.append(
                    (name, sweep(name, *(f"sub {end} by {end} head.{kind}{side};" for end in ends)))
                )
                finders += [run(ends, name, before=before) for before in befores]

        more = [*self.all("toFile", "takes"), *self.wordish()]
        first = self.all(*FIRST)
        tails = [f"tail.{part}" for part in range(PARTS)]
        return [
            *adders,
            ("setOut", sweep("setOut", f"sub maybe by {' '.join(opening())};")),
            ("isFirst", seeing("isFirst", [*first, "head", "maybe"],
                run(["maybe"], "setOut", before=glyph_class(first)), "sub maybe' by gone;")),
        ], [
            sweep(
                "findMoves",
                f"ignore sub {glyph_class(self.all(*COMPLETE))}' {glyph_class(more)};",
                f"ignore sub {glyph_class(self.all('short'))}' {glyph_class(self.all('castle4'))};",
                *finders,
            ),
            sweep(
                "addBlocks",
                *(
                    f"sub head.{kind}{side} by {' '.join(block(kind, side))};"
                    for kind in kinds()
                    for side in SIDES
                ),
            ),
            seeing(
                "countTails",
                ["tail", *tails],
                *(f"sub {old} tail' by {new};" for old, new in zip(tails, [*tails[1:], tails[0]])),
                f"sub tail' by {tails[0]};",
            ),
            sweep(
                "addTails",
                *(f"sub {name} by {' '.join(tail(part))};" for part, name in enumerate(tails)),
            ),
            sweep("addStart", run(["maybe"], "isFirst")),
            sweep("squares", *self.squares()),
            sweep("noHint", "sub [gone fromFile fromRank] by NULL;"),
        ]  # fmt: skip

    def shapes(self, kind, side):
        """The glyphs that can end this kind of move, and what can come before them."""

        def path(*states):
            return " ".join(glyph_class(self.all(state, sides=side)) for state in states)

        if kind in ("OO", "OOO"):
            return self.all("short" if kind == "OO" else "long", sides=side), [""]
        takes = "x" if "x" in kind else ""
        if kind[0] != "P":
            letter = f"{self.font.glyph(kind[0])}.piece{side}"
            befores = [f"{letter} {path(*shape[:-1])}" for shape in SHAPES[takes]]
            return self.all("square", "toSquare", sides=side), befores
        start = ("pawn", "pawnTakes", "pawnTo") if takes else ("pawn",)
        promoted = kind[1:].removeprefix("x")
        if promoted:
            return [self.state(promoted, "promoted", side)], [path(*start, *PROMOTING[:-1])]
        return self.all("pawnSquare", sides=side), [path(*start)]

    def squares(self):
        """Fill in the start of each block: where to, and any hint about where from."""
        rules = []

        def rule(cell, new, *before):
            path = " ".join(glyph_class(glyphs) for glyphs in before)
            rules.append(f"sub {path} {cell}' by {new};")

        ways = [
            [self.all("toFile"), self.all("toSquare")],
            [self.all("takes"), self.all("toFile"), self.all("toSquare")],
        ]
        promoting = [self.all(state) for state in PROMOTING]
        pawn_takes = [self.all("pawnTakes"), self.all("pawnTo")]
        reached = [f"to.{square}" for square in SQUARES]
        for file in FILES:
            for rank in RANKS:
                files = self.only(file, "file", "toFile", "pawn", "pawnTo")
                ranks = self.only(rank, "square", "toSquare", "pawnSquare")
                rule("to", f"to.{file}{rank}", files, ranks)
                if rank in (RANKS[0], RANKS[-1]):
                    rule("to", f"to.{file}{rank}", files, self.only(rank, "promotes"),
                         *promoting[1:])  # fmt: skip
            start, pawn = self.only(file, "file"), self.only(file, "pawn")
            for way in ways:
                rule("fromFile", f"fromFile.{file}", start, *way, reached)
                rule("fromFile", f"fromFile.{file}", start, self.all("square"), *way, reached)
            rule("fromFile", f"fromFile.{file}", pawn, *pawn_takes, self.all("pawnSquare"), reached)
            rule("fromFile", f"fromFile.{file}", pawn, *pawn_takes, *promoting, reached)
        hints = ["fromFile", *(f"fromFile.{file}" for file in FILES)]
        for rank in RANKS:
            start = self.only(rank, "fromRank", "square")
            for way in ways:
                rule("fromRank", f"fromRank.{rank}", start, *way, reached, hints)
        return rules

    # The last passes, once the game has been played

    def clean_up(self):
        """Hide the text under the board, and turn the rest back into plain text.

        WebKit always gives a space its full width. So hidden spaces keep theirs, and the hidden
        character after them moves back by the same amount.
        """
        spaces = {name: f"hiddenGap{n}" for n, gap in enumerate(GAPS, 1) for name in self.all(gap)}
        spaces |= {name: f"hiddenGap{n}" for n, name in enumerate(self.comment_gaps, 1)}
        for gaps in (self.tag_gaps, self.between, [self.name_gap]):
            spaces |= {name: f"hiddenGap{n}" for n, name in enumerate(gaps, 1)}
        # Whatever's before these is left alone.
        firsts = {name: "hiddenFirst" for name in self.all("first", "tagFirst")}
        notes = ("comment", "tagName", "tagged", "escape")
        suffix = self.all(*SUFFIX)
        # A comment on the last move can be hidden too, if there's nothing else before it.
        comments = {*self.all(*GAPS, "note", "brace0"), *self.comment_gaps}
        others = [name for name in self.plain if name not in comments]
        last = [*suffix, *self.only("}", "shut")]
        letters = [name for name in self.plain if name not in {*spaces, *firsts, *suffix}]
        become = {**{name: "hidden" for name in [*letters, *suffix]}, **spaces, **firsts,
            **{name: "hiddenComment" for name in notes}}  # fmt: skip
        raw = [glyph for glyph in self.raw if glyph != self.font.glyph(" ")]
        good = ["good", "past"]
        hidden = ["hidden", *dict.fromkeys(spaces.values()), "hiddenComment"]
        gaps = [
            f"sub hiddenGap{n} hidden' by hidden.{n};" for n in range(1, len(GAPS) + 1)
        ]
        flags = seeing("x", [*good, "bad", *become, *hidden, "hiddenFirst"]).split("\n")[1]
        return [
            seeing(
                "hideSuffix",
                [*good, "bad", "hidden", *others],
                f"sub {glyph_class([*good, 'hidden'])} {glyph_class(last)}' by hidden;",
            ),
            # Going backwards, so that each character can follow the one after it.
            lookup(
                "hideText",
                flags,
                f"rsub [{' '.join(become)}]' {glyph_class([*good, *hidden])} "
                f"by [{' '.join(become.values())}];",
            ),
            sweep("hideNotes", f"sub {glyph_class(raw)}' hiddenComment by hidden;"),
            sweep("closeGaps", *gaps, "sub hidden' by hidden.0;"),
            sweep("restore", swap([*self.plain.items(), ("hiddenFirst", "hidden.0"),
                *((name, self.font.glyph(" ")) for name in dict.fromkeys(spaces.values()))])),
        ]  # fmt: skip
