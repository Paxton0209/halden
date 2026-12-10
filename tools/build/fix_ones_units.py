"""Halden 1.2.5: optical spacing for adjacent tabular 1s, and a narrow space before units.

1. Tabular figures keep one advance width, but a foot-less 1 leaves more air on each side than other
   digits, so "11" opens wider than "18". calt swaps adjacent tabular 1s for copies shifted inside
   their own cell (advance unchanged, so a readout's total width never changes):
     11   at the start  -> first 1 moves right by a            (a = 1's left bearing - 8's left bearing)
     x11  after a digit or separator -> first +a/2, second -a/2
     111  -> first +a, second +a/2
2. A space between a digit and a unit (km, m, h, kW, %, °, ℃ ...) becomes space.unit, as wide as
   U+202F NARROW NO-BREAK SPACE, so "118 km/h" can be typed as one string.
Usage: fix_ones_units.py FONT [FONT ...]"""
import sys, copy
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

UNIT_START = "k m M h s L V A W g f d c l B T H N x percent perthousand degree uni2103 uni2109 mu uni03BC Omega uni2126".split()
SEPARATORS = "colon colon.case colon.tf colon.case.tf period period.tf comma comma.tf hyphen hyphen.case hyphen.tf hyphen.case.tf endash endash.case slash".split()
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def shifted(font, src, dx):
    pen = TTGlyphPen(None)
    font.getGlyphSet()[src].draw(TransformPen(pen, (1, 0, 0, 1, dx, 0)))
    g = pen.glyph()
    g.recalcBounds(font["glyf"])
    return g


def add_glyph(font, name, glyph, adv):
    order = font.getGlyphOrder()
    if name not in order:
        order = order + [name]
        font.setGlyphOrder(order)
        font["glyf"].glyphOrder = order
    font["glyf"][name] = glyph
    font["hmtx"][name] = (adv, getattr(glyph, "xMin", 0))


def fix(path):
    F = TTFont(path)
    glyf, hm, cmap = F["glyf"], F["hmtx"], F.getBestCmap()
    if "one.tf.r" in F.getGlyphOrder():
        print(path, "already done")
        return
    o, e = glyf["one.tf"], glyf["eight.tf"]
    o.recalcBounds(glyf); e.recalcBounds(glyf)
    a = o.xMin - e.xMin
    adv = hm["one.tf"][0]
    add_glyph(F, "one.tf.r", shifted(F, "one.tf", a), adv)
    add_glyph(F, "one.tf.m", shifted(F, "one.tf", round(a / 2)), adv)
    add_glyph(F, "one.tf.l", shifted(F, "one.tf", -round(a / 2)), adv)
    nnbsp = hm[cmap[0x202F]][0] if 0x202F in cmap else round(hm["space"][0] * 0.64)
    empty = Glyph(); empty.numberOfContours = 0
    add_glyph(F, "space.unit", empty, nnbsp)

    order = set(F.getGlyphOrder())
    digits = [g for g in F.getGlyphOrder() if g.split(".")[0] in DIGITS and not any(
        k in g for k in ("sups", "subs", "numr", "dnom", "squared", "circled", "superior", "inferior"))]
    seps = [g for g in SEPARATORS if g in order]
    units = [cmap[ord(c)] for c in "kmMhsLVAWgfdclBTHNx%‰°℃℉µμΩ" if ord(c) in cmap]
    units = sorted(set(units))
    fea = f"""
@TFDIG = [{' '.join(d for d in digits if '.tf' in d)} one.tf.r one.tf.m one.tf.l];
@BEFORE = [@TFDIG {' '.join(seps)}];
@DIGIT = [{' '.join(digits)} one.tf.r one.tf.m one.tf.l];
@UNIT = [{' '.join(units)}];
lookup ONE_R {{ sub one.tf by one.tf.r; }} ONE_R;
lookup ONE_M {{ sub one.tf by one.tf.m; }} ONE_M;
lookup ONE_L {{ sub one.tf by one.tf.l; }} ONE_L;
lookup UNIT_SPACE {{ sub [space space.tf] by space.unit; }} UNIT_SPACE;
feature calt {{
  lookup TAB_ONES {{
    sub @BEFORE one.tf' lookup ONE_M one.tf' lookup ONE_L;
    sub one.tf' lookup ONE_R one.tf' lookup ONE_M one.tf;
    sub one.tf' lookup ONE_R one.tf;
  }} TAB_ONES;
  lookup UNITS {{
    sub @DIGIT [space space.tf]' lookup UNIT_SPACE @UNIT;
  }} UNITS;
}} calt;
"""
    scratch = TTFont()
    scratch.setGlyphOrder(F.getGlyphOrder())
    addOpenTypeFeaturesFromString(scratch, fea, tables=["GSUB"])
    sg, rg = scratch["GSUB"].table, F["GSUB"].table
    off = len(rg.LookupList.Lookup)
    for lk in sg.LookupList.Lookup:
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            for attr in ("SubstLookupRecord", "ChainSubClassSet", "ChainSubRuleSet"):
                pass
            for rec in getattr(st, "SubstLookupRecord", []) or []:
                rec.LookupListIndex += off
            for rs in (getattr(st, "ChainSubRuleSet", None) or []) + (getattr(st, "ChainSubClassSet", None) or []):
                if rs is None:
                    continue
                for r in (getattr(rs, "ChainSubRule", None) or getattr(rs, "ChainSubClassRule", None) or []):
                    for rec in r.SubstLookupRecord:
                        rec.LookupListIndex += off
        rg.LookupList.Lookup.append(lk)
    rg.LookupList.LookupCount = len(rg.LookupList.Lookup)
    new_calt = []
    for fr in sg.FeatureList.FeatureRecord:
        if fr.FeatureTag == "calt":
            new_calt += [i + off for i in fr.Feature.LookupListIndex]
    for fr in rg.FeatureList.FeatureRecord:
        if fr.FeatureTag == "calt":
            fr.Feature.LookupListIndex = list(fr.Feature.LookupListIndex) + new_calt
            fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
    F.save(path)
    print(path, "shift", a, "space.unit", nnbsp, "units", len(units), "new lookups", len(sg.LookupList.Lookup))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        fix(p)
