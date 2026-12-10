import sys
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
p=sys.argv[1]; f=TTFont(p); g=f['glyf']['emdash.cjk']; g.recalcBounds(f['glyf'])
sx=1000/(g.xMax-g.xMin); dx=-g.xMin*sx
pen=TTGlyphPen(f.getGlyphSet()); f.getGlyphSet()['emdash.cjk'].draw(TransformPen(pen,(sx,0,0,1,dx,0)))
ng=pen.glyph(); ng.recalcBounds(f['glyf']); f['glyf']['emdash.cjk']=ng; f['hmtx']['emdash.cjk']=(1000,ng.xMin)
f.save(p); print(p,'emdash.cjk',ng.xMin,ng.xMax)
