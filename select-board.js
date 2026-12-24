// Makes a drawn board act as one character when you select it in a textarea.
//
// The font works without this. Elsewhere on a page, `user-select: all` does the same job, but
// browsers ignore that inside a text box. The keyboard still moves through a board one character
// at a time, so you can edit it.

const BOARD_WIDTH = 4.8; // in ems
const LETTER_WIDTH = 0.6;
const GAME_START = /(?<![\p{L}\p{N}\/._-])1\./gu;
const FONT_STYLES = ["fontFamily", "fontSize", "fontWeight", "fontStyle", "fontKerning", "fontFeatureSettings", "letterSpacing", "wordSpacing"];
const CANDIDATE = /(?<![\p{L}\p{N}\/._-])[pnbrqk1-8\/]{15,71}(?![\p{L}\p{N}\/])/giu;

// The same check the font makes: 8 ranks of exactly 8 files, and no two digits in a row.
function isBoard(text) {
  const ranks = text.split("/");
  const files = (rank) => [...rank].reduce((sum, char) => sum + (Number(char) || 1), 0);
  return ranks.length === 8 && !/\d\d/.test(text) && ranks.every((rank) => rank && files(rank) === 8);
}

function boardsIn(text) {
  return [...text.matchAll(CANDIDATE)]
    .filter(([match]) => isBoard(match))
    .map(({ 0: match, index }) => ({ start: index, end: index + match.length }));
}

// Where the drawn game ends can't be read from the text, because the font stops at the first
// illegal move. So lay the line out again where we can measure it. Characters under the board all
// sit within its first few ems, and everything after the game is at least a board's width along.
function measureGames(line, style) {
  const copy = document.createElement("div");
  for (const name of FONT_STYLES) copy.style[name] = style[name];
  Object.assign(copy.style, { position: "fixed", whiteSpace: "pre", visibility: "hidden" });
  copy.textContent = line;
  document.body.append(copy);

  const range = document.createRange();
  const edge = copy.getBoundingClientRect().left;
  const along = (index) => {
    range.setStart(copy.firstChild, index);
    range.collapse(true);
    return range.getBoundingClientRect().left - edge;
  };
  const size = parseFloat(style.fontSize);
  const games = [];
  for (const { index: start } of line.matchAll(GAME_START)) {
    if (games.length && start < games.at(-1).end) continue;
    const left = start && along(start);
    if (along(start + 1) - left > 1) continue; // not drawn, so its 1 has a width
    games.push({ start, end: endOfGame(start, line.length, left + BOARD_WIDTH * size, size, along), left });
  }
  copy.remove();
  return games;
}

// A binary search, but it starts with a guess that's right if what follows is all plain letters.
// In WebKit each look shapes the whole line again, so fewer is better.
function endOfGame(low, high, right, size, along) {
  let past = along(high) - right;
  let next = high - Math.round(past / (LETTER_WIDTH * size));
  while (past > 1 && high - low > 1) {
    if (next <= low || next >= high) next = (low + high) >> 1;
    const found = along(next) - right;
    if (found < -1) low = next;
    else [high, past] = [next, found];
    next = (low + high) >> 1;
  }
  return high;
}

// The games on the lines that the selection touches.
let measured = {};
function gamesIn(box) {
  const { value, selectionStart, selectionEnd } = box;
  const style = getComputedStyle(box);
  const first = value.lastIndexOf("\n", selectionStart - 1) + 1;
  const last = value.indexOf("\n", selectionEnd);
  const text = value.slice(first, last < 0 ? value.length : last);
  const key = [text, ...FONT_STYLES.map((name) => style[name])].join("\n");
  if (measured.key !== key) {
    let offset = 0;
    const games = text.split("\n").flatMap((line) => {
      const start = offset;
      offset += line.length + 1;
      return measureGames(line, style).map((game) => ({ ...game, start: start + game.start, end: start + game.end }));
    });
    // Finding none might mean the font hasn't loaded yet, so look again next time.
    measured = { key: games.length ? key : null, games };
  }
  return measured.games.map((game) => ({ ...game, start: first + game.start, end: first + game.end }));
}

const isGame = (box) => box.matches(".pgn");
const drawnIn = (box) => (isGame(box) ? gamesIn(box) : boardsIn(box.value));

// Grow a selection that covers part of a board until it covers all of it.
function selectWholeBoards(box, pointers = []) {
  let { selectionStart: start, selectionEnd: end } = box;
  if (start === end) return;
  for (const board of drawnIn(box)) {
    // Nearly all of a board is its last character, so a drag can stop on it without selecting it.
    const touched = isGame(box) && board.end === start && pointers.some((x) => isOver(box, board, x));
    if (touched || (board.start < end && board.end > start)) {
      start = Math.min(start, board.start);
      end = Math.max(end, board.end);
    }
  }
  if (start !== box.selectionStart || end !== box.selectionEnd) {
    box.setSelectionRange(start, end, box.selectionDirection);
  }
}

// The board under the pointer, if there is one. The caret only gives us the line.
function boardAt(box, clientX) {
  const caret = box.selectionStart;
  const board = drawnIn(box).find(({ start, end }) => start <= caret && caret <= end);
  return board && isOver(box, board, clientX) ? board : null;
}

function widthBefore(box, board, style) {
  const pen = document.createElement("canvas").getContext("2d");
  pen.font = `${style.fontSize} ${style.fontFamily}`;
  const line = box.value.lastIndexOf("\n", board.start - 1) + 1;
  return pen.measureText(box.value.slice(line, board.start)).width;
}

function isOver(box, board, clientX) {
  const style = getComputedStyle(box);
  const before = board.left ?? widthBefore(box, board, style);
  const inside = parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
  const left = box.getBoundingClientRect().left + inside - box.scrollLeft + before;
  const right = left + BOARD_WIDTH * parseFloat(style.fontSize);
  return left <= clientX && clientX <= right;
}

for (const box of document.querySelectorAll("textarea.fen, textarea.pgn")) {
  box.addEventListener("click", (event) => {
    if (box.selectionStart === box.selectionEnd) {
      const board = boardAt(box, event.clientX);
      if (board) box.setSelectionRange(board.start, board.end);
    }
  });
  // A drag can end outside the box, so listen for that everywhere.
  box.addEventListener("pointerdown", ({ clientX: from }) => {
    addEventListener("pointerup", ({ clientX: to }) => {
      setTimeout(() => selectWholeBoards(box, [from, to]));
    }, { once: true });
  });
  box.addEventListener("copy", () => selectWholeBoards(box));
}
