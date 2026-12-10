"""Write fonts.css and fonts-sc.css from the slice ranges in build/, and the legacy 622-character SC files.
Run from the repository root after build_latin.py and build_sc.py."""
import json, gzip
from fontTools.ttLib import TTFont
from fontTools import subset
V='1.2.6'
CACHE_VERSION='3.2.6'
WT={'Regular':400,'Medium':500,'SemiBold':600}
import os
HMI={int(x,16) for x in open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'hmi_charset.txt')).read().split()}
for w in WT:
    for kind,name in [('day','HaldenSC'),('dark','HaldenSCDark')]:
        cps=HMI
        f=TTFont(f'build/sc_master_{w}_{kind}.ttf')
        o=subset.Options(); o.flavor='woff2'; o.layout_features=['halt','chws']; o.name_IDs=['*']; o.notdef_outline=True; o.hinting=False
        s=subset.Subsetter(o); s.populate(unicodes=cps); s.subset(f); f.save(f'webfonts/{name}-{w}.woff2')
def face(fam,url,wt,rng):
    return f'@font-face {{\n  font-family: "{fam}";\n  src: url("{url}?v={CACHE_VERSION}") format("woff2");\n  font-weight: {wt}; font-style: normal; font-display: swap;\n  unicode-range: {rng};\n}}\n'
css=[f"""/* Halden {V} web fonts
   Latin families: Halden (Text, opsz 16), Halden Display (opsz 28), Halden Dark and Halden Display Dark
   (OLED night grade: uniform ~5% stroke reduction; advance widths and kerning identical to the day cut).
   Every family is split by script with unicode-range, so a page downloads only what it renders.
   Chinese: this file includes the first two Halden SC / Halden SC Dark slices: CJK punctuation, the original
   622-character cockpit vocabulary and the most frequent Han characters (1,200 in all, about 89% of running
   text). Add fonts-sc.css for all 27,883 characters.
   Tabular figures: font-variant-numeric: tabular-nums (all digits share one advance width). */
"""]
for fam,base in [('Halden','Halden'),('Halden Display','HaldenDisplay'),('Halden Dark','HaldenDark'),('Halden Display Dark','HaldenDisplayDark')]:
    for w,wt in WT.items():
        for name,size,rng in json.load(open(f'build/latin_ranges_{base}-{w}.json')):
            css.append(face(fam,f'webfonts/latin/{base}-{w}.{name}.woff2',wt,rng))
R={(b,w):json.load(open(f'build/sc_ranges_{b}-{w}.json')) for b in ['HaldenSC','HaldenSCDark'] for w in WT}
SCF=[('Halden SC','HaldenSC'),('Halden SC Dark','HaldenSCDark')]
sc=[f"""/* Halden SC {V}: complete Simplified Chinese for Halden SC and Halden SC Dark (27,883 characters per weight).
   Use together with fonts.css, which already holds slices 0-1; the two files never overlap.
   Slices are ordered by character frequency, so typical UI text downloads only the first two or three.
   Han glyphs based on Source Han Sans CN (SIL OFL 1.1). */
"""]
n_slices=len(R[('HaldenSC','Regular')])
for n in range(n_slices):
    for fam,b in SCF:
        for w,wt in WT.items():
            (css if n<2 else sc).append(face(fam,f'webfonts/sc/{b}-{w}.{n}.woff2',wt,R[(b,w)][n][2].replace(',',', ')))
open('fonts.css','w').write(''.join(css)); open('fonts-sc.css','w').write(''.join(sc))
for fn in ['fonts.css','fonts-sc.css']:
    b=open(fn,'rb').read(); print(fn,len(b)//1024,'KB raw',len(gzip.compress(b,9))//1024,'KB gzip',b.count(b'@font-face'),'faces')
