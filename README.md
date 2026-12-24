<img src="images/hero.png" width="100%" alt="On the left, a FEN string in plain letters, one rank to a row. On the right, the chess board that the same string turns into, with each rank lined up beside its text.">

# Chess Mono

A font that draws a chess board when you type a [FEN](https://en.wikipedia.org/wiki/Forsyth%E2%80%93Edwards_Notation) string. Everything else you type is [Geist Mono](https://github.com/vercel/geist-font).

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
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/chess-mono@0.1/chess-mono.css">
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

Browsers ignore that inside a text box. For those, [select-board.js](select-board.js) is a small optional script that does the same for any `<textarea class="fen">`.

**[See it live](https://aarohmankad.github.io/chess-mono/)**, or open [examples/index.html](examples/index.html), a plain page with all of this working, with a box to type in.

## What draws a board

The first part of a FEN string, the piece placement: 8 ranks with slashes between them, each adding up to exactly 8 files. It draws a rank at a time. Each one appears when you type the slash after it, and the last one when it's full. Anything from the first mistake onwards stays as ordinary Geist Mono, to the right of the board.

A rank of `8` on its own waits until there's a finished rank with a piece in it, so `8/10` and `8/8/2026` stay as text.

Drawing a rank at a time is newer than 0.1.0, the version on npm, which waits for the whole board. The font files here have it.

It can't have a letter, digit, `/`, `-`, `_` or `.` right before it, and the last rank can't have a letter, digit or `/` right after it. That keeps boards out of links and file paths.

It doesn't check that the position is legal, so you can have nine kings.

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

## Build

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python source/build.py
.venv/bin/python tests/test_font.py
```

`tests/selecting.py` checks that a board selects and copies as one thing. `tests/screenshots.py` takes pictures in all three browsers, then checks that every piece shows and that copying gives the FEN back. They both need `.venv/bin/playwright install` first.

## Licence

[SIL Open Font License 1.1](LICENSE), the same as Geist and Smart Fonts. The piece icons are original, and under the same licence.
