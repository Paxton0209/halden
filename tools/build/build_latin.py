"""Split one Latin web font into unicode-range slices.
Run from the repository root: python3 tools/build/build_latin.py webfonts/Halden-Regular.woff2 webfonts/latin"""
import sys, os, json
from fontTools.ttLib import TTFont
from fontTools import subset
def parse(r):
    out=set()
    for part in r.replace(' ','').split(','):
        part=part[2:]
        if '-' in part: a,b=part.split('-'); out|=set(range(int(a,16),int(b,16)+1))
        else: out.add(int(part,16))
    return out
G={
'cyrillic-ext':'U+0460-052F, U+1C80-1C88, U+20B4, U+2DE0-2DFF, U+A640-A69F, U+FE2E-FE2F',
'cyrillic':'U+0301, U+0400-045F, U+0490-0491, U+04B0-04B1, U+2116',
'greek-ext':'U+1F00-1FFF',
'greek':'U+0370-0377, U+037A-037F, U+0384-038A, U+038C, U+038E-03A1, U+03A3-03FF',
'vietnamese':'U+0102-0103, U+0110-0111, U+0128-0129, U+0168-0169, U+01A0-01A1, U+01AF-01B0, U+0300-0301, U+0303-0304, U+0308-0309, U+0323, U+0329, U+1EA0-1EF9, U+20AB',
'latin-ext':'U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF',
'latin':'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD',
}
def rng(cps):
    s=sorted(cps); rr=[]; a=b=s[0]
    for c in s[1:]:
        if c==b+1: b=c
        else: rr.append((a,b)); a=b=c
    rr.append((a,b)); return ', '.join(f'U+{x:X}' if x==y else f'U+{x:X}-{y:X}' for x,y in rr)
src=sys.argv[1]; outdir=sys.argv[2]; base=os.path.basename(src).replace('.woff2','')
f0=TTFont(src); cm=set(f0.getBestCmap())
assigned=set(); plan=[]
for name in ['latin','latin-ext','vietnamese','cyrillic','cyrillic-ext','greek','greek-ext']:
    cps=(parse(G[name])&cm)-assigned   # each character lives in exactly one slice
    plan.append((name,cps)); assigned|=cps
latin=[p for p in plan if p[0]=='latin'][0][1]
rest=cm-assigned-set(range(0x3000,0x10000)) if False else cm-assigned
plan.append(('symbols',rest))
os.makedirs(outdir,exist_ok=True); res=[]
for name,cps in plan:
    if not cps: continue
    f=TTFont(src)
    o=subset.Options(); o.flavor='woff2'; o.layout_features=['*']; o.name_IDs=['*']; o.notdef_outline=True; o.hinting=False; o.glyph_names=False
    s=subset.Subsetter(o); s.populate(unicodes=cps); s.subset(f)
    out=f'{outdir}/{base}.{name}.woff2'; f.save(out)
    res.append((name,os.path.getsize(out),rng(cps)))
os.makedirs('build',exist_ok=True); json.dump(res,open(f'build/latin_ranges_{base}.json','w'))
print(base,[(n,s//1024) for n,s,_ in res])
