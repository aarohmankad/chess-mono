// Makes a drawn board act as one character when you select it in a textarea.
//
// The font works without this. Elsewhere on a page, `user-select: all` does the same job, but
// browsers ignore that inside a text box. The keyboard still moves through a board one character
// at a time, so you can edit it.

const BOARD_WIDTH = 4.8; // in ems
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

// Grow a selection that covers part of a board until it covers all of it.
function selectWholeBoards(box) {
  let { selectionStart: start, selectionEnd: end } = box;
  if (start === end) return;
  for (const board of boardsIn(box.value)) {
    if (board.start < end && board.end > start) {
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
  const board = boardsIn(box.value).find(({ start, end }) => start <= caret && caret <= end);
  if (!board) return null;

  const style = getComputedStyle(box);
  const pen = document.createElement("canvas").getContext("2d");
  pen.font = `${style.fontSize} ${style.fontFamily}`;
  const line = box.value.lastIndexOf("\n", board.start - 1) + 1;
  const before = pen.measureText(box.value.slice(line, board.start)).width;
  const inside = parseFloat(style.borderLeftWidth) + parseFloat(style.paddingLeft);
  const left = box.getBoundingClientRect().left + inside - box.scrollLeft + before;
  const right = left + BOARD_WIDTH * parseFloat(style.fontSize);
  return left <= clientX && clientX <= right ? board : null;
}

for (const box of document.querySelectorAll("textarea.fen")) {
  box.addEventListener("click", (event) => {
    if (box.selectionStart === box.selectionEnd) {
      const board = boardAt(box, event.clientX);
      if (board) box.setSelectionRange(board.start, board.end);
    }
  });
  // A drag can end outside the box, so listen for that everywhere.
  box.addEventListener("pointerdown", () => {
    addEventListener("pointerup", () => setTimeout(() => selectWholeBoards(box)), { once: true });
  });
  box.addEventListener("copy", () => selectWholeBoards(box));
}
