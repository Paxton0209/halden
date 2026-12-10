"""Give every tabular digit the advance of plus.tf and re-centre its outline.
Run from the repository root: python3 tools/build/fix_tnum.py ."""
import sys, glob, collections
from fontTools.ttLib import TTFont
DIG={'zero','one','two','three','four','five','six','seven','eight','nine'}
def is_digit_tf(g): return '.tf' in g and g.split('.')[0] in DIG
def fix(path):
    f=TTFont(path); hm=f['hmtx']; glyf=f['glyf']
    target=hm['plus.tf'][0]
    tf=[g for g in f.getGlyphOrder() if is_digit_tf(g)]
    dx={g:(target-hm[g][0])//2 if (target-hm[g][0])%2==0 else round((target-hm[g][0])/2) for g in tf}
    changed={g:(hm[g][0],target) for g in tf if hm[g][0]!=target}
    # shift simple glyphs first, then composites
    for g in tf:
        if g not in changed: continue
        gl=glyf[g]
        if gl.isComposite():
            for c in gl.components:
                c.x += dx[g] - (dx.get(c.glyphName,0) if c.glyphName in changed else 0)
        elif gl.numberOfContours>0:
            gl.coordinates.translate((dx[g],0))
    for g in changed:
        gl=glyf[g]; gl.recalcBounds(glyf)
        hm[g]=(target, getattr(gl,'xMin',0))
    # anchors on these glyphs in GPOS mark lookups -> shift
    nanch=0
    if 'GPOS' in f:
        for lk in f['GPOS'].table.LookupList.Lookup:
            for st in lk.SubTable:
                if lk.LookupType==9: st=st.ExtSubTable
                if getattr(st,'Format',None)==1 and hasattr(st,'BaseCoverage'):
                    for i,g in enumerate(st.BaseCoverage.glyphs):
                        if g in changed:
                            for a in st.BaseArray.BaseRecord[i].BaseAnchor:
                                if a: a.XCoordinate+=dx[g]; nanch+=1
    f.save(path)
    return target, changed, nanch
for p in sorted(glob.glob(sys.argv[1]+'/webfonts/Halden*.woff2'))+sorted(glob.glob(sys.argv[1]+'/ttf/*.ttf')):
    if 'SC' in p.split('/')[-1]: continue
    t,c,n=fix(p)
    print(p.split('/')[-1], 'target',t,'changed',{k:v[0] for k,v in c.items()}, 'anchors shifted',n)
