"""Tabular 1 by context (replaces the TAB_ONES rules of fix_ones_units.py).
A foot-less 1 is a thin stem in a full-width cell, so it leaves extra air on both sides, most on the
flag side. calt now swaps one.tf for a copy shifted inside its own cell (advance unchanged):
  digits on both sides, or none -> one.tf.oc  optical centre (balances flag side and stem side)
  digit on the left only        -> one.tf.ol  pulled toward the left neighbour  (21.5, 14:51)
  digit on the right only       -> one.tf.or  pulled toward the right neighbour (14, 10)
  ...with a separator (. , space ° %) on the other side -> one.tf.olh / one.tf.orh, half way,
  so 21.5 and 21 km do not open a hole after the 1; next to a colon the 1 stays optically centred
  (11:11); a 1 between a pulled-in 1 and another digit keeps the plain centre (118)
Shifts are solved per font with the optical-gap model in digit_spacing.py, calibrated so that
Inter's own HH, HO and OO measure equal. The median of all tabular pairs without 1 is the target.
Usage: fix_tab_ones.py FONT [FONT ...]"""
import sys, os, math, statistics, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from digit_spacing import Font, DIG, STEP

DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def soft_gap(F, a, xa, b, xb, C):
    pa, pb = F.profile(a), F.profile(b); tot = n = 0
    for y in range(0, F.top, STEP):
        ra, rb = pa.get(y), pb.get(y)
        if not ra and not rb:
            continue
        d = C * 1.5 if (not ra or not rb) else (xb + rb[0]) - (xa + ra[1])
        tot += C * math.tanh(d / C); n += 1
    return tot / n


def solve(fn, lo=-200, hi=200):
    for _ in range(24):
        m = (lo + hi) / 2
        if fn(m) > 0: hi = m
        else: lo = m
    return round((lo + hi) / 2)


def shifts(ttf_path):
    F = Font(ttf_path)
    C = 1.5 * F.pair("HH", {"kern": False}, 10 ** 6)
    tf = {d: n + ".tf" for d, n in zip(DIG, DIGITS)}
    adv = F.f["hmtx"]["one.tf"][0]
    def g(a, b, sa=0, sb=0):  # glyph a in cell 0, glyph b in cell 1
        return soft_gap(F, tf[a], sa, tf[b], adv + sb, C)
    T = statistics.median(g(a, b) for a in DIG for b in DIG if "1" not in a + b)
    left = lambda s: statistics.mean(g(a, "1", 0, s) for a in DIG if a != "1")   # x|1
    right = lambda s: statistics.mean(g("1", b, s, 0) for b in DIG if b != "1")  # 1|x
    s0 = solve(lambda s: left(s) - right(s))          # balanced
    sl = solve(lambda s: left(s) - T)                 # x|1 = target
    sr = -solve(lambda s: right(-s) - T)              # 1|x = target
    sl, sr = min(sl, s0), max(sr, s0)
    report = dict(T=round(T), now_left=round(left(0) - T), now_right=round(right(0) - T), s0=s0, sl=sl, sr=sr,
                  g11=round(g("1", "1", sr, sl) - T), g18_mid=round(g("1", "8", s0, 0) - T),
                  g11_mid=round(g("1", "1", sr, s0) - T))
    return s0, sl, sr, report


def shifted(font, src, dx):
    pen = TTGlyphPen(None)
    font.getGlyphSet()[src].draw(TransformPen(pen, (1, 0, 0, 1, dx, 0)))
    gl = pen.glyph(); gl.recalcBounds(font["glyf"]); return gl


def fix(path):
    F = TTFont(path)
    if "one.tf.oc" in F.getGlyphOrder():
        print(path, "already done"); return
    tmp = tempfile.mktemp(suffix=".ttf")
    G = TTFont(path); G.flavor = None; G.save(tmp)
    s0, sl, sr, rep = shifts(tmp); os.remove(tmp)
    hm = F["hmtx"]; adv = hm["one.tf"][0]
    order = F.getGlyphOrder()
    new = {"one.tf.oc": s0, "one.tf.ol": sl, "one.tf.or": sr,
           "one.tf.olh": round((s0 + sl) / 2), "one.tf.orh": round((s0 + sr) / 2)}
    order = order + list(new)
    F.setGlyphOrder(order); F["glyf"].glyphOrder = order
    for n, dx in new.items():
        gl = shifted(F, "one.tf", dx); F["glyf"][n] = gl; hm[n] = (adv, gl.xMin)
    # drop the old TAB_ONES chain from calt
    gsub = F["GSUB"].table
    old = set()
    for i, lk in enumerate(gsub.LookupList.Lookup):
        if lk.LookupType == 6:
            for st in lk.SubTable:
                ins = getattr(st, "InputCoverage", None)
                if st.Format == 3 and ins and ins[0].glyphs == ["one.tf"] and \
                        all(c.glyphs == ["one.tf"] for c in ins):
                    old.add(i)
                if st.Format == 1 and getattr(st, "Coverage", None) and st.Coverage.glyphs == ["one.tf"]:
                    old.add(i)
    digits = [n for n in order if n.split(".")[0] in DIGITS and not any(
        k in n for k in ("sups", "subs", "numr", "dnom", "squared", "circled"))]
    seps = [n for n in order if n.split(".")[0] in ("space", "uni00A0", "uni202F", "period", "comma",
                                                    "degree", "percent", "uni2103", "uni2109")]
    colons = [n for n in order if n.split(".")[0] == "colon"]
    not1 = [n for n in digits if not n.startswith("one")]
    fea = f"""
@DIG = [{' '.join(digits)}];
@SEP = [{' '.join(seps)}];
@COLON = [{' '.join(colons)}];
@DIGN1 = [{' '.join(not1)}];
lookup ONE_OC {{ sub one.tf by one.tf.oc; }} ONE_OC;
lookup ONE_OL {{ sub one.tf by one.tf.ol; }} ONE_OL;
lookup ONE_OR {{ sub one.tf by one.tf.or; }} ONE_OR;
lookup ONE_OLH {{ sub one.tf by one.tf.olh; }} ONE_OLH;
lookup ONE_ORH {{ sub one.tf by one.tf.orh; }} ONE_ORH;
feature calt {{
  lookup TAB_ONES2 {{
    ignore sub [one.tf.or one.tf.orh] one.tf' @DIGN1;
    sub @DIG one.tf' lookup ONE_OC @DIG;
    sub @DIG one.tf' lookup ONE_OC @COLON;
    sub @DIG one.tf' lookup ONE_OLH @SEP;
    sub @DIG one.tf' lookup ONE_OL;
    sub @COLON one.tf' lookup ONE_OC @DIG;
    sub @SEP one.tf' lookup ONE_ORH @DIG;
    sub one.tf' lookup ONE_OR @DIG;
    sub one.tf' lookup ONE_OC;
  }} TAB_ONES2;
}} calt;
"""
    scratch = TTFont(); scratch.setGlyphOrder(order)
    addOpenTypeFeaturesFromString(scratch, fea, tables=["GSUB"])
    sg = scratch["GSUB"].table; off = len(gsub.LookupList.Lookup)
    for lk in sg.LookupList.Lookup:
        for st in lk.SubTable:
            for rec in getattr(st, "SubstLookupRecord", []) or []:
                rec.LookupListIndex += off
            for rs in (getattr(st, "ChainSubRuleSet", None) or []):
                for r in (rs.ChainSubRule if rs else []):
                    for rec in r.SubstLookupRecord:
                        rec.LookupListIndex += off
        gsub.LookupList.Lookup.append(lk)
    gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)
    new_calt = [i + off for fr in sg.FeatureList.FeatureRecord if fr.FeatureTag == "calt" for i in fr.Feature.LookupListIndex]
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag == "calt":
            keep = [i for i in fr.Feature.LookupListIndex if i not in old]
            # run before the unit-space lookups so @DIG context still sees one.tf variants
            fr.Feature.LookupListIndex = sorted(set(keep + new_calt))
            fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
    patch_coverages(F, list(new))
    F.save(path)
    print(path, rep, "removed", sorted(old))


def patch_coverages(F, extra):
    """Every digit context that knew one.tf.r (unit space, Display keep-space, capital spacing) learns the new 1s."""
    gid = {n: i for i, n in enumerate(F.getGlyphOrder())}
    def fixcov(c):
        if c is not None and "one.tf.r" in c.glyphs:
            c.glyphs = sorted(set(c.glyphs) | set(extra), key=gid.get)
    for tag in ("GSUB", "GPOS"):
        for lk in F[tag].table.LookupList.Lookup:
            for st in lk.SubTable:
                if getattr(st, "Format", None) == 3 and hasattr(st, "InputCoverage"):
                    for attr in ("BacktrackCoverage", "InputCoverage", "LookAheadCoverage"):
                        for c in getattr(st, attr, []) or []:
                            fixcov(c)
                elif tag == "GPOS" and lk.LookupType == 1 and st.Format == 1:
                    fixcov(st.Coverage)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        fix(p)
