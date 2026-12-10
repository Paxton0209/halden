"""Halden 1.2.5 digit defaults.
- closed 4 by default (open 4 moves to cv02)
- curved-flag 1 by default; tabular 1 loses its foot and matches the proportional 1 (straight 1 with foot stays in cv01)
- ss01 keeps only 3/6/9 and gets a truthful name; cv features get names that describe what they do in Halden
- Display only: tabular figures by default (cmap digits -> .tf; pnum restores proportional)
Usage: fix_digits.py FONT [FONT ...]"""
import sys, copy
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen

SUFFIXES = ["", ".sups", ".subs", ".dnom", ".numr"]
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
NAMES = {
    "ss01": "Rounded 3, 6 and 9",
    "cv01": "Straight-flag one (tabular with foot)",
    "cv02": "Open four",
    "cv03": "Curved six",
    "cv04": "Curved nine",
    "cv05": "Plain lower-case l",
    "cv06": "Simplified u",
    "cv07": "Alternate sharp s",
    "cv08": "Upper-case I with serif",
    "cv09": "Round-top three",
    "cv10": "Capital G with spur",
    "cv11": "Double-story a",
    "cv12": "Compact f",
    "cv13": "Compact t",
    "cv14": "Alternate capital sharp S",
}


def decompose(font, names):
    gs = font.getGlyphSet()
    glyf = font["glyf"]
    for n in names:
        if n in glyf.glyphs and glyf[n].isComposite():
            pen = TTGlyphPen(gs)
            gs[n].draw(pen)
            g = pen.glyph()
            g.recalcBounds(glyf)
            glyf[n] = g


def swap(font, a, b):
    glyf, hm = font["glyf"], font["hmtx"]
    if a not in glyf.glyphs or b not in glyf.glyphs:
        return False
    ga, gb = glyf[a], glyf[b]
    glyf[a], glyf[b] = gb, ga
    hm[a], hm[b] = hm[b], hm[a]
    return True


def centred_copy(font, src, advance):
    gs = font.getGlyphSet()
    glyf = font["glyf"]
    s = glyf[src]
    s.recalcBounds(glyf)
    dx = round((advance - (s.xMax - s.xMin)) / 2 - s.xMin)
    pen = TTGlyphPen(gs)
    gs[src].draw(TransformPen(pen, (1, 0, 0, 1, dx, 0)))
    g = pen.glyph()
    g.recalcBounds(glyf)
    return g


def feature_lookups(font, tag):
    out = []
    for fr in font["GSUB"].table.FeatureList.FeatureRecord:
        if fr.FeatureTag == tag:
            out += fr.Feature.LookupListIndex
    return sorted(set(out))


def drop_from_lookup(font, idx, glyphs):
    for st in font["GSUB"].table.LookupList.Lookup[idx].SubTable:
        st = getattr(st, "ExtSubTable", st)
        if getattr(st, "mapping", None):
            for g in glyphs:
                st.mapping.pop(g, None)


def set_feature_names(font):
    name = font["name"]
    used = {r.nameID for r in name.names}
    nid = max([255] + [i for i in used if i >= 256]) + 1
    for fr in font["GSUB"].table.FeatureList.FeatureRecord:
        tag = fr.FeatureTag
        if tag not in NAMES:
            continue
        old = fr.Feature.FeatureParams
        if tag.startswith("ss"):
            if old is not None and getattr(old, "UINameID", None):
                for r in name.names:
                    if r.nameID == old.UINameID:
                        r.string = NAMES[tag]
                continue
            fp = ot.FeatureParamsStylisticSet()
            fp.Version = 0
            fp.UINameID = nid
        else:
            fp = ot.FeatureParamsCharacterVariants()
            fp.Format = 0
            fp.FeatUILabelNameID = nid
            fp.FeatUITooltipTextNameID = 0
            fp.SampleTextNameID = 0
            fp.NumNamedParameters = 0
            fp.FirstParamUILabelNameID = 0
            fp.CharCount = 0
            fp.Character = []
        name.setName(NAMES[tag], nid, 3, 1, 0x409)
        fr.Feature.FeatureParams = fp
        nid += 1


def fix(path, display_tabular=None):
    f = TTFont(path)
    order = set(f.getGlyphOrder())
    involved = [n for n in f.getGlyphOrder() if n.split(".")[0] in ("one", "four")]
    decompose(f, involved)
    # 4: closed by default
    for s in SUFFIXES + [".tf"]:
        a = "four" + s
        b = "four.tf.ss01" if s == ".tf" else ("four" + s + ".ss01" if s else "four.ss01")
        swap(f, a, b)
    swap(f, "four.squared", "four.ss01.squared")
    # 1: curved flag by default
    for s in SUFFIXES:
        swap(f, "one" + s, ("one" + s + ".ss01") if s else "one.ss01")
    swap(f, "one.squared", "one.ss01.squared")
    # tabular 1: keep the old footed straight 1 as cv01, make the default the curved 1 without foot
    hm = f["hmtx"]
    adv = hm["one.tf"][0]
    f["glyf"]["one.tf.ss01"] = copy.deepcopy(f["glyf"]["one.tf"])
    hm["one.tf.ss01"] = hm["one.tf"]
    g = centred_copy(f, "one", adv)
    f["glyf"]["one.tf"] = g
    hm["one.tf"] = (adv, g.xMin)
    # ss01 now only rounds 3/6/9
    for idx in feature_lookups(f, "ss01"):
        drop_from_lookup(f, idx, [n for n in order if n.split(".")[0] == "four"])
    set_feature_names(f)
    is_display = "Display" in (f["name"].getDebugName(16) or f["name"].getDebugName(1) or "")
    if display_tabular if display_tabular is not None else is_display:
        for table in f["cmap"].tables:
            for cp in range(0x30, 0x3A):
                if cp in table.cmap:
                    tf = DIGITS[cp - 0x30] + ".tf"
                    if tf in order:
                        table.cmap[cp] = tf
    f.save(path)
    return is_display


if __name__ == "__main__":
    for p in sys.argv[1:]:
        d = fix(p)
        print(p, "display-tabular" if d else "")
