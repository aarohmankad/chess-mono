"""Reads the piece icons in icons/*.svg and turns them into font outlines.

An icon is a 600 by 600 square, which is one square of the board. It has two groups:

    <g id="body">   the silhouette. Overlapping shapes are merged into one.
    <g id="lines">  details that are cut out of the body, so the outline colour shows through.

Only filled shapes count. Strokes are there so the file looks right in a browser: the font draws
its own outline, by growing the body.
"""

import xml.etree.ElementTree as ElementTree
from functools import cache
from pathlib import Path
from typing import NamedTuple

import pathops
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib import SVGPath

ICONS_FOLDER = Path(__file__).resolve().parent.parent / "icons"
ICON_SIZE = 600
NAMES = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen", "k": "king"}

FLIP = (1, 0, 0, -1, 0, ICON_SIZE)  # y goes down in an SVG and up in a font
SMOOTHNESS = 0.8  # how far a curve may stray from the drawing, in font units


class Icon(NamedTuple):
    body: pathops.Path  # everything inside the edge
    fill: pathops.Path  # the body without its lines


@cache
def load(letter):
    """The icon for a piece, from its FEN letter. Both colours share one drawing."""
    path = ICONS_FOLDER / f"{NAMES[letter.lower()]}.svg"
    svg = ElementTree.parse(path).getroot()
    if svg.get("viewBox") != f"0 0 {ICON_SIZE} {ICON_SIZE}":
        raise ValueError(f'{path.name} needs viewBox="0 0 {ICON_SIZE} {ICON_SIZE}"')
    body, lines = group(svg, "body"), group(svg, "lines")
    if not body.area:
        raise ValueError(f'{path.name} has nothing in <g id="body">')
    return Icon(body, pathops.op(body, lines, pathops.PathOp.DIFFERENCE))


def group(svg, name):
    """All the shapes in one group, merged. Empty if the icon doesn't have that group."""
    merged = pathops.Path()
    found = svg.find(f".//*[@id='{name}']")
    for shape in found.iter() if found is not None else []:
        alone = pathops.Path()
        wrapper = ElementTree.Element("svg")
        wrapper.append(ElementTree.Element(shape.tag, shape.attrib))
        SVGPath.fromstring(ElementTree.tostring(wrapper), transform=FLIP).draw(alone.getPen())
        merged = pathops.op(merged, alone, pathops.PathOp.UNION)
    return merged


def grown(path, by):
    """The same shape, bigger by this much on every side."""
    edge = pathops.Path(path)
    edge.stroke(2 * by, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
    edge.convertConicsToQuads()
    return pathops.op(path, edge, pathops.PathOp.UNION)


def without(path, hole):
    return pathops.op(path, hole, pathops.PathOp.DIFFERENCE)


def glyph(path):
    """A path as a TrueType glyph, with its ink drawn clockwise."""
    path = pathops.Path(path)
    path.simplify(clockwise=True)
    pen = TTGlyphPen(None)
    path.draw(Cu2QuPen(pen, max_err=SMOOTHNESS, reverse_direction=False))
    return pen.glyph()
