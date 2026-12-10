"""Build Halden Dark and Halden Display Dark from the day cuts by uniform stroke thinning.
Run from the repository root: python3 tools/build/build_dark.py"""
import sys, os, copy; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from thin import thin_font, stem
from fontTools.ttLib import TTFont
from fontTools.pens.areaPen import AreaPen
RATIO=0.05; YF=0.8
def set_names(font, fam, style, ps):
    nm=font['name']
    full=f"{fam} {style}"
    rib = style in ('Regular',)
    for rec in list(nm.names):
        if rec.nameID in (1,2,3,4,6,16,17): nm.removeNames(nameID=rec.nameID)
    ver=font['head'].fontRevision
    vals={1: fam if rib else f"{fam} {style}", 2:'Regular', 3:f"{ver:.3f};PXTY;{ps}", 4:full, 6:ps, 16:fam, 17:style}
    for k,v in vals.items(): nm.setName(v,k,3,1,0x409); nm.setName(v,k,1,0,0)
def build(src, out, fam, style, ps, strength):
    f=TTFont(src); rev=thin_font(f, strength, strength*YF)
    set_names(f,fam,style,ps); f.save(out); return rev
for w in ['Regular','Medium','SemiBold']:
    T=TTFont(f'webfonts/Halden-{w}.woff2'); s=round(stem(T)*RATIO,2)
    r1=build(f'webfonts/Halden-{w}.woff2', f'webfonts/HaldenDark-{w}.woff2','Halden Dark',w,f'HaldenDark-{w}',s)
    D=TTFont(f'webfonts/HaldenDisplay-{w}.woff2'); sd=round(stem(D)*RATIO,2)
    r2=build(f'webfonts/HaldenDisplay-{w}.woff2', f'webfonts/HaldenDisplayDark-{w}.woff2','Halden Display Dark',w,f'HaldenDisplayDark-{w}',sd)
    print(w,'strength text',s,'display',sd,'reverted contours',r1,r2)
