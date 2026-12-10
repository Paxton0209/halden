"""Display cuts: any space after a digit becomes space.unit (0.12 em), so a big number and a small
unit can share one text layer even when the sizes split the text into separate shaping runs."""
import sys
from fontTools.ttLib import TTFont
for p in sys.argv[1:]:
    f=TTFont(p); g=f['GSUB'].table; n=0
    for lk in g.LookupList.Lookup:
        for st in lk.SubTable:
            st=getattr(st,'ExtSubTable',st)
            if getattr(st,'Format',None)==3 and lk.LookupType==6 and st.InputGlyphCount==1:
                cov=set(st.InputCoverage[0].glyphs)
                if 'space' in cov and st.LookAheadGlyphCount==1:
                    st.LookAheadCoverage=[]; st.LookAheadGlyphCount=0; n+=1
    f['hmtx']['space.unit']=(120,0)
    f.save(p); print(p,'rules relaxed',n)
