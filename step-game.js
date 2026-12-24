// Lets you step through a game drawn by Chess Mono PGN, by clicking on the board.
//
// The font draws a game without this. But it can't see clicks, so this keeps the whole game and
// gives the element only the moves so far. The font draws whatever is there.
//
//   <div class="pgn board" data-step>1. e4 e5 2. Nf3 Nc6</div>

const StepGame = typeof document !== "undefined" && (() => { // does nothing on a server
  const PGN = '"Chess Mono PGN"';
  const FEN = '"Chess Mono FEN"';
  const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
  const BOARD_WIDTH = 4.8; // in ems
  const DRAG = 8; // pixels. Moving further than this between press and release isn't a click

  // Reading the text. This follows source/movetext.py, but it only finds where moves end. The font
  // decides if they're legal.
  const GAME = /(?<![\p{L}\p{N}\/_.-])1\./u;
  const TAGS = /^\s*(?:\[\w+\s+"(?:\\.|[^"\\])*"\]\s*)+(?=1\.)/u; // like [White "Someone"]
  const SKIPPED = /\s+|\d+\.+|\$\d*|\{[^}]*\}/y;
  // Without a + or # or so on, a move can't have a letter, a digit or one of / _ . - right after it.
  const MOVE =
    /(?:[O0]-[O0](?:-[O0])?|[NBRQK][a-h]?[1-8]?x?[a-h][1-8]|[a-h](?:x[a-h])?(?:[2-7]|[18]=[NBRQ]))(?:[+#][!?]*|[!?]+|(?![\p{L}\p{N}\/_.-]))/uy;

  function matchAt(pattern, text, at) {
    pattern.lastIndex = at;
    return pattern.exec(text)?.[0];
  }

  // Where a variation ends, or -1 if it doesn't. A bracket inside a comment doesn't count.
  function variationEnd(text, at) {
    let depth = 0;
    for (; at < text.length; at++) {
      if (text[at] === "{") {
        const comment = matchAt(SKIPPED, text, at);
        if (!comment) return -1;
        at += comment.length - 1;
      }
      if (text[at] === "(") depth++;
      if (text[at] === ")" && --depth === 0) return at + 1;
    }
    return -1;
  }

  // Where the first move's number is, or -1. A game with a FEN tag doesn't start from the usual
  // position, so the font can't play it.
  function gameStart(text) {
    const tags = text.match(TAGS)?.[0] ?? "";
    if (/\[FEN\s/.test(tags)) return -1;
    return tags.length || text.search(GAME);
  }

  // The font needs a game on one line, and Safari needs its spaces one at a time.
  const oneLine = (text) => text.replace(/\s+/g, " ");

  function readMoves(text) {
    const moves = [];
    let at = gameStart(text);
    while (at >= 0 && at < text.length) {
      const skipped = matchAt(SKIPPED, text, at);
      if (skipped) {
        at += skipped.length;
      } else if (text[at] === "(") {
        at = variationEnd(text, at);
      } else {
        const san = matchAt(MOVE, text, at);
        if (!san) break;
        const side = moves.length % 2 ? "black" : "white";
        const number = Math.floor(moves.length / 2) + 1;
        moves.push({ number, side, san, start: at, end: at + san.length });
        at += san.length;
      }
    }
    return moves;
  }

  // Asking the font. If it draws all of a text, the text is exactly as wide as a board. Anything it
  // turns down is left as plain letters, which take up room.
  const pen = document.createElement("canvas").getContext("2d");

  function draws(text, font) {
    pen.font = `100px ${font}`;
    pen.textRendering = "optimizeLegibility"; // or Chromium shapes each word on its own
    return Math.abs(pen.measureText(text).width - BOARD_WIDTH * 100) < 1;
  }

  function drawsGame(game) {
    // 8 plain letters are as wide as a board too. A second dot changes that, and the font allows it.
    return draws(game.length === 8 ? game.replace("1.", "1..") : game, PGN);
  }

  // The moves the font accepts. It stops at the first bad one, so we can search by halves.
  function goodMoves(text) {
    const moves = readMoves(text);
    if (!drawsGame("1. e4")) return moves; // the font isn't here, or not yet, so we can't ask
    const from = gameStart(text);
    const good = (count) => drawsGame(oneLine(text.slice(from, moves[count - 1].end)));
    let [low, high] = [0, moves.length];
    let middle = high; // nearly always, they're all good
    while (low < high) {
      if (good(middle)) low = middle;
      else high = middle - 1;
      middle = Math.ceil((low + high) / 2);
    }
    return moves.slice(0, low);
  }

  let canDrawStart = true; // until we know otherwise

  // The FEN font draws the starting position, so it needs the PGN font's palettes under the same
  // names. This goes first in the page, so that the page's own styles win.
  function addStyles() {
    const palettes = ['@font-palette-values --dark-pgn { font-family: "Chess Mono PGN"; base-palette: 1; }'];
    for (const sheet of document.styleSheets) {
      try {
        for (const { cssText } of sheet.cssRules) {
          if (/^@font-palette-values[^{]*\{[^}]*Chess Mono PGN/.test(cssText)) palettes.push(cssText);
        }
      } catch {
        // A stylesheet from another site, which we aren't allowed to read.
      }
    }
    const style = document.createElement("style");
    style.textContent = `
      ${palettes.join("\n").replaceAll("Chess Mono PGN", "Chess Mono FEN")}
      :where([data-step]) { cursor: pointer; touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
      /* Not focus-visible, because Firefox can leave that off when you switch from mouse to keys. */
      :where([data-step]):focus { outline: 3px solid currentColor; outline-offset: 3px; }
    `;
    document.head.prepend(style);
  }

  // For screen readers, when something other than the board itself changes the move.
  const status = document.createElement("div");
  status.setAttribute("role", "status");
  status.style.cssText =
    "position: fixed; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); -webkit-user-select: none; user-select: none;";

  const controllers = new WeakMap();

  class Controller {
    #element;
    #node = document.createTextNode("");
    #font; // what the element's own style says, if anything
    #text;
    #move;
    #from; // where the board starts in the text we show

    constructor(element) {
      this.#element = element;
      this.#font = element.style.fontFamily;
      this.#text = element.textContent;
      this.moves = goodMoves(this.#text);
      const move = element.dataset.move?.trim();
      this.#move = this.#clamp(move ? Number(move) : NaN);

      element.dataset.step ??= "";
      if (!element.hasAttribute("tabindex")) element.tabIndex = 0;
      element.setAttribute("role", "slider");
      if (!element.hasAttribute("aria-label") && !element.hasAttribute("aria-labelledby")) {
        element.setAttribute("aria-label", "Chess game");
      }
      this.#listen();
      this.#render();
    }

    get text() {
      return this.#text;
    }

    get move() {
      return this.#move;
    }

    set move(move) {
      const before = this.#move;
      this.#move = this.#clamp(Number(move));
      if (this.#move === before) return;
      this.#changed();
      if (document.activeElement !== this.#element) status.textContent = this.#describe();
    }

    next() {
      this.move++;
    }

    previous() {
      this.move--;
    }

    load(text) {
      this.#text = String(text);
      this.moves = goodMoves(this.#text);
      this.#move = this.moves.length;
      this.#changed();
    }

    // Once the fonts have loaded, we can find out which moves are good.
    recheck() {
      const [total, move] = [this.moves.length, this.#move];
      this.moves = goodMoves(this.#text);
      this.#move = this.#clamp(move);
      if (this.moves.length !== total || this.#move !== move) this.#changed();
    }

    // Put the whole game in the element for a moment, so the browser can copy it.
    showAll() {
      this.#node.data = this.#text;
      setTimeout(() => this.#render());
    }

    get #first() {
      return canDrawStart ? 0 : Math.min(1, this.moves.length);
    }

    // Anything that isn't a number means the last move.
    #clamp(move) {
      if (Number.isNaN(move)) return this.moves.length;
      return Math.max(this.#first, Math.min(this.moves.length, Math.trunc(move)));
    }

    #describe() {
      if (!this.moves.length) return "No moves";
      if (!this.#move) return "Starting position";
      const { number, side, san } = this.moves[this.#move - 1];
      return `Move ${number}, ${side}, ${san}`;
    }

    #render() {
      const element = this.#element;
      const atStart = this.moves.length > 0 && this.#move === 0;
      const last = this.moves[this.#move - 1];
      const from = gameStart(this.#text);
      const before = TAGS.test(this.#text) ? "" : oneLine(this.#text.slice(0, from)); // not the tags
      if (atStart) this.#node.data = before + START;
      else this.#node.data = last ? before + oneLine(this.#text.slice(from, last.end)) : this.#text;
      this.#from = before.length;
      if (this.#node.parentNode !== element || element.childNodes.length > 1) {
        element.replaceChildren(this.#node);
      }
      element.style.fontFamily = atStart ? `${FEN}, monospace` : this.#font;
      element.setAttribute("aria-valuemin", this.#first);
      element.setAttribute("aria-valuemax", this.moves.length);
      element.setAttribute("aria-valuenow", this.#move);
      element.setAttribute("aria-valuetext", this.#describe());
    }

    #changed() {
      this.#render();
      const detail = { move: this.#move, total: this.moves.length };
      this.#element.dispatchEvent(new CustomEvent("step", { bubbles: true, detail }));
    }

    // Which half of the board this is: -1 for the left, 1 for the right, 0 if it's off the board.
    // The element can be wider than the board, and in Safari so can the text.
    #half(clientX) {
      if (!this.moves.length) return 0;
      const range = document.createRange();
      range.setStart(this.#node, this.#from);
      range.setEnd(this.#node, this.#from + 1);
      const width = BOARD_WIDTH * parseFloat(getComputedStyle(this.#element).fontSize);
      const across = (clientX - range.getBoundingClientRect().left) / width;
      if (across < 0 || across > 1) return 0;
      return across < 0.5 ? -1 : 1;
    }

    #listen() {
      const element = this.#element;
      let pressed = null;
      element.addEventListener("mousedown", (event) => {
        pressed = null;
        const { button, shiftKey, ctrlKey, metaKey, altKey } = event;
        if (button || shiftKey || ctrlKey || metaKey || altKey || !this.#half(event.clientX)) return;
        pressed = event;
        event.preventDefault(); // or it would select the text
        getSelection().removeAllRanges();
        element.focus({ preventScroll: true });
        element.style.outline = "none"; // the focus ring is for the keyboard
      });
      element.addEventListener("blur", () => (element.style.outline = ""));
      element.addEventListener("click", (event) => {
        if (!pressed) return;
        const moved = Math.hypot(event.clientX - pressed.clientX, event.clientY - pressed.clientY);
        pressed = null;
        if (moved <= DRAG) this.move += this.#half(event.clientX);
      });
      element.addEventListener("keydown", (event) => {
        element.style.outline = "";
        if (event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) return;
        const { key } = event;
        if (key === "ArrowRight") this.next();
        else if (key === "ArrowLeft") this.previous();
        else if (key === "Home") this.move = 0;
        else if (key === "End") this.move = this.moves.length;
        else return;
        event.preventDefault();
      });
    }
  }

  // Copying. A board always copies as its whole game.

  const focused = () => getSelection().isCollapsed && controllers.get(document.activeElement);

  function isSelected(element, range) {
    if (!range.intersectsNode(element)) return false;
    const inside = document.createRange();
    inside.selectNodeContents(element);
    if (element.contains(range.startContainer)) inside.setStart(range.startContainer, range.startOffset);
    if (element.contains(range.endContainer)) inside.setEnd(range.endContainer, range.endOffset);
    return !inside.collapsed && inside.toString() !== "";
  }

  document.addEventListener("copy", (event) => {
    if (event.defaultPrevented) return;
    const copyGame = (controller) => {
      event.clipboardData.setData("text/plain", controller.text);
      event.preventDefault();
    };
    if (focused()) return copyGame(focused());

    const selection = getSelection();
    if (selection.isCollapsed) return;
    const range = selection.getRangeAt(0).cloneRange();
    const elements = [...document.querySelectorAll("[data-step]")].filter(
      (element) => controllers.has(element) && isSelected(element, range),
    );
    if (!elements.length) return;
    const [first, last] = [elements[0], elements.at(-1)];
    const startsInside = first.contains(range.startContainer);
    const endsInside = last.contains(range.endContainer);
    if (startsInside && endsInside && first === last) return copyGame(controllers.get(first));

    // The browser copies the rest of the page better than we could, so let it.
    for (const element of elements) controllers.get(element).showAll();
    if (!startsInside && !endsInside) return;
    const selectWholeBoards = () => {
      if (startsInside) range.setStart(first.firstChild, 0);
      if (endsInside) range.setEnd(last.firstChild, last.firstChild.length);
      selection.removeAllRanges();
      selection.addRange(range);
    };
    selectWholeBoards();
    setTimeout(selectWholeBoards); // changing the text back moves the ends
  });

  // Safari doesn't try to copy when nothing is selected, unless this is cancelled.
  document.addEventListener("beforecopy", (event) => {
    if (focused()) event.preventDefault();
  });

  function controllerFor(element) {
    if (!controllers.has(element)) controllers.set(element, new Controller(element));
    return controllers.get(element);
  }

  function setUp() {
    addStyles();
    document.body.append(status);
    const elements = () => document.querySelectorAll(".pgn[data-step]");
    elements().forEach(controllerFor);
    const fonts = [document.fonts.load(`40px ${PGN}`, "1. e4"), document.fonts.load(`40px ${FEN}`, START)];
    Promise.allSettled(fonts).then(() => {
      canDrawStart = draws(START, FEN);
      document.querySelectorAll("[data-step]").forEach((element) => controllers.get(element)?.recheck());
    });
  }

  if (document.readyState === "loading") addEventListener("DOMContentLoaded", setUp);
  else setUp();

  return { for: controllerFor };
})();

if (StepGame) window.StepGame = StepGame;
