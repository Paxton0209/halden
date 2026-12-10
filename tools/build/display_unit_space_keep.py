"""Display cuts: keep a normal space between two numbers ("14:41 34").
display_unit_space.py turns any space after a digit into space.unit; this adds an earlier
subtable to the same lookup that matches digit + space + digit and does nothing, so the
relaxed rule never reaches those spaces. Run on HaldenDisplay-*, then rebuild Dark."""
import sys, copy
from fontTools.ttLib import TTFont
from fontTools.otlLib import builder as otl
DIG = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
for p in sys.argv[1:]:
    f = TTFont(p); g = f["GSUB"].table; gm = {n: i for i, n in enumerate(f.getGlyphOrder())}
    digits = [n for n in f.getGlyphOrder() if n.split(".")[0] in DIG
              and not any(s in n for s in (".sups", ".subs", ".dnom", ".numr", "circled", "squared"))]
    done = 0
    for lk in g.LookupList.Lookup:
        if lk.LookupType != 6:
            continue
        for i, st in enumerate(lk.SubTable):
            if st.Format == 3 and st.InputGlyphCount == 1 and "space" in st.InputCoverage[0].glyphs \
                    and st.LookAheadGlyphCount == 0 and st.BacktrackGlyphCount == 1:
                prev = lk.SubTable[i - 1] if i else None
                if prev is not None and prev.Format == 3 and prev.SubstCount == 0:
                    continue  # already added
                keep = copy.deepcopy(st)
                keep.LookAheadGlyphCount = 1
                keep.LookAheadCoverage = [otl.buildCoverage(digits, gm)]
                keep.SubstCount = 0; keep.SubstLookupRecord = []
                lk.SubTable.insert(i, keep); lk.SubTableCount = len(lk.SubTable); done += 1
                break
    f.save(p); print(p, "keep-space rules", done)
