"""Halden 1.2.5 figure follow-up.
1. Repairs composites that fix_digits.py swapped twice (TTGlyphPen keeps components, so the
   'decompose' there did nothing): tabular, subscript, numerator and squared 1/4 now follow the
   defaults again, and the fractions use the closed 4.
2. Round-top 3 (same bowl top and bottom) becomes the default; the flat-top 3 moves to cv09.
   Cyrillic Ze, Ezh and friends keep their own shapes; kerning moves with the shapes.
3. Removes the proportional (one, one) -20 kern from fix_one_tf.py (11 already matched 18).
4. Re-centres the tabular 3 and 4.
5. Capital spacing in 'kern': +TRACK between capitals (and capital/figure pairs), so acronyms,
   plate numbers and verification codes open up without any CSS.
Usage: fix_figures2.py FONT [FONT ...]   (run on Text, Display and desktop TTFs; rebuild Dark after)"""
import sys, unicodedata
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib import builder as otl
from fontTools.pens.boundsPen import BoundsPen

FOUR_ONE = {}
for base in ("four", "one"):
    for s in ("", ".sups", ".dnom"):
        a, b = base + s, base + s + ".ss01" if s else base + ".ss01"
        FOUR_ONE[a], FOUR_ONE[b] = b, a
DOUBLE_SWAPPED = ["four.tf", "four.tf.ss01", "four.subs", "four.subs.ss01", "four.numr", "four.numr.ss01",
                  "four.squared", "four.ss01.squared", "one.subs", "one.subs.ss01", "one.numr", "one.numr.ss01",
                  "one.squared", "one.ss01.squared"]
THREE = {"three": "three.1", "three.1": "three", "three.sups": "three.sups.ss01", "three.sups.ss01": "three.sups",
         "three.dnom": "three.dnom.ss01", "three.dnom.ss01": "three.dnom"}
NAMES = {"ss01": "Rounded 6 and 9", "cv09": "Flat-top three"}


def nclosed(font, n):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    gs = font.getGlyphSet(); r = DecomposingRecordingPen(gs); gs[n].draw(r)
    return sum(1 for op, _ in r.value if op == "closePath")


def flip_refs(glyf, name, mapping):
    g = glyf[name]
    if g.isComposite():
        for c in g.components:
            if c.glyphName in mapping:
                c.glyphName = mapping[c.glyphName]


def fix_four_one(f):
    glyf = f["glyf"]
    needs_repair = nclosed(f, "four.tf") != nclosed(f, "four")
    if needs_repair:
        for n in DOUBLE_SWAPPED:
            if n in glyf.glyphs:
                flip_refs(glyf, n, FOUR_ONE)

    # Fraction components must be checked independently of the tabular fix.
    # U+00BC maps to onequarter, so filtering by the 'one' name misses it.
    cmap = f.getBestCmap()
    fraction_codes = (0x00BC, 0x00BD, 0x00BE, *range(0x2150, 0x2160), 0x2189)
    for code in fraction_codes:
        name = cmap.get(code)
        if name is None or not glyf[name].isComposite():
            continue
        for component in glyf[name].components:
            if component.glyphName == "four.dnom.ss01":
                component.glyphName = "four.dnom"
                needs_repair = True
    return needs_repair


def rename_in_gpos(f, mapping):
    """Exchange glyphs in all PairPos subtables, keeping coverage sorted."""
    gid = {n: i for i, n in enumerate(f.getGlyphOrder())}
    for lk in f["GPOS"].table.LookupList.Lookup:
        for st in lk.SubTable:
            t = st.ExtensionLookupType if lk.LookupType == 9 else lk.LookupType
            st = getattr(st, "ExtSubTable", st)
            if t != 2:
                continue
            if st.Format == 1:
                items = list(zip(st.Coverage.glyphs, st.PairSet))
                items = [(mapping.get(g, g), ps) for g, ps in items]
                items.sort(key=lambda t: gid[t[0]])
                st.Coverage.glyphs = [g for g, _ in items]
                st.PairSet = [ps for _, ps in items]
                for ps in st.PairSet:
                    for r in ps.PairValueRecord:
                        r.SecondGlyph = mapping.get(r.SecondGlyph, r.SecondGlyph)
                    ps.PairValueRecord.sort(key=lambda r: gid[r.SecondGlyph])
            elif st.Format == 2:
                st.Coverage.glyphs = sorted({mapping.get(g, g) for g in st.Coverage.glyphs}, key=gid.get)
                for cd in (st.ClassDef1, st.ClassDef2):
                    old = dict(cd.classDefs)
                    for a, b in mapping.items():
                        if a in old or b in old:
                            if b in old:
                                cd.classDefs[a] = old[b]
                            else:
                                cd.classDefs.pop(a, None)


def fix_three(f):
    glyf, hm = f["glyf"], f["hmtx"]
    ze = glyf["uni0417"] if "uni0417" in glyf.glyphs else None
    if ze is None or not ze.isComposite() or ze.components[0].glyphName != "three.1":
        return False  # already done (Cyrillic Ze is built on the round-top 3)
    pairs = [("three", "three.1"), ("three.sups", "three.sups.ss01"), ("three.dnom", "three.dnom.ss01")]
    for n in f.getGlyphOrder():  # glyphs outside the 3 family keep their own shapes
        if not n.startswith("three") and glyf[n].isComposite():
            flip_refs(glyf, n, THREE)
    for a, b in pairs:
        glyf[a], glyf[b] = glyf[b], glyf[a]
        hm[a], hm[b] = hm[b], hm[a]
    rename_in_gpos(f, THREE)
    # ss01 no longer touches 3
    gsub = f["GSUB"].table
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag != "ss01":
            continue
        for li in fr.Feature.LookupListIndex:
            for st in gsub.LookupList.Lookup[li].SubTable:
                st = getattr(st, "ExtSubTable", st)
                if getattr(st, "mapping", None):
                    for k in [k for k in st.mapping if k.startswith("three")]:
                        del st.mapping[k]
    return True


def set_names(f):
    name = f["name"]
    for fr in f["GSUB"].table.FeatureList.FeatureRecord:
        if fr.FeatureTag in NAMES and fr.Feature.FeatureParams is not None:
            p = fr.Feature.FeatureParams
            nid = getattr(p, "UINameID", None) or getattr(p, "FeatUILabelNameID", None)
            if nid:
                for r in name.names:
                    if r.nameID == nid:
                        r.string = NAMES[fr.FeatureTag]


def drop_one_one_kern(f):
    gpos = f["GPOS"].table
    hit = []
    for i, lk in enumerate(gpos.LookupList.Lookup):
        if lk.LookupType == 2 and len(lk.SubTable) == 1 and lk.SubTable[0].Format == 1:
            st = lk.SubTable[0]
            if st.Format == 1 and st.Coverage.glyphs == ["one"] and \
                    [r.SecondGlyph for r in st.PairSet[0].PairValueRecord] == ["one"]:
                hit.append(i)
    for fr in gpos.FeatureList.FeatureRecord:
        fr.Feature.LookupListIndex = [i for i in fr.Feature.LookupListIndex if i not in hit]
        fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
    return hit


def recentre(f, names):
    glyf, hm, gs = f["glyf"], f["hmtx"], f.getGlyphSet()
    for n in names:
        if n not in glyf.glyphs:
            continue
        g = glyf[n]
        bp = BoundsPen(gs); gs[n].draw(bp); x0, _, x1, _ = bp.bounds
        adv = hm[n][0]
        dx = round((adv - (x1 - x0)) / 2 - x0)
        if dx and g.isComposite():
            for c in g.components:
                c.x += dx
        elif dx:
            g.coordinates.translate((dx, 0))
        g.recalcBounds(glyf)
        hm[n] = (adv, g.xMin)


def caps_tracking(f, track):
    gpos = f["GPOS"].table
    order = f.getGlyphOrder()
    for lk in gpos.LookupList.Lookup:
        if lk.LookupType == 8 and len(lk.SubTable) == 2 and lk.SubTable[0].Format == 3 \
                and "A" in lk.SubTable[0].InputCoverage[0].glyphs:
            return  # already added
    cmap = f.getBestCmap()
    ucbase = {n for cp, n in cmap.items() if unicodedata.category(chr(cp)) == "Lu" and cp < 0x2000}
    uc = sorted({n for n in order if n in ucbase or (n.split(".")[0] in ucbase and ".sc" not in n
                                                    and not n.endswith((".sups", ".subs")))})
    digit_base = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    dig = sorted({n for n in order if n.split(".")[0] in digit_base
                  and not any(s in n for s in (".sups", ".subs", ".dnom", ".numr", "circled", "squared"))})
    gm = {n: i for i, n in enumerate(order)}
    single = otl.buildLookup([otl.buildSinglePosSubtable({g: otl.buildValue({"XAdvance": track}) for g in uc + dig}, gm)])
    gpos.LookupList.Lookup.append(single)
    si = len(gpos.LookupList.Lookup) - 1

    def rule(inp, look):
        st = ot.ChainContextPos(); st.Format = 3
        st.BacktrackGlyphCount = 0; st.BacktrackCoverage = []
        st.InputGlyphCount = 1; st.InputCoverage = [otl.buildCoverage(inp, gm)]
        st.LookAheadGlyphCount = 1; st.LookAheadCoverage = [otl.buildCoverage(look, gm)]
        r = ot.PosLookupRecord(); r.SequenceIndex = 0; r.LookupListIndex = si
        st.PosCount = 1; st.PosLookupRecord = [r]
        return st
    chain = ot.Lookup(); chain.LookupType = 8; chain.LookupFlag = 0
    chain.SubTable = [rule(uc, uc + dig), rule(dig, uc)]; chain.SubTableCount = 2
    gpos.LookupList.Lookup.append(chain)
    ci = len(gpos.LookupList.Lookup) - 1
    gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)
    for fr in gpos.FeatureList.FeatureRecord:
        if fr.FeatureTag == "kern":
            fr.Feature.LookupListIndex.append(ci); fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)


def fix(path):
    f = TTFont(path)
    is_display = "Display" in (f["name"].getDebugName(16) or f["name"].getDebugName(1) or "")
    a = fix_four_one(f)
    b = fix_three(f)
    set_names(f)
    hit = drop_one_one_kern(f)
    recentre(f, ["four.tf", "four.tf.ss01", "three.tf", "three.1.tf"])
    caps_tracking(f, 20 if is_display else 30)
    f.save(path)
    print(path, "4/1 repaired" if a else "", "round 3" if b else "", "dropped kern", hit)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        fix(p)
