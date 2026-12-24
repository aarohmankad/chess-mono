"""Geist Mono, with room to add glyphs, colours and rules.

Cut down from the engine in Smart Fonts by Blake Cyze. The rules only change what's
drawn, so selecting and copying still land on the text you typed.
"""

from pathlib import Path

from fontTools import subset
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from rules import LANGUAGES

BASE = Path(__file__).resolve().parent / "geist" / "GeistMono-Regular.ttf"

VERSION = "0.200"
COPYRIGHT = (
    "Copyright 2024 The Geist Project Authors (https://github.com/vercel/geist-font). "
    "Copyright 2026 Blake Cyze (https://github.com/blakecyze/smart-fonts). "
    "Copyright 2026 Aaroh Mankad (https://github.com/aarohmankad/chess-mono)."
)
DESIGNERS = "Vercel and basement.studio; Aaroh Mankad"
WEBSITE = "https://github.com/aarohmankad/chess-mono"
LICENCE_URL = "https://openfontlicense.org"
LICENCE = (
    "This Font Software is licensed under the SIL Open Font License, Version 1.1. "
    f"This license is available with a FAQ at: {LICENCE_URL}"
)

LATIN = [
    *range(0x20, 0x7F),
    *range(0xA0, 0x100),
    *map(ord, "Œœ–—‘’“”•…€™←↑→↓−⇧"),
]


class Font:
    def __init__(self, family, about, palettes, tables=("GSUB",), letters=LATIN):
        """palettes is a list of {colour name: "#rrggbb"}, all with the same names.

        tables is what the rules are for. GSUB swaps glyphs, GPOS moves them and GDEF sorts them.
        letters is the code points to keep from Geist Mono.
        """
        self.font = load_base(letters)
        self.family = family
        self.about = about
        self.tables = tables
        self.palettes = palettes
        self.colours = {name: index for index, name in enumerate(palettes[0])}
        self.characters = self.font.getBestCmap()  # {code point: glyph name}
        self.glyph_order = list(self.font.getGlyphOrder())
        self.layers = {}  # {glyph: its coloured layers}
        self.placed = {}  # {(shape, dx, dy): glyph}, see place()
        self.rules = []

    @property
    def middle(self):
        """The height that lines are centred on, halfway between the ascender and descender."""
        return (self.font["hhea"].ascent + self.font["hhea"].descent) // 2

    # Looking glyphs up

    def glyph(self, char):
        return self.characters[ord(char)]

    def glyphs(self, chars):
        return [self.glyph(char) for char in chars]

    def letters_and_digits(self):
        return [name for code, name in self.characters.items() if chr(code).isalnum()]

    def width(self, glyph):
        return self.font["hmtx"][glyph][0]

    # Adding glyphs

    def put(self, name, glyph, width=0):
        """Add a finished glyph to the end of the font."""
        if name in self.font["hmtx"].metrics:
            raise ValueError(f"There's already a glyph called {name}")
        outlines = self.font["glyf"]
        self.glyph_order.append(name)
        outlines.glyphs[name] = glyph
        if glyph.numberOfContours:
            glyph.recalcBounds(outlines)
        self.font["hmtx"][name] = (width, getattr(glyph, "xMin", 0))
        return name

    def combine(self, name, parts, width=0):
        """Add a glyph made of others, each one (glyph, dx, dy). With no parts, it's blank."""
        pen = TTGlyphPen(self.font["glyf"].glyphs)
        for part, dx, dy in parts:
            pen.addComponent(part, (1, 0, 0, 1, dx, dy))
        return self.put(name, pen.glyph(), width)

    def place(self, shape, dx, dy):
        """A shape somewhere else, as a glyph of its own. Colour layers can't be moved."""
        key = (shape, dx, dy)
        if key not in self.placed:
            self.placed[key] = self.combine(f"_{len(self.placed)}", [key])
        return self.placed[key]

    def paint(self, glyph, layers):
        """Colour a glyph. Each layer is (shape, colour name), from the bottom up."""
        self.layers[glyph] = [(shape, self.colours[colour]) for shape, colour in layers]

    # Saving

    def save(self, folder):
        """Write ttf/<Name>.ttf and woff2/<Name>.woff2, and return both paths."""
        name = self.family.replace(" ", "")
        ttf = folder / "ttf" / f"{name}.ttf"
        woff2 = folder / "woff2" / f"{name}.woff2"
        ttf.parent.mkdir(parents=True, exist_ok=True)
        woff2.parent.mkdir(parents=True, exist_ok=True)

        self.font.setGlyphOrder(self.glyph_order)
        self.font["glyf"].setGlyphOrder(self.glyph_order)
        self.font["maxp"].numGlyphs = len(self.glyph_order)
        rules = "\n".join([LANGUAGES, *self.rules])
        addOpenTypeFeaturesFromString(self.font, rules, tables=self.tables)
        self.write_colours()
        self.write_names()
        self.font["post"].formatType = 3.0  # leaves the glyph names out, which saves space
        self.font["head"].fontRevision = float(VERSION)
        self.font.save(ttf)

        web_font = TTFont(ttf, recalcTimestamp=False)
        web_font.flavor = "woff2"
        web_font.save(woff2)
        return ttf, woff2

    def write_colours(self):
        glyph_ids = self.font.getReverseGlyphMap()
        self.font["COLR"] = buildCOLR(self.layers, version=0, glyphMap=glyph_ids)
        self.font["CPAL"] = buildCPAL(
            [[to_rgba(palette[name]) for name in self.colours] for palette in self.palettes]
        )

    def write_names(self):
        """What font menus show, numbered the way the OpenType spec numbers them."""
        postscript_name = self.family.replace(" ", "") + "-Regular"
        names = {
            0: COPYRIGHT,
            1: self.family,
            2: "Regular",
            3: f"{VERSION};{postscript_name}",
            4: self.family,
            5: f"Version {VERSION}",
            6: postscript_name,
            9: DESIGNERS,
            10: self.about,
            11: WEBSITE,
            13: LICENCE,
            14: LICENCE_URL,
        }
        windows_english = (3, 1, 0x409)
        mac_english = (1, 0, 0)
        table = self.font["name"]
        table.names = []
        for number, text in names.items():
            table.setName(text, number, *windows_english)
            if number in (1, 2, 4, 6):
                table.setName(text, number, *mac_english)


def load_base(letters):
    """Geist Mono cut down to these letters, without hinting, and with only its kerning kept."""
    # Keeping the old timestamp means the same input always makes the same file.
    font = TTFont(BASE, recalcTimestamp=False)

    options = subset.Options()
    options.layout_features = ["kern"]
    options.hinting = False
    options.name_IDs = ["*"]
    options.notdef_outline = True
    options.glyph_names = True
    options.drop_tables += ["meta", "gasp", "GSUB"]

    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=letters)
    subsetter.subset(font)
    return font


def to_rgba(colour):
    """'#rrggbb' as four numbers from 0 to 1."""
    return (*(channel / 255 for channel in bytes.fromhex(colour.lstrip("#"))), 1)
