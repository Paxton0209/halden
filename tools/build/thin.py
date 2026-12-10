"""Uniform stroke thinning (negative emboldening) for TrueType glyf outlines.
Ink-on-right (TrueType) convention is detected per font. Advance widths are kept,
outline shifts are symmetric so side bearings grow by s/2 each side."""
import math
from fontTools.ttLib import TTFont
from fontTools.pens.areaPen import AreaPen

def _contours(gl):
    start=0
    for end in gl.endPtsOfContours:
        yield start,end; start=end+1

def _signed_area(pts):
    a=0
    for i in range(len(pts)):
        x1,y1=pts[i]; x2,y2=pts[(i+1)%len(pts)]
        a+=x1*y2-x2*y1
    return a/2

def thin_glyph(gl, sx, sy, ink_right=True, miter=2.2):
    if gl.isComposite() or gl.numberOfContours<=0: return 0
    coords=gl.coordinates; new=list(coords); reverted=0
    for s,e in _contours(gl):
        pts=[tuple(coords[i]) for i in range(s,e+1)]; n=len(pts)
        if n<3: continue
        out=[]
        for i in range(n):
            p=pts[i]
            j=(i-1)%n
            while pts[j]==p and j!=i: j=(j-1)%n
            k=(i+1)%n
            while pts[k]==p and k!=i: k=(k+1)%n
            ax,ay=p[0]-pts[j][0],p[1]-pts[j][1]; bx,by=pts[k][0]-p[0],pts[k][1]-p[1]
            la=math.hypot(ax,ay); lb=math.hypot(bx,by)
            if la==0 or lb==0: out.append(p); continue
            ax,ay,bx,by=ax/la,ay/la,bx/lb,by/lb
            # outward (away from ink) normal: ink on right -> left normal (-dy,dx)
            sgn=1 if ink_right else -1
            n1=(-ay*sgn,ax*sgn); n2=(-by*sgn,bx*sgn)
            d=n1[0]*n2[0]+n1[1]*n2[1]
            if d<-0.95: out.append(p); continue
            vx,vy=(n1[0]+n2[0])/(1+d),(n1[1]+n2[1])/(1+d)
            m=math.hypot(vx,vy)
            if m>miter: vx,vy=vx/m*miter,vy/m*miter
            # also never move further than 45% of the shorter adjacent segment
            lim=0.45*min(la,lb)
            dx,dy=-vx*sx/2,-vy*sy/2
            dm=math.hypot(dx,dy)
            if dm>lim and dm>0: dx,dy=dx/dm*lim,dy/dm*lim
            out.append((p[0]+dx,p[1]+dy))
        a0=_signed_area(pts); a1=_signed_area(out)
        if a0==0 or (a0>0)!=(a1>0) or abs(a1)<0.35*abs(a0):
            reverted+=1; continue
        for i,q in enumerate(out): new[s+i]=(round(q[0]),round(q[1]))
    for i,q in enumerate(new): gl.coordinates[i]=q
    return reverted

def detect_ink_right(font):
    gs=font['glyf']; cm=font.getBestCmap()
    name=next((n for n in ('O','o') if n in gs.glyphs), None) or cm.get(0x53E3) or cm.get(0x56DE)
    gl=gs[name]
    # largest contour is outer; ink on right of travel => clockwise => negative signed area (y up)
    best=None
    for s,e in _contours(gl):
        pts=[tuple(gl.coordinates[i]) for i in range(s,e+1)]; a=_signed_area(pts)
        if best is None or abs(a)>abs(best): best=a
    return best<0

def thin_font(font, sx, sy, glyphs=None):
    glyf=font['glyf']; hm=font['hmtx']; ink_right=detect_ink_right(font)
    rev=0; names=glyphs if glyphs is not None else font.getGlyphOrder()
    for g in names:
        gl=glyf[g]
        if gl.isComposite() or gl.numberOfContours<=0: continue
        rev+=thin_glyph(gl,sx,sy,ink_right)
    for g in names:
        gl=glyf[g]
        if gl.numberOfContours!=0:
            gl.recalcBounds(glyf); hm[g]=(hm[g][0], getattr(gl,'xMin',0))
    return rev

def stem(font, g='I'):
    gl=font['glyf'][g]; gl.recalcBounds(font['glyf']); return gl.xMax-gl.xMin
