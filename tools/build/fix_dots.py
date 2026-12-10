"""Rebuild top-dot/bar junctions in Halden CJK glyphs using Source Han Sans (Noto Sans CJK SC) geometry.
Only junctions that v1.2.4's top-dot seating changed are touched."""
import sys, math
import os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import pathops
from fontTools.ttLib import TTFont, TTCollection
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from thin import thin_glyph

N=os.environ.get('NOTO_CJK_DIR','/usr/share/fonts/opentype/noto/')  # Noto Sans CJK = Source Han Sans
SH_SRC={'Regular':('Regular',-5.0),'Medium':('Medium',-6.0),'SemiBold':('Medium',12.0)}
_sh={}
def sh_font(w):
    if w not in _sh: _sh[w]=TTCollection(N+f'NotoSansCJK-{w}.ttc').fonts[2]
    return _sh[w]

def gpath(font, ch):
    gn=font.getBestCmap().get(ord(ch))
    if gn is None: return None
    gs=font.getGlyphSet(); p=pathops.Path(); gs[gn].draw(p.getPen())
    p.simplify(fix_winding=True); return p

def rect(x0,y0,x1,y1):
    p=pathops.Path(); p.moveTo(x0,y0); p.lineTo(x1,y0); p.lineTo(x1,y1); p.lineTo(x0,y1); p.close(); return p
def inter(a,b): return pathops.op(a,b,pathops.PathOp.INTERSECTION,fix_winding=True)
def diff(a,b): return pathops.op(a,b,pathops.PathOp.DIFFERENCE,fix_winding=True)
def union(a,b): return pathops.op(a,b,pathops.PathOp.UNION,fix_winding=True)
def area(p): return abs(p.area) if len(list(p.contours)) else 0.0

def top_edges(p, minlen=40, tol=1.6):
    r=RecordingPen(); p.draw(r); segs=[]; cur=None; start=None
    def add(a,b):
        if abs(a[1]-b[1])<=tol and abs(a[0]-b[0])>=minlen:
            y=(a[1]+b[1])/2; xm=(a[0]+b[0])/2
            if p.contains((xm,y-2.5)) and not p.contains((xm,y+2.5)):
                segs.append((min(a[0],b[0]),max(a[0],b[0]),y))
    for op,args in r.value:
        if op=='moveTo': cur=start=args[0]
        elif op=='lineTo': add(cur,args[0]); cur=args[0]
        elif op in('qCurveTo','curveTo'): cur=args[-1]
        elif op=='closePath':
            if cur!=start: add(cur,start)
    segs.sort(key=lambda e:(round(e[2]),e[0])); merged=[]
    for e in sorted(segs,key=lambda e:e[2]):
        hit=None
        for i,m in enumerate(merged):
            if abs(m[2]-e[2])<=tol and e[0]-m[1]<300 and m[0]-e[1]<300: hit=i;break
        if hit is None: merged.append(e)
        else:
            m=merged[hit]; merged[hit]=(min(m[0],e[0]),max(m[1],e[1]),max(m[2],e[2]))
    return [m for m in merged if m[1]-m[0]>=90]

def dots_above(p, edge, top=1000):
    x0,x1,Y=edge
    piece=inter(p,rect(x0+1,Y,x1-1,Y+340)); res=[]
    for c in piece.contours:
        b=c.bounds; w,h=b[2]-b[0],b[3]-b[1]
        if w>270 or h>300 or h<20: continue
        if b[1]>Y+95 or b[3]<Y+25 or b[3]>Y+330: continue
        above=inter(p,rect(b[0]+6,b[3]+3,b[2]-6,b[3]+28))
        if area(above)>30: continue
        res.append(b)
    return res

def _cw(p):
    q=pathops.Path(p); q.simplify(fix_winding=True,clockwise=True); return q
def path_to_glyph(p):
    pen=TTGlyphPen(None); p.draw(Cu2QuPen(pen,max_err=0.5)); return pen.glyph()
def glyph_to_path(g, glyf=None):
    p=pathops.Path(); g.draw(p.getPen(),glyf); return p

def fix_char(H, ch, weight, old=None):
    """H: Halden font (modified in place). old: v1.2.3 font to detect seated junctions."""
    shname,delta=SH_SRC[weight]
    S=sh_font(shname)
    hp=gpath(H,ch); sp=gpath(S,ch)
    spa=sp; grow=delta/2.0
    if sp is not None and delta:
        g0=path_to_glyph(_cw(sp)); thin_glyph(g0,-delta,-delta)
        spa=glyph_to_path(g0); spa.simplify(fix_winding=True)
    if hp is None or sp is None: return 'missing',[]
    sb=sp.bounds; hb=hp.bounds
    ax=(hb[2]-hb[0])/(sb[2]-sb[0]); ay=(hb[3]-hb[1])/(sb[3]-sb[1])
    mx=lambda x: hb[0]+(x-sb[0])*ax; my=lambda y: hb[1]+(y-sb[1])*ay
    op_=gpath(old,ch) if old is not None else None
    hedges=top_edges(hp); log=[]; changed=False
    for e in top_edges(sp):
        sdots=dots_above(sp,e)
        if not sdots: continue
        # matching Halden bar
        cands=[h for h in hedges if abs(h[2]-my(e[2]))<=45 and min(h[1],mx(e[1]))-max(h[0],mx(e[0]))>=0.5*(mx(e[1])-mx(e[0]))]
        if not cands: log.append('nobar'); continue
        h=min(cands,key=lambda h:abs(h[2]-my(e[2]))+abs(h[0]-mx(e[0]))*0.2)
        HX0,HX1,Y=h
        hdots=dots_above(hp,h)
        sxb=(HX1-HX0)/(e[1]-e[0]); s=min(1.03,max(0.9,ay))
        for d in sdots:
            dcx=(d[0]+d[2])/2; hcx=HX0+(dcx-e[0])*sxb
            od=[b for b in hdots if abs((b[0]+b[2])/2-hcx)<90]
            if not od: log.append('nodot'); continue
            ob=od[0]
            # only junctions that seating changed
            if op_ is not None:
                R=rect(ob[0]-10,Y-12,ob[2]+10,ob[3]+10)
                x=pathops.op(inter(hp,R),inter(op_,R),pathops.PathOp.XOR,fix_winding=True)
                if area(x)<8: log.append('unchanged'); continue
            # Source Han dot piece, sunk 6 units into its bar
            Ya=e[2]+grow; m=10+abs(grow)
            piece=inter(spa,rect(max(e[0]+1,d[0]-m),Ya-6,min(e[1]-1,d[2]+m),d[3]+abs(grow)+8))
            keep=pathops.Path()
            for c in piece.contours:
                if c.bounds[3]>Ya+20: keep.addPath(c)
            keep.simplify(fix_winding=True)
            if not len(list(keep.contours)): log.append('emptypiece'); continue
            np_=keep
            np_=np_.transform(s,0,0,s,hcx-s*dcx,Y-s*Ya)
            nb=np_.bounds
            touching = d[1] <= e[2]+1.5
            if touching and nb[1] > Y-1.0:
                np_=np_.transform(1,0,0,1,0,-(nb[1]-(Y-1.5))); nb=np_.bounds
            cut=rect(min(ob[0],nb[0])-8,Y,max(ob[2],nb[2])+8,max(ob[3],nb[3])+15)
            # the cut may only remove the old dot
            if area(inter(hp,cut))-area(inter(hp,rect(ob[0]-1,Y,ob[2]+1,ob[3]+1)))>40: log.append('clash'); continue
            hp=union(diff(hp,cut),np_); changed=True; log.append('ok')
    if not changed: return 'skip',log
    hp.simplify(fix_winding=True,clockwise=True)
    gn=H.getBestCmap()[ord(ch)]
    g=path_to_glyph(hp); H['glyf'][gn]=g; g.recalcBounds(H['glyf'])
    H['hmtx'][gn]=(H['hmtx'][gn][0],g.xMin)
    return 'ok',log
