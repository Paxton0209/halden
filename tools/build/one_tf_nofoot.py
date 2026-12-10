"""Tabular 1 = the default curved-flag 1 without foot, centred on the tabular advance."""
import sys
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
for p in sys.argv[1:]:
    F=TTFont(p); adv=F['hmtx']['one.tf'][0]
    s=F['glyf']['one']; s.recalcBounds(F['glyf'])
    dx=round((adv-(s.xMax-s.xMin))/2-s.xMin)
    pen=TTGlyphPen(None); F.getGlyphSet()['one'].draw(TransformPen(pen,(1,0,0,1,dx,0)))
    g=pen.glyph(); g.recalcBounds(F['glyf']); F['glyf']['one.tf']=g; F['hmtx']['one.tf']=(adv,g.xMin)
    F.save(p); print(p,'one.tf',g.xMin,g.xMax,'adv',adv)
