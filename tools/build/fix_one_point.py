"""Tabular 1 before a decimal point or comma (after fix_tab_ones.py).
A foot-less tabular 1 is a thin stem in a full-width cell. Before a narrow tabular point the air on its
right side has nowhere to go, so 21.5 read as "21 .5". This adds one GPOS lookup to kern that nudges the
1 to the right and the point to the left with xPlacement only. Advances do not change, so readouts keep
their width; the extra air is shared out over the three gaps of x1.y instead of sitting after the 1.
  one.tf.olh (digit on the left)  then period.tf / comma.tf: 1 +a, point -b, so x|1 = 1|. = .|y
  one.tf.oc  (no digit on the left) then period.tf / comma.tf: 1 +c, point -b, so 1|. = .|y
Gaps are the closest ink distance, measured with HarfBuzz (tnum, calt, kern) as medians over the digits.
Usage: fix_one_point.py FONT [FONT ...]   (Text, Display and desktop; rebuild Dark after)"""
import sys, os, io, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fontTools.ttLib import TTFont
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from digit_spacing import Font

OTHERS = "023568"   # digits with a closed side toward the point; 4, 7 and 9 already leave open air
POINTS = ["period.tf", "comma.tf"]
TAG = "one.tf.olh"


def ink(F, s, i):
    sh = F.shape(s, {"tnum": True})
    (a, xa), (b, xb) = sh[i], sh[i + 1]
    pa, pb = F.profile(a), F.profile(b)
    return min((xb + pb[y][0]) - (xa + pa[y][1]) for y in pb if y in pa)


def solve(path):
    F = Font(path)
    A0 = statistics.median(ink(F, x + "1.5", 0) for x in OTHERS)          # x|1
    P0 = statistics.median(ink(F, x + "1.5", 1) for x in OTHERS)          # 1|.  after a digit
    Q0 = ink(F, "1.5", 0)                                                 # 1|.  no digit before
    B0 = statistics.median(ink(F, "2." + y, 1) for y in OTHERS)          # .|y
    # A0+a = P0-a-b = B0+b
    b = (A0 + P0 - 2 * B0) / 3
    a = B0 + b - A0
    c = Q0 - B0 - 2 * b
    return round(a), round(b), round(c), dict(A0=round(A0), P0=round(P0), Q0=round(Q0), B0=round(B0))


def fix(path):
    F = TTFont(path)
    names = [n for n in ("one.tf.olh", "one.tf.oc") + tuple(POINTS) if n in F.getGlyphOrder()]
    if len(names) < 4:
        print(path, "missing glyphs, skipped"); return
    for lk in F["GPOS"].table.LookupList.Lookup:
        if getattr(lk, "_halden_one_point", False):
            return
    buf = io.BytesIO(); G = TTFont(path); G.flavor = None; G.save(buf)
    tmp = "/tmp/_one_point.ttf"; open(tmp, "wb").write(buf.getvalue())
    a, b, c, rep = solve(tmp)
    pts = " ".join(POINTS)
    fea = f"""
lookup ONE_PT_A {{ pos one.tf.olh <{a} 0 0 0>; }} ONE_PT_A;
lookup ONE_PT_C {{ pos one.tf.oc <{c} 0 0 0>; }} ONE_PT_C;
lookup PT_B {{ pos [{pts}] <{-b} 0 0 0>; }} PT_B;
feature kern {{
  lookup ONE_POINT {{
    pos one.tf.olh' lookup ONE_PT_A [{pts}]' lookup PT_B;
    pos one.tf.oc' lookup ONE_PT_C [{pts}]' lookup PT_B;
  }} ONE_POINT;
}} kern;
"""
    scratch = TTFont(); scratch.setGlyphOrder(F.getGlyphOrder())
    addOpenTypeFeaturesFromString(scratch, fea, tables=["GPOS"])
    gpos = F["GPOS"].table; sg = scratch["GPOS"].table; off = len(gpos.LookupList.Lookup)
    for lk in sg.LookupList.Lookup:
        for st in lk.SubTable:
            for rec in getattr(st, "PosLookupRecord", []) or []:
                rec.LookupListIndex += off
        gpos.LookupList.Lookup.append(lk)
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)
    new = [i + off for fr in sg.FeatureList.FeatureRecord if fr.FeatureTag == "kern" for i in fr.Feature.LookupListIndex]
    seen = set()
    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag == "kern" and id(fr.Feature) not in seen:
            seen.add(id(fr.Feature))
            fr.Feature.LookupListIndex = list(fr.Feature.LookupListIndex) + new
            fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
    F.save(path)
    print(path, rep, "a", a, "b", b, "c", c)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        fix(p)
