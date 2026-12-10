"""Unit space guard: a word is not a unit.
The unit-space rules look at one glyph after the space, so "1 leans", "2 days" or "5 cars" also got the
narrow space (l, d, c are units). Units are at most three letters (km, kWh, min, mph), so a space
followed by four or more letters keeps its normal width. Inserted as the first subtable of every
unit-space lookup (Text, Display and desktop; rebuild Dark after).
Usage: unit_word_guard.py FONT [FONT ...]"""
import sys, copy, unicodedata
from fontTools.ttLib import TTFont
from fontTools.otlLib import builder as otl

for p in sys.argv[1:]:
    f = TTFont(p); g = f["GSUB"].table; gm = {n: i for i, n in enumerate(f.getGlyphOrder())}
    cmap = f.getBestCmap()
    base = {n for cp, n in cmap.items() if unicodedata.category(chr(cp)) in ("Ll", "Lu") and cp < 0x250}
    letters = [n for n in f.getGlyphOrder() if n in base or n.split(".")[0] in base]
    done = 0
    for lk in g.LookupList.Lookup:
        if lk.LookupType != 6:
            continue
        hit = [st for st in lk.SubTable if st.Format == 3 and st.InputGlyphCount == 1
               and "space" in st.InputCoverage[0].glyphs and st.BacktrackGlyphCount == 1]
        if not hit:
            continue
        first = lk.SubTable[0]
        if first.Format == 3 and first.SubstCount == 0 and first.LookAheadGlyphCount == 4:
            continue  # already guarded
        guard = copy.deepcopy(hit[0])
        guard.LookAheadGlyphCount = 4
        guard.LookAheadCoverage = [otl.buildCoverage(letters, gm) for _ in range(4)]
        guard.SubstCount = 0; guard.SubstLookupRecord = []
        lk.SubTable.insert(0, guard); lk.SubTableCount = len(lk.SubTable); done += 1
    f.save(p); print(p, "guarded lookups", done)
