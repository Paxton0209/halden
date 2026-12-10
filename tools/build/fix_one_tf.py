"""Tabular 1: curved flag with foot (Halden's original one.tf.ss01), centred on the tabular advance.
Proportional 1+1: kern -20 so a doubled 1 sits like other digit pairs.
Usage: fix_one_tf.py CURRENT_FONT ORIGINAL_FONT"""
import sys
from fontTools.ttLib import TTFont
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.otlLib import builder as otl
cur, orig = sys.argv[1], sys.argv[2]
F = TTFont(cur); O = TTFont(orig)
adv = F['hmtx']['one.tf'][0]
og = O['glyf']['one.tf.ss01']; og.recalcBounds(O['glyf'])
dx = round((adv - (og.xMax - og.xMin)) / 2 - og.xMin)
pen = TTGlyphPen(None)
O.getGlyphSet()['one.tf.ss01'].draw(TransformPen(pen, (1, 0, 0, 1, dx, 0)))
g = pen.glyph(); g.recalcBounds(F['glyf'])
F['glyf']['one.tf'] = g; F['hmtx']['one.tf'] = (adv, g.xMin)
gpos = F['GPOS'].table
gm = {n: i for i, n in enumerate(F.getGlyphOrder())}
lk = otl.buildLookup(otl.buildPairPosGlyphs({('one', 'one'): (otl.buildValue({'XAdvance': -20}), None)}, gm))
gpos.LookupList.Lookup.append(lk); gpos.LookupList.LookupCount = len(gpos.LookupList.Lookup)
li = len(gpos.LookupList.Lookup) - 1
for fr in gpos.FeatureList.FeatureRecord:
    if fr.FeatureTag == 'kern':
        fr.Feature.LookupListIndex.append(li); fr.Feature.LookupCount = len(fr.Feature.LookupListIndex)
F.save(cur); print(cur, 'one.tf', g.xMin, g.xMax, 'adv', adv)
