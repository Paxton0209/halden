"""Display cuts: keep a normal space after a digit unless a unit (or nothing) follows.
display_unit_space.py turns any space after a digit into space.unit; this adds an earlier
subtable to the same lookup that matches digit + space + anything that is not a unit and does
nothing, so the relaxed rule only reaches "118 km/h" and a space that ends the run ("118 " + a
separately sized unit). Run on HaldenDisplay-*, then rebuild Dark."""
import sys, copy
from fontTools.ttLib import TTFont
from fontTools.otlLib import builder as otl
DIG = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
for p in sys.argv[1:]:
    f = TTFont(p); g = f["GSUB"].table; gm = {n: i for i, n in enumerate(f.getGlyphOrder())}
    cmap = f.getBestCmap()
    units = {cmap[ord(c)] for c in "kmMhsLVAWgfdclBTHNx%‰°℃℉µμΩ" if ord(c) in cmap}
    units |= {n for n in f.getGlyphOrder() if n.split(".")[0] in units}
    notunit = [n for n in f.getGlyphOrder() if n not in units and n != ".notdef"]
    done = 0
    for lk in g.LookupList.Lookup:
        if lk.LookupType != 6:
            continue
        for i, st in enumerate(lk.SubTable):
            if st.Format == 3 and st.InputGlyphCount == 1 and "space" in st.InputCoverage[0].glyphs \
                    and st.LookAheadGlyphCount == 0 and st.BacktrackGlyphCount == 1:
                prev = lk.SubTable[i - 1] if i else None
                if prev is not None and prev.Format == 3 and prev.SubstCount == 0:
                    prev.LookAheadCoverage = [otl.buildCoverage(notunit, gm)]  # widen an older keep rule
                    done += 1
                    break
                keep = copy.deepcopy(st)
                keep.LookAheadGlyphCount = 1
                keep.LookAheadCoverage = [otl.buildCoverage(notunit, gm)]
                keep.SubstCount = 0; keep.SubstLookupRecord = []
                lk.SubTable.insert(i, keep); lk.SubTableCount = len(lk.SubTable); done += 1
                break
    f.save(p); print(p, "keep-space rules", done)
