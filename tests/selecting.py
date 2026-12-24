"""Checks that a board on the example page selects and copies as one thing, in real browsers.

python tests/selecting.py
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).resolve().parent.parent / "examples" / "index.html").as_uri()
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
STALEMATE = "8/8/8/8/8/4k3/4p3/4K3"
FISCHER = "r3r1k1/pp3pbp/1qp3p1/2B5/2BP2b1/Q1n2N2/P4PPP/3R1K1R"
ACROSS = (0.1, 0.3, 0.5, 0.7, 0.95)  # where to click, as a share of the board's width


def check(name):
    problems = []

    def expect(what, found, wanted):
        if found != wanted:
            problems.append(f"{what}: wanted {wanted!r}, got {found!r}")

    with sync_playwright() as playwright:
        browser = getattr(playwright, name).launch()
        page = browser.new_page(viewport={"width": 1000, "height": 1300})
        page.goto(PAGE)
        page.evaluate("document.fonts.ready")
        box = page.locator("#try")
        text = box.input_value()

        def drag(start, end):
            page.mouse.move(*start)
            page.mouse.down()
            page.mouse.move(*end, steps=5)
            page.mouse.up()
            page.wait_for_timeout(50)

        def copied():
            """Copy with the keyboard, and read it back by pasting into a box of its own."""
            page.keyboard.press("ControlOrMeta+c")
            page.evaluate(
                "document.body.append(Object.assign(document.createElement('textarea'), {id: 'paste'}))"
            )
            page.locator("#paste").focus()
            page.keyboard.press("ControlOrMeta+v")
            found = page.locator("#paste").input_value()
            page.evaluate("document.getElementById('paste').remove()")
            return found

        for what, place, board in (
            ("figure", page.locator(".board").first, START),
            ("sentence", page.locator(".sentence .board"), STALEMATE),
        ):
            area = place.bounding_box()
            middle = area["y"] + area["height"] / 2
            for share in ACROSS:
                page.mouse.click(5, 5)
                page.mouse.click(area["x"] + area["width"] * share, middle)
                expect(f"click {what} at {share}", copied(), board)
            page.mouse.click(5, 5)
            drag(
                (area["x"] + area["width"] * 0.3, middle), (area["x"] + area["width"] * 0.8, middle)
            )
            expect(f"drag in {what}", copied(), board)

        area = box.bounding_box()
        size = float(box.evaluate("box => parseFloat(getComputedStyle(box).fontSize)"))
        left, middle, width = area["x"] + 21, area["y"] + 2.6 * size + 9, 4.8 * size
        for share in ACROSS:
            page.mouse.click(5, 5)
            page.mouse.click(left + width * share, middle)
            page.wait_for_timeout(50)
            expect(f"click box at {share}", copied(), FISCHER)
        for start, end in ((0.3, 0.8), (0.9, 0.2), (0.1, 0.4)):
            page.mouse.click(5, 5)
            drag((left + width * start, middle), (left + width * end, middle))
            expect(f"drag box {start} to {end}", copied(), FISCHER)

        page.mouse.click(left + width + size * 2, middle)  # the text after the board
        page.wait_for_timeout(50)
        selected = box.evaluate("box => box.selectionEnd - box.selectionStart")
        expect("click after the board selects", selected, 0)

        box.evaluate(f"box => box.setSelectionRange({len(FISCHER)}, {len(FISCHER)})")
        box.focus()
        page.keyboard.press("Shift+ArrowLeft")
        expect("copy part of a board with the keyboard", copied(), FISCHER)

        box.focus()
        box.evaluate(f"box => box.setSelectionRange({len(FISCHER)}, {len(FISCHER)})")
        page.keyboard.press("Backspace")
        expect("backspace", box.input_value(), text.replace(FISCHER, FISCHER[:-1]))
        browser.close()
    print("\n  ".join([f"{name}: {'ok' if not problems else 'FAILED'}", *problems]))
    return not problems


def main():
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(check, ("chromium", "firefox", "webkit")))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
