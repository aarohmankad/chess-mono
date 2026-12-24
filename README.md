<img src="images/hero.png" width="100%" alt="On the left, a FEN string in plain letters, one rank to a row. On the right, the chess board that the same string turns into, with each rank lined up beside its text.">

# Chess Mono

A font that draws a chess board when you type a [FEN](https://en.wikipedia.org/wiki/Forsyth%E2%80%93Edwards_Notation) string. Everything else you type is [Geist Mono](https://github.com/vercel/geist-font).

There's also [a PGN font](#the-pgn-font), which plays through the moves of a game and draws where it's got to. [Try it here](https://aarohmankad.github.io/chess-mono/).

Drawing a board takes no JavaScript. The logic is OpenType substitution rules and the drawing is a colour table, all inside the font file. The text underneath stays FEN, so you can still copy it, search it or paste it anywhere.

The letters are Geist Mono. The build code is adapted from [Smart Fonts](https://github.com/blakecyze/smart-fonts) by Blake Cyze. The chess rules and pieces are original. It isn't an official Vercel font.

## Use

With npm:

```sh
npm install chess-mono
```

```js
import "chess-mono"; // the @font-face rules, for bundlers that handle CSS
```

Or without a bundler:

```html
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/chess-mono@0.2/chess-mono.css">
```

You can also download the [ttf](fonts/ttf/ChessMonoFEN.ttf) to install it, or the [woff2](fonts/woff2/ChessMonoFEN.woff2) for a website:

```css
@font-face {
  font-family: "Chess Mono FEN";
  src: url("ChessMonoFEN.woff2") format("woff2");
}

.fen {
  font-family: "Chess Mono FEN", monospace;
  font-size: 40px;
  line-height: 5.2;        /* the board is 4.8em tall */
  white-space: nowrap;     /* a FEN split across lines can't draw */
  letter-spacing: normal;  /* anything else turns the font off */
}
```

```html
<div class="fen">r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4</div>
```

There's a second palette for dark pages:

```css
@font-palette-values --dark { font-family: "Chess Mono FEN"; base-palette: 1; }

@media (prefers-color-scheme: dark) { .fen { font-palette: --dark; } }
```

You can set your own board colours too. Entry 0 is the light squares and 1 is the dark ones:

```css
@font-palette-values --walnut {
  font-family: "Chess Mono FEN";
  override-colors: 0 #f0d9b5, 1 #b0805a;
}

.fen { font-palette: --walnut; }
```

### Selecting a board

A board is still a row of characters, and nearly all its width belongs to the last one. So by default it's easy to select one character by accident. A font can't change that, but a page can. Put the board in an element of its own:

```html
<span class="fen board">r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR</span>
```

```css
.board {
  -webkit-user-select: all;
  user-select: all;
}
```

One click then selects the whole board, and copying gives the whole placement.

Browsers ignore that inside a text box. For those, [select-board.js](select-board.js) is a small optional script that does the same for any `<textarea class="fen">` or `<textarea class="pgn">`.

**[See it live](https://aarohmankad.github.io/chess-mono/fen.html)**, or open [examples/index.html](examples/index.html), a plain page with all of this working, with a box to type in.

## What draws a board

The first part of a FEN string, the piece placement: 8 ranks with slashes between them, each adding up to exactly 8 files. It draws a rank at a time. Each one appears when you type the slash after it, and the last one when it's full. Anything from the first mistake onwards stays as ordinary Geist Mono, to the right of the board.

A rank of `8` on its own waits until there's a finished rank with a piece in it, so `8/10` and `8/8/2026` stay as text.

It can't have a letter, digit, `/`, `-`, `_` or `.` right before it, and the last rank can't have a letter, digit or `/` right after it. That keeps boards out of links and file paths.

It doesn't check that the position is legal, so you can have nine kings.

## The PGN font

Chess Mono PGN is a second font. Type the moves of a game and it plays through them, then draws the board after the last one:

```html
<div class="pgn">1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7#</div>
```

There's no JavaScript here either, and the text stays [PGN](https://en.wikipedia.org/wiki/Portable_Game_Notation) when you copy it. Download the [ttf](fonts/ttf/ChessMonoPGN.ttf) or the [woff2](fonts/woff2/ChessMonoPGN.woff2) (61 KB). The CSS is a little different, because of how Safari handles spaces:

```css
.pgn {
  font-family: "Chess Mono PGN", monospace;
  font-size: 40px;
  line-height: 5.2;
  white-space: nowrap;     /* the whole game has to be on one line */
  letter-spacing: normal;
  overflow: hidden;        /* Safari leaves room for all the hidden text */
}
```

[examples/pgn.html](examples/pgn.html) has a box to type in.

### Clicking through a game

A font can't tell where you click, so this part takes a small script. Add `data-step` to the board, and give it a width:

```html
<div class="pgn" style="width: 4.8em" data-step>1. e4 e5 2. Nf3 Nc6 3. Bb5 a6</div>
<script src="step-game.js"></script>
```

With npm, `import "chess-mono/step-game.js"` does the same.

Click the right half for the next move and the left half for the previous one, or use the arrow keys, Home and End. It starts at the last move, or wherever `data-move` says: `data-move="0"` is the starting position, which needs the FEN font too. Copying always gives the whole game.

To add your own buttons, or a board that wasn't there when the page loaded, ask for its controller:

```js
const game = StepGame.for(document.querySelector(".pgn"));
game.next();
game.previous();
game.move = 12;             // half-moves, so this is after Black's sixth
game.load("1. d4 Nf6");     // a different game
```

The board fires a `step` event after every change, with `move` and `total` in its `detail`.

### What it understands

- Every kind of move: captures, castling (`O-O` or `0-0`), promotion, en passant, and hints like `Nbd2`, `R1e2` and `Qh4e1`. `+`, `#`, `!` and `?` are allowed but not checked.
- Pins. If two knights could go somewhere but one is pinned to its king, PGN doesn't say which one moved. The font works it out.
- Comments in `{}`, variations in `()` up to three deep, and notes like `$1`. They're skipped.

A game has to start with `1.` and a legal move by White. Other text stays as it is. So does anything after the last legal move, including the result:

| Text | What you see |
| --- | --- |
| `1. e4 e5 2. N` | The board after 1... e5, then ` 2. N` |
| `1. e4 e5 2. Ke3 Nc6` | The board after 1... e5, then ` 2. Ke3 Nc6`, because Ke3 isn't legal |
| `1. e4 e5 1-0` | The board after 1... e5, then ` 1-0` |

It's strict about legality. A move has to be possible, can't leave the king in check, and has to fit exactly one piece. Captures need their `x`, and promotions need their `=`.

It doesn't check move numbers, or whether `+` and `#` are true. Games that start from a set-up position, with a `[FEN "..."]` tag, stay as text.

A game copied from a website usually starts with tags, like `[White "Kasparov"]`. They're hidden, as long as a legal game follows. So are clock times, and a comment after the last move. The result still shows.

### Limits of the PGN font

- **Line breaks.** `white-space: nowrap` turns them into spaces, which is enough in Chromium and Firefox. Safari also needs blank lines and double spaces taken out: `text.replace(/\s+/g, " ")`. In a textarea, every line is separate, so a game has to be on one line. `step-game.js` handles all of this for you.
- **Names in other alphabets.** Cyrillic, Greek, Chinese and Arabic letters, and emoji, aren't in the font, so a tag with one shows as text. Take the tags out first, or use `step-game.js`.
- **Length.** The longest games I got to work were 6,000 half-moves in Chromium (I didn't try longer), 4,838 in Firefox and 1,591 in WebKit. Real games are nearly all under 300. Firefox stops at about 32,000 characters and WebKit at about 10,000, so long comments count too.
- **Speed.** The whole game is played again on every key press. This is how long that takes on an Apple silicon Mac:

  | Half-moves | Chromium | Firefox | WebKit |
  | --- | --- | --- | --- |
  | 80 | 11 ms | 10 ms | 36 ms |
  | 200 | 27 ms | 25 ms | 91 ms |
  | 400 | 54 ms | 50 ms | 183 ms |

- **Safari's layout.** Safari draws the board in the right place, but leaves as much room as the plain text would need. Give the element a width, and don't put anything after it on the same line.
- No more than three spaces in a row, and no unusual word spacing or kerning settings.

## Use your own pieces

The icons are the SVG files in [icons](icons), one per piece, and both colours share a drawing. Edit them or swap them, then [build](#build) the font again.

Each is 600 by 600, which is one square of the board, with two groups:

- `<g id="body">` is the silhouette. Overlapping shapes are merged.
- `<g id="lines">` is for details, like the knight's eye. They're cut out, so the outline colour shows through.

Use filled shapes, because strokes and transforms are ignored. The font adds its own outline, up to 34 units past the body, so leave that much room at the edges. The colours are in `PALETTES` in [source/chess.py](source/chess.py).

## Limits

- It needs a tall line height, or the board covers the lines around it.
- You can't see the caret inside a drawn board, because its characters have no width. Editing with the keyboard still works. `font-feature-settings: "calt" 0` shows the text.
- Any letter spacing other than 0 turns the board off.
- Screen readers read the raw FEN, so add a label if that matters.
- Apps without colour font support show a plain grid with outlined and solid pieces.

I've tested it in Chromium (with and without the GPU), Firefox and WebKit, but not in desktop apps.

## How it works

Font rules can't count, but a glyph can stand for a number. Every FEN character has a copy for each place it could end up, so there's one knight for "third rank, third file" and another for the square beside it. Five passes do the rest:

1. Going forwards, each character looks at the one before it and becomes the copy for the next place along. If nothing fits, the chain stops.
2. If a character reaches the last file of the last rank, the string is a whole board.
3. A slash only gets a place if the rank before it was full, so each one is a safe place to stop. Slashes with only `8`s before them are ruled out.
4. Going backwards from the end of the board, or from the last safe slash, every character becomes its drawn version.
5. Anything left over goes back to being a plain letter.

The drawn glyphs have no width, apart from the last one, which is as wide as the board. So they all start from the same place, and each one is already drawn at the right offset. Every character paints its own squares along with its piece, so it never matters which one a browser draws first.

### How the PGN font works

It starts with the same trick, to work out which characters are moves. Then it uses two more:

1. One glyph can be replaced by many. So each move gets a row of blank working glyphs after it, called cells.
2. A rule can be told to ignore every glyph except a few. The font keeps a list of what was put where, so there's a glyph that means "a white knight is on f3 now". To find out what's on f3, a rule ignores everything that isn't about f3 and looks back for the nearest one.

A single pass goes along the line and fills in the cells. To find the bishop in `Bb5`, some cells start on b5 and walk outwards until they bump into something. Others walk out from the king to check that nothing can take it. Each cell can read what the ones before it found, so the same rules play move 1 and move 100.

[source/movetext.py](source/movetext.py) reads the text and [source/replay.py](source/replay.py) plays the game.

I also tried TrueType hinting, which is a small programming language inside fonts. It can't do this. A hinting program runs on one glyph at a time and can't see the text around it. And in a test, one that moves its glyph 30 pixels did nothing in Chromium, Firefox or WebKit on a Mac, though the same font did work in FreeType.

## Build

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python source/build.py
.venv/bin/python tests/test_font.py
.venv/bin/python tests/test_pgn.py
```

`tests/selecting.py` and `tests/selecting_pgn.py` check that a board selects and copies as one thing, and `tests/stepping.py` clicks through games. `tests/screenshots.py` takes pictures in all three browsers, then checks that every piece shows and that copying gives the FEN back. `tests/screenshots_pgn.py` does the same for the PGN font, and times it. They all need `.venv/bin/playwright install` first.

`tests/test_pgn.py` plays random and famous games through the font and through [python-chess](https://github.com/niklasf/python-chess), and checks that they agree after every move. It also tries thousands of illegal moves.

## Licence

[SIL Open Font License 1.1](LICENSE), the same as Geist and Smart Fonts. The piece icons are original, and under the same licence.
