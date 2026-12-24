"""Plays games through the PGN font and through python-chess, and checks they always agree.

python tests/test_pgn.py

Real strings go through HarfBuzz, which is what Chrome, Firefox and Android use to turn text into
glyphs. python-chess is the referee: it shares nothing with the font's rules.
"""

import io
import os
import random
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import uharfbuzz as hb

# python-chess is called chess, and so is a file in source/. So import this one first, and only
# ever build the font in another process.
import chess
import chess.pgn

ROOT = Path(__file__).resolve().parent.parent
BOARD = 4800  # how wide a board is
FONT = ROOT / "fonts" / "ttf" / "ChessMonoPGN.ttf"
WEB_FONT = ROOT / "fonts" / "woff2" / "ChessMonoPGN.woff2"

RANDOM_GAMES = 60
RANDOM_PLIES = 120
WRONG_MOVE_GAMES = 12
PASTED_GAMES = 12
JOBS = 6

# Well-known games, as they'd be written in a PGN file
OPERA = (
    "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 "
    "9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6 "
    "15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0"
)
IMMORTAL = (
    "1. e4 e5 2. f4 exf4 3. Bc4 Qh4+ 4. Kf1 b5 5. Bxb5 Nf6 6. Nf3 Qh6 7. d3 Nh5 8. Nh4 Qg5 "
    "9. Nf5 c6 10. g4 Nf6 11. Rg1 cxb5 12. h4 Qg6 13. h5 Qg5 14. Qf3 Ng8 15. Bxf4 Qf6 "
    "16. Nc3 Bc5 17. Nd5 Qxb2 18. Bd6 Bxg1 19. e5 Qxa1+ 20. Ke2 Na6 21. Nxg7+ Kd8 "
    "22. Qf6+ Nxf6 23. Be7# 1-0"
)
EVERGREEN = (
    "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. b4 Bxb4 5. c3 Ba5 6. d4 exd4 7. O-O d3 8. Qb3 Qf6 "
    "9. e5 Qg6 10. Re1 Nge7 11. Ba3 b5 12. Qxb5 Rb8 13. Qa4 Bb6 14. Nbd2 Bb7 15. Ne4 Qf5 "
    "16. Bxd3 Qh5 17. Nf6+ gxf6 18. exf6 Rg8 19. Rad1 Qxf3 20. Rxe7+ Nxe7 21. Qxd7+ Kxd7 "
    "22. Bf5+ Ke8 23. Bd7+ Kf8 24. Bxe7# 1-0"
)
BYRNE_FISCHER = (
    "1. Nf3 Nf6 2. c4 g6 3. Nc3 Bg7 4. d4 O-O 5. Bf4 d5 6. Qb3 dxc4 7. Qxc4 c6 8. e4 Nbd7 "
    "9. Rd1 Nb6 10. Qc5 Bg4 11. Bg5 Na4 12. Qa3 Nxc3 13. bxc3 Nxe4 14. Bxe7 Qb6 15. Bc4 Nxc3 "
    "16. Bc5 Rfe8+ 17. Kf1 Be6 18. Bxb6 Bxc4+ 19. Kg1 Ne2+ 20. Kf1 Nxd4+ 21. Kg1 Ne2+ "
    "22. Kf1 Nc3+ 23. Kg1 axb6 24. Qb4 Ra4 25. Qxb6 Nxd1 26. h3 Rxa2 27. Kh2 Nxf2 28. Re1 Rxe1 "
    "29. Qd8+ Bf8 30. Nxe1 Bd5 31. Nf3 Ne4 32. Qb8 b5 33. h4 h5 34. Ne5 Kg7 35. Kg1 Bc5+ "
    "36. Kf1 Ng3+ 37. Ke1 Bb4+ 38. Kd1 Bb3+ 39. Kc1 Ne2+ 40. Kb1 Nc3+ 41. Kc1 Rc2# 0-1"
)
KASPAROV_TOPALOV = (
    "1. e4 d6 2. d4 Nf6 3. Nc3 g6 4. Be3 Bg7 5. Qd2 c6 6. f3 b5 7. Nge2 Nbd7 8. Bh6 Bxh6 "
    "9. Qxh6 Bb7 10. a3 e5 11. O-O-O Qe7 12. Kb1 a6 13. Nc1 O-O-O 14. Nb3 exd4 15. Rxd4 c5 "
    "16. Rd1 Nb6 17. g3 Kb8 18. Na5 Ba8 19. Bh3 d5 20. Qf4+ Ka7 21. Rhe1 d4 22. Nd5 Nbxd5 "
    "23. exd5 Qd6 24. Rxd4 cxd4 25. Re7+ Kb6 26. Qxd4+ Kxa5 27. b4+ Ka4 28. Qc3 Qxd5 "
    "29. Ra7 Bb7 30. Rxb7 Qc4 31. Qxf6 Kxa3 32. Qxa6+ Kxb4 33. c3+ Kxc3 34. Qa1+ Kd2 "
    "35. Qb2+ Kd1 36. Bf1 Rd2 37. Rd7 Rxd7 38. Bxc4 bxc4 39. Qxh8 Rd3 40. Qa8 c3 41. Qa4+ Ke1 "
    "42. f4 f5 43. Kc1 Rd2 44. Qa7 1-0"
)
FAMOUS = [OPERA, IMMORTAL, EVERGREEN, BYRNE_FISCHER, KASPAROV_TOPALOV]

# What comes before the moves when a game is copied from a website. The people are made up.
CHESS_COM = r"""[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.03.14"]
[Round "-"]
[White "MapleRook_42"]
[Black "o-kelly.99"]
[Result "1-0"]
[CurrentPosition "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq -"]
[Timezone "UTC"]
[ECO "C44"]
[ECOUrl "https://www.chess.com/openings/Kings-Knight-Opening...2.Nf3-Nc6"]
[UTCTime "09:58:03"]
[WhiteElo "1512"]
[TimeControl "600+5"]
[Termination "MapleRook_42 won by checkmate"]
[Link "https://www.chess.com/game/live/100000000001?move=1. e4"]"""
LICHESS = r"""[Event "Rated blitz game"]
[Site "https://lichess.org/aBcD1234"]
[White "Zoë Šimić-Łukasz"]
[Black "Nguyễn O'Neil"]
[Result "0-1"]
[Variant "Standard"]
[Opening "King's Pawn: \"1. e4\" [main line], C:\\"]
[Annotator ""]"""
TAGS = [CHESS_COM, LICHESS]

STAYS_TEXT = [
    "1.",
    "1. ",
    "1. e",
    "1. e5",  # White can't
    "1. Ke2",
    "1. e4x",
    "1. e4-e5",
    "1. Nf3d",
    "e4 e5",  # a game starts at 1.
    "2. e4 e5",
    "x1. e4",
    "11. e4",
    "0.1. e4",
    "https://x.com/1. e4",
    "1.  .e4",
    "1.    e4",  # four spaces
    "1. milk 2. eggs 3. bread",
    "Bring 1. knights, 2. bishops and 3. Rooks! O-O (e8=Q)",
    "1. Buy {things} $5 [now]",
    "0-0 1-0 1/2-1/2 * + # e.p.",
    "1. é4",
    "[1] see note",
    "[sic]",
    "[1. e4]",
    "[1. e4, 2. d4]",
    "[1, 2, 3]",
    "[a link](https://example.com/1. e4)",
    '["a", "b"]',
    '[Event "Live Chess"]',
    '[Event "Live Chess"] [Round "1. e4 e5"]',
    '[Event "Live Chess"] 1.',
    '[Event "Live Chess"] 1. e5',
    '[Event "Live Chess"] *',
    '[Event "Live Chess] 1. e4',
    *(tags.replace("\n", " ") for tags in TAGS),
    # These start from another position
    '[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"] 1. e4',
    '[Event "A study"] [SetUp "1"] [FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"] [Result "*"] 1. e4 *',
]

# Text before a game that isn't hidden with it
STAYS_BEFORE = [
    "[sic] ",
    "[see ",
    "[1] ",
    "see [White] ",
    '[Event "A"] [sic] ',
    '[Event "A"] and then ',
    '[Event "A"  ] ',
    '[Event  "A"] ',
    "[Event 'A'] ",
    '[Event "A"]    ',  # four spaces
    '[1st "A"] ',
    '[Event "A"]] ',
    '[Event "a "nickname" b"] ',
    '[see "this" one] ',
]

# Games written in unusual ways: the text, then the moves that should be on the board
WRITTEN = [
    ("1. e4 e5 Nf3 Nc6 Bb5 a6", "e4 e5 Nf3 Nc6 Bb5 a6"),
    ("1.e4 e5 2.Nf3", "e4 e5 Nf3"),
    ("1.e4 e5 2.Nf3 Nc6 3.Bb5 a6 1/2-1/2", "e4 e5 Nf3 Nc6 Bb5 a6"),
    ("1. e4 1... e5 2. Nf3 2... Nc6", "e4 e5 Nf3 Nc6"),
    ("1. e4  e5   2. Nf3", "e4 e5 Nf3"),
    ("1. e4! e5?? 2. Nf3!? Nc6?! 3. Bb5!!", "e4 e5 Nf3 Nc6 Bb5"),
    ("1. e4 $1 e5 $14 2. Nf3", "e4 e5 Nf3"),
    ("1. e4 {King's pawn, 1. best by test} e5 2. Nf3", "e4 e5 Nf3"),
    ("1. {A comment (first) [%clk 1:00]} e4 e5", "e4 e5"),
    ("1. e4 (1. d4 d5 (1... Nf6 {Indian} 2. c4) 2. c4) 1... e5 2. Nf3", "e4 e5 Nf3"),
    ("1. e4 e5 (1... c5) (1... e6) {two} {more} 2. Nf3", "e4 e5 Nf3"),
    ("1. e4 {a  b   c} e5", "e4 e5"),
    ("1. e4{x}e5(y)2. Nf3", "e4 e5 Nf3"),
    ("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. 0-0 Nf6", "e4 e5 Nf3 Nc6 Bc4 Bc5 O-O Nf6"),
    ("1. e4 {[%clk 0:09:58.3]} 1... e5 {[%clk 0:09:57]} 2. Nf3 {[%clk 0:09:51.9]}", "e4 e5 Nf3"),
    ("1. e4 { [%eval 0.17] [%clk 0:00:30] } 1... e5 { [%eval #-3] }", "e4 e5"),
    ("1. e4 e5?? $4 {one} {two  (three)}", "e4 e5"),
    ('[Event "A"] 1. e4 e5', "e4 e5"),
    ('[Event "A"][Round "1.1"]1.e4 e5', "e4 e5"),
    ('[Event "A"]  [Round "?"]   1. e4 e5', "e4 e5"),
    (r'[Event ""] [White "\"] 1. d4"] [Black "\\"] 1. e4 e5', "e4 e5"),
    (r'[Event "a \"quoted\" {name}  (here); [x] 1. d4"] 1. e4 e5', "e4 e5"),
]

# A game that goes wrong: the moves that work, then the rest, which should stay text
STOPS = [
    ("1. e4 e5", " 2. Ke3"),
    ("1. e4 e5", " 2. Ke3 Nf6 3. Nf3 Nc6"),  # nothing after a mistake counts
    ("1. e4 e5", " 2. N"),
    ("1. e4 e5", " 2. Nf"),
    ("1. e4 e5", " 2. O-O"),
    ("1. e4 e5", " 2. O-"),
    ("1. e4 e5", " 2. exe5"),
    ("1. e4 e5", " 2. Nxf3"),  # nothing to take
    ("1. e4 e5 2. Nf3 Nc6", " 3. Ne5"),  # that's a capture, so it needs an x
    ("1. e4 e5", " 2. hello"),
    ("1. e4 e5", ", and then nothing."),
    ("1. e4 e5", " 1-0"),
    ("1. e4 e5", " 0-1"),
    ("1. e4 e5", " 1/2-1/2"),
    ("1. e4 e5", " *"),
    ("1. e4 e5", "    2. Nf3"),
    ("1. e4 e5", " {an unfinished comment"),
    ("1. e4 e5", " 2. {a comment}"),
    ("1. e4 e5", " 2. Ke3 {a comment}"),
    ("1. e4 e5", " (1... c5)"),
    ("1. e4 e5 {a comment}", " (1... c5) {and another}"),
    ("1. e4 e5 {a comment}", " 2. Ke3"),
    ("1. e4 {[%clk 0:10:00]} 1... e5 {[%clk 0:09:58]}", " 1-0"),
    ('[Event "A"] 1. e4 e5', ' [Event "B"]'),
    ("1. e4 e5", " {a    b} 2. Nf3"),
    ("1. e4 e5", " (((( )))) 2. Nf3"),
    ("1. e4 e5", " 2. Nf3x"),
    ("1. e4 e5 2. Nf3?", "x"),  # the move is whole before the x
    ("1. d4 d5 2. Nc3 Nc6 3. Bf4 Bf5 4. Qd3 Qd6", " 5. O-O"),
    ("1. d4 e5 2. dxe5 Bb4+", " 3. a3"),  # still in check
    ("1. d4 e6 2. Nc3 Bb4 3. a3 a6", " 4. Ne4"),  # pinned to the king
    ("1. e4 d5 2. exd5 Qxd5 3. Nc3 Qe5+", " 4. Nf3"),  # in check
    ("1. d4 e6 2. Bd2 Bb4", " 3. Be3"),  # off the line it's pinned on
    ("1. e4 a6 2. e5 d5 3. a3 a5", " 4. exd6"),  # too late to take en passant
    ("1. e4 e5 2. Nf3 Nf6 3. Bc4 Bc5 4. Ke2 a6 5. Ke1 a5", " 6. O-O"),  # the king has moved
    ("1. e4 e5 2. Nf3 Nf6 3. Bc4 Bc5 4. Rg1 a6 5. Rh1 a5", " 6. O-O"),  # the rook has
    ("1. e4 b6 2. Nf3 Ba6 3. g3 e6 4. Bh3 Nf6", " 5. O-O"),  # through an attacked square
    ("1. a4 b5 2. axb5 a6 3. bxa6 Bb7 4. axb7 Nc6", " 5. b8"),  # it has to become something
]

# White makes two more queens, so the last move has to say exactly where it starts.
FULL_SQUARE = (
    "a4 b5 axb5 a6 bxa6 Bb7 axb7 Nc6 bxa8=Q e6 h4 g5 hxg5 h6 gxh6 Bg7 hxg7 Nf6 gxh8=Q+ Ke7 "
    "Qb8 Nb4 Qg7 Qf8 Qg5 Nd3+ exd3 Qg7 Qb3 Qf8 Qbd5 Qe8 Qgf5 Qh8 Qd5f3"
)

# Every special move there is. Each of these is checked after every move.
SPECIAL = {
    "castling": [
        "e4 e5 Nf3 Nf6 Bc4 Bc5 O-O O-O",
        "d4 d5 Nc3 Nc6 Bf4 Bf5 Qd3 Qd6 O-O-O O-O-O",
    ],
    "promotion": [
        *(f"a4 b5 axb5 a6 bxa6 Bb7 axb7 Nc6 {move}={piece}"
          for move in ("b8", "bxa8") for piece in "NBRQ"),
        *(f"Nc3 a5 b4 axb4 a3 bxa3 Bb2 axb2 Nh3 {move}={piece}"
          for move in ("b1", "bxa1") for piece in "NBRQ"),
    ],
    "en passant": [
        "e4 a6 e5 d5 exd6 h5 dxc7",
        "e4 a6 e5 f5 exf6",
        "a3 d5 a4 d4 e4 dxe3 Nf3 exf2+",
        "a3 d5 a4 d4 c4 dxc3",
    ],
    "pins": [
        "d4 e6 e3 Bb4+ Nc3 a6 Ne2",  # the other knight is pinned
        "d4 e6 Bd2 Bb4 Bc3",  # along the pin
        "d4 e6 Bd2 Bb4 Bxb4",  # and taking the piece that pins it
        "e4 e5 f4 exf4 Qe2 Qe7 Qe3 fxe3",  # up the file
    ],
    "hints": [
        "Nf3 a6 d4 b6 Nbd2",
        "d4 d5 Nf3 a6 Nbd2 b6 Ne5 c6 Ndf3",
        "a4 a5 h4 h5 Ra3 Ra6 Rhh3 Rhh6 Rhe3 Rhe6",
        "a4 a5 h4 h5 Ra3 b6 Rah3 b5 R3h2",
        FULL_SQUARE,
    ],
}  # fmt: skip


def san_text(moves):
    text = []
    for index, move in enumerate(moves):
        text.append(f"{index // 2 + 1}. {move}" if index % 2 == 0 else move)
    return " ".join(text)


# Reading the font


@cache
def shaper():
    names = {}
    order = build_names()
    for index, name in enumerate(order):
        names[index] = name
    return names, hb.Font(hb.Face(FONT.read_bytes()))


def build_names():
    """The font leaves glyph names out to save space, so main() asks the builder for them."""
    return NAMES.read_text().split()


NAMES = ROOT / "tests" / ".names.txt"


def shape(text, **features):
    if not text:
        return []
    names, font = shaper()
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer, features)
    return [
        (names[info.codepoint], info.cluster, position.x_advance)
        for info, position in zip(buffer.glyph_infos, buffer.glyph_positions)
    ]


def read(text):
    """The boards drawn, the text left showing after the last one, and how far along it starts."""
    boards, squares, after, wide, ends_at = [], [], 0, 0, 0
    glyphs = shape(text)
    for index, (name, _, width) in enumerate(glyphs):
        wide += width
        if name.startswith("draw."):
            _, square, piece = name.split(".")
            squares.append((square, piece))
        if name == "end":
            boards.append(placement(squares))
            squares, after, ends_at = [], index + 1, wide
    if not boards:
        return [], glyphs, 0
    shown = []
    for name, _, width in glyphs[after:]:
        if not name.startswith("hidden"):
            shown.append((name, width))
        elif width:  # it moves back over the hidden spaces just before it
            spaces = int(name.split(".")[1])
            assert [space for space, _ in shown[-spaces:]] == ["space"] * spaces
            assert width + sum(wide for _, wide in shown[-spaces:]) == 0
            del shown[-spaces:]
    return boards, shown, ends_at


def placement(squares):
    assert len(squares) == len(dict(squares)) == 64, "a square is missing or drawn twice"
    board = chess.Board(None)
    for square, piece in squares:
        if piece != "0":
            board.set_piece_at(chess.parse_square(square), chess.Piece.from_symbol(piece))
    return board.board_fen()


class Checker:
    def __init__(self):
        self.count = Counter()
        self.problems = []

    def check(self, group, passed, message):
        self.count[group] += 1
        if not passed:
            self.problems.append(f"{group}: {message}")

    def board(self, group, text, expected, rest=""):
        """One board, in the right place, with only the rest left as text."""
        boards, shown, ends_at = read(text)
        self.check(group, boards == [expected], f"{text!r} draws {boards}, not {expected}")
        if not boards:
            return
        plain = [(name, width) for name, _, width in shape(rest, calt=False)]
        self.check(group, shown == plain, f"{text!r} leaves {shown} showing, not {rest!r}")
        self.check(group, ends_at == BOARD, f"{text!r} has a board that ends at {ends_at}")

    def text(self, group, text):
        smart, plain = shape(text), shape(text, calt=False)
        self.check(group, smart == plain, f"{text!r} should stay text")


def played(moves):
    board = chess.Board()
    for move in moves:
        board.push_san(move)
    return board


def moves_of(pgn):
    pgn = re.sub(r'\[\w+ ".*?"\]|\{.*?\}', "", pgn)
    return [word.rstrip("!?") for word in pgn.split() if not word[0].isdigit() and word != "*"]


# Games to play


def weight(board, move):
    """Random games rarely castle, promote or have pins, so make the unusual moves likely."""
    san = board.san(move)
    score = 1.0
    if "O" in san or "=" in san:
        score *= 30
    if board.is_en_passant(move):
        score *= 60
    if len(san.strip("+#").replace("x", "")) > 3:  # a hint about where it's from
        score *= 6
    if san[0].islower():
        score *= 1.5
    piece = board.piece_type_at(move.from_square)
    if board.is_pinned(board.turn, move.from_square):
        score *= 5
    if any(
        other.to_square == move.to_square and other != move
        and board.piece_type_at(other.from_square) == piece
        for other in board.pseudo_legal_moves
    ):  # fmt: skip
        score *= 4  # two of the same piece could go there, though one may be pinned
    return score


def random_game(pick, plies):
    board, moves = chess.Board(), []
    while len(moves) < plies and not board.is_game_over():
        legal = list(board.legal_moves)
        [move] = pick.choices(legal, [weight(board, move) for move in legal])
        moves.append(board.san(move))
        board.push(move)
    return moves


def tally(board, move, count):
    """What kinds of moves the random games have covered."""
    san = board.san(move)
    side = "white" if board.turn else "black"
    piece = board.piece_type_at(move.from_square)
    if "O" in san:
        count[f"{side} {san.strip('+#')}"] += 1
    if "=" in san:
        count[f"{side} ={san.split('=')[1][0]}"] += 1
    if board.is_en_passant(move):
        count[f"{side} en passant"] += 1
    pinned = board.is_pinned(board.turn, move.from_square)
    if pinned and piece != chess.KING:
        count["moves along a pin"] += 1
    hint = san.strip("+#").replace("x", "")[1:-2] if san[0] in "NBRQ" else ""
    if hint:
        kind = "square" if len(hint) == 2 else "rank" if hint.isdigit() else "file"
        count[f"{kind} hint"] += 1
    elif san[0] in "NBRQ":
        for other in board.pseudo_legal_moves:
            same = other.to_square == move.to_square and other != move
            if same and board.piece_type_at(other.from_square) == piece:
                count["pins that settle it"] += 1
                break


def check_random_games(seed):
    pick, checker, seen = random.Random(seed), Checker(), Counter()
    for _ in range(RANDOM_GAMES // JOBS):
        moves = random_game(pick, RANDOM_PLIES)
        board, text = chess.Board(), ""
        for index, move in enumerate(moves):
            text += (" " if index else "") + (f"{index // 2 + 1}. " if index % 2 == 0 else "") + move
            tally(board, board.parse_san(move), seen)
            board.push_san(move)
            checker.board("random games, every ply", text, board.board_fen())
    return checker.count, checker.problems, seen


def every_way_to_write(board):
    """Moves that look right, most of which are illegal here."""
    squares = [file + rank for file in "abcdefgh" for rank in "12345678"]
    for square in squares:
        for piece in "NBRQK":
            yield f"{piece}{square}"
            yield f"{piece}x{square}"
        yield square
        for file in "abcdefgh":
            yield f"{file}x{square}"
    for file in "abcdefgh":
        for becomes in "NBRQ":
            yield f"{file}{'8' if board.turn else '1'}={becomes}"
    yield "O-O"
    yield "O-O-O"


def legal_meaning(board, text):
    """The one legal move this could be, or None. Captures need an x, and nothing else can have it."""
    found = []
    for move in board.legal_moves:
        piece = board.piece_at(move.from_square).symbol().upper()
        if board.is_castling(move):
            written = {"O-O" if chess.square_file(move.to_square) == 6 else "O-O-O"}
        else:
            to = chess.square_name(move.to_square)
            start = chess.square_name(move.from_square)
            takes = "x" if board.is_capture(move) else ""
            if piece == "P":
                becomes = f"={chess.piece_symbol(move.promotion).upper()}" if move.promotion else ""
                written = {(start[0] + takes if takes else "") + to + becomes}
            else:
                hints = ("", start[0], start[1], start)
                written = {piece + hint + takes + to for hint in hints}
        if text in written:
            found.append(move)
    return found[0] if len(found) == 1 else None


def check_wrong_moves(seed):
    """At some point in a random game, try every move there is, legal or not."""
    pick, checker = random.Random(1000 + seed), Checker()
    for _ in range(WRONG_MOVE_GAMES // JOBS):
        moves = random_game(pick, pick.randint(4, 70))
        board = played(moves)
        text = san_text(moves)
        number = f" {len(moves) // 2 + 1}. " if len(moves) % 2 == 0 else " "
        for attempt in every_way_to_write(board):
            move = legal_meaning(board, attempt)
            if move is None:
                checker.board("illegal moves", text + number + attempt, board.board_fen(),
                              rest=number + attempt)  # fmt: skip
            else:
                board.push(move)
                checker.board("legal moves", text + number + attempt, board.board_fen())
                board.pop()
    return checker.count, checker.problems, Counter()


def check_famous(index):
    """After every move, and with the result on the end."""
    pgn, checker = FAMOUS[index], Checker()
    moves = moves_of(pgn)
    checker.board("famous games", pgn, played(moves).board_fen(), rest=" " + pgn.split()[-1])
    board, position = chess.Board(), 0
    for move in moves:
        position = pgn.index(move, position) + len(move)
        board.push_san(move)
        checker.board("famous games", pgn[:position], board.board_fen())
    return checker.count, checker.problems, Counter()


def check_special(_):
    checker = Checker()
    for group, games in SPECIAL.items():
        for game in games:
            moves = game.split()
            for count in range(1, len(moves) + 1):
                played_so_far = moves[:count]
                expected = played(played_so_far).board_fen()
                checker.board(group, san_text(played_so_far), expected)
    return checker.count, checker.problems, Counter()


def check_written(_):
    checker = Checker()
    for text in STAYS_TEXT:
        checker.text("stays text", text)
    for text, moves in WRITTEN:
        result = text[text.rindex(" ") :] if text.endswith("1/2-1/2") else ""
        checker.board("unusual writing", text, played(moves.split()).board_fen(), result)
    for good, rest in STOPS:
        expected = played(moves_of(good)).board_fen()
        checker.board("stops at a mistake", good + rest, expected, rest)

    for before in STAYS_BEFORE:
        game, plain = shape(before + "1. e4 e5"), shape(before, calt=False)
        checker.check("stays before a game", game[: len(plain)] == plain, repr(before))
        checker.check("stays before a game", len(read(before + "1. e4 e5")[0]) == 1, repr(before))

    # Words around a game are left alone, and one line can have two games.
    e4 = played(["e4"]).board_fen()
    d4 = played(["d4"]).board_fen()
    for text, expected in {
        "White opens 1. e4 here": [e4],
        "(1. e4)": [e4],
        "1. e4 e4 1. d4": [e4],  # still the first game, and it's broken
        "1. e4 * 1. d4 *": [e4, d4],
        '[Round "1"] 1. e4 * [Round "2"] [White "A"] 1. d4 *': [e4, d4],
        '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"] 1. e4 * [Round "2"] 1. d4 *': [d4],
    }.items():
        checker.check("around a game", read(text)[0] == expected, f"{text!r}: {read(text)[0]}")
    return checker.count, checker.problems, Counter()


def paste(tags, moves, result="1-0"):
    """A game as a website gives it, with a clock after every move."""
    text = []
    for index, move in enumerate(moves):
        number = f"{index // 2 + 1}{'.' if index % 2 == 0 else '...'}"
        minutes, seconds = divmod(5990 - index * 7, 600)
        text.append(f"{number} {move} {{[%clk 0:0{minutes}:{seconds / 10:04.1f}]}}")
    return f"{tags}\n\n{' '.join([*text, result])}"


def one_line(pgn):
    """What a browser does to line breaks when white-space is nowrap."""
    return re.sub(r"\s*\n\s*", " ", pgn)


def check_pasted(seed):
    """Whole games with tags and clocks. Here python-chess reads the text as well."""
    pick, checker = random.Random(2000 + seed), Checker()
    games = [moves_of(pgn) for pgn in FAMOUS[seed::JOBS]]
    games += [random_game(pick, 60) for _ in range(PASTED_GAMES // JOBS)]
    for moves in games:
        for tags in TAGS:
            for count in range(1, len(moves) + 1):
                pgn = paste(tags, moves[:count])
                game = chess.pgn.read_game(io.StringIO(pgn))
                board = game.end().board()
                assert not game.errors and board.ply() == count
                checker.board("pasted games, every ply", one_line(pgn), board.board_fen(), " 1-0")
    return checker.count, checker.problems, Counter()


def check_length(_):
    """Knights going back and forth: how long can a game be?"""
    checker = Checker()
    for plies in (80, 200, 600, 2000):
        moves = [("Nf3", "Nf6", "Ng1", "Ng8")[index % 4] for index in range(plies - 1)] + ["a6"]
        moves = moves if plies % 2 == 0 else moves[:-1]
        text = san_text(moves)
        started = time.perf_counter()
        shape(text)
        took = (time.perf_counter() - started) * 1000
        print(f"  {plies} plies, {len(text)} characters: {took:.0f} ms")
        checker.board("long games", text, played(moves).board_fen())
    return checker.count, checker.problems, Counter()


def check_built():
    """The files in fonts/ should match the source."""
    import subprocess
    import tempfile

    script = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
        "import pgn; font = pgn.build(); ttf, _ = font.save(Path(sys.argv[2]));"
        "Path(sys.argv[3]).write_text(' '.join(font.glyph_order))"
    )
    checker = Checker()
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(
            [sys.executable, "-c", script, str(ROOT / "source"), folder, str(NAMES)], check=True
        )
        fresh = (Path(folder) / "ttf" / FONT.name).read_bytes()
    checker.check("built font", FONT.read_bytes() == fresh, "The built font is out of date")
    checker.check("built font", WEB_FONT.stat().st_size < 300 * 1024, "The woff2 is over 300 KB")
    return checker.count, checker.problems, Counter()


def main():
    results = [check_built()]
    jobs = [(check_written, 0), (check_special, 0), (check_length, 0)]
    jobs += [(check_famous, index) for index in range(len(FAMOUS))]
    jobs += [(check_random_games, seed) for seed in range(JOBS)]
    jobs += [(check_pasted, seed) for seed in range(JOBS)]
    jobs += [(check_wrong_moves, seed) for seed in range(JOBS)]
    with ProcessPoolExecutor(min(JOBS, os.cpu_count())) as pool:
        waiting = [pool.submit(job, value) for job, value in jobs]
        results += [job.result() for job in waiting]
    NAMES.unlink()

    count, seen, problems = Counter(), Counter(), []
    for counted, found, covered in results:
        count.update(counted)
        seen.update(covered)
        problems += found
    print("The random games had", ", ".join(f"{n} {what}" for what, n in sorted(seen.items())))
    for problem in problems[:20]:
        print(f"✗ {problem}")
    for group, number in count.items():
        print(f"  {number:6} {group}")
    print(f"{sum(count.values()) - len(problems)} of {sum(count.values())} passed")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
