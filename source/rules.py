"""Small helpers for writing OpenType rules. From Smart Fonts by Blake Cyze.

The rules themselves are in Adobe's feature language. The parts used here:

    sub a b' by b.new;      a b after an a becomes b.new
    ignore sub c a';        leave that a alone when a c comes first
    rsub a' b by a.new;     like sub, but works from the end of the line backwards

The ' marks the letters that change. The rest is what has to be around them.
"""

LANGUAGES = "languagesystem DFLT dflt;\nlanguagesystem latn dflt;\n"


def lookup(name, *rules):
    """One pass over the text. Each letter takes the first rule that fits, reading top to bottom."""
    return block("lookup", name, rules)


def feature(tag, *lookups):
    """A feature an app can switch on. calt is on by default."""
    return block("feature", tag, lookups)


def block(kind, name, lines):
    body = "\n".join(lines)
    return f"{kind} {name} {{\n{body}\n}} {name};\n"


def glyph_class(glyphs):
    """Any one of these glyphs: [a b c]."""
    return "[" + " ".join(dict.fromkeys(glyphs)) + "]"


# The PGN font also uses these


def sweep(name, *rules):
    """A lookup that sees every glyph. The flag is written out, or it would carry over from the
    lookup before."""
    return lookup(name, "lookupflag 0;", *rules)


def seeing(name, glyphs, *rules):
    """A lookup that only sees these glyphs, and skips over everything else around them.

    The glyph being changed doesn't have to be one of them, as long as another rule calls this one.
    """
    flags = "IgnoreBaseGlyphs IgnoreLigatures UseMarkFilteringSet"
    return lookup(name, f"lookupflag {flags} {glyph_class(glyphs)};", *rules)


def swap(pairs, beside_others=False):
    """One rule that changes each glyph into its partner, from (before, after) pairs.

    A lookup with rules that read what's around a glyph needs the mark on all of them.
    """
    pairs = list(pairs)
    before = " ".join(old for old, _ in pairs)
    after = " ".join(new for _, new in pairs)
    mark = "'" if beside_others else ""
    return f"sub [{before}]{mark} by [{after}];"


def run(glyphs, *lookups, before="", after=""):
    """A rule that puts any of these glyphs through some lookups, one after another."""
    calls = " ".join(f"lookup {name}" for name in lookups)
    return f"sub {before} {glyph_class(glyphs)}' {calls} {after};"
