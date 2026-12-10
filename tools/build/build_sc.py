"""Build sliced Halden SC / Halden SC Dark web fonts from the desktop TTFs.
Run from the repository root: python3 tools/build/build_sc.py Regular day webfonts/sc build"""
import sys, os, json, collections, copy
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fontTools.ttLib import TTFont
from fontTools import subset
from thin import thin_font
import jieba
w=sys.argv[1]; dark=sys.argv[2]=='dark'; outdir=sys.argv[3]; BUILD=sys.argv[4] if len(sys.argv)>4 else 'build'; os.makedirs(BUILD,exist_ok=True)
VERSION=1.205
# --- frequency order
freq=collections.Counter()
for line in open(os.path.join(os.path.dirname(jieba.__file__),'dict.txt'),encoding='utf-8'):
    parts=line.split()
    if len(parts)>=2:
        for c in parts[0]: freq[c]+=int(parts[1])
src=TTFont(f'ttf/Halden-{w}.ttf'); cmap=src.getBestCmap()
def is_sc(cp): return (0x2E80<=cp<=0x2FDF) or (0x3000<=cp<=0x303F) or (0x3400<=cp<=0x4DBF) or (0x4E00<=cp<=0x9FFF) or (0xF900<=cp<=0xFAFF) or (0xFE30<=cp<=0xFE4F) or (0xFF00<=cp<=0xFFEF) or (0x3100<=cp<=0x312F) or cp in (0x00B7,0x2014,0x2026,0x2018,0x2019,0x201C,0x201D)
cps=[cp for cp in cmap if is_sc(cp)]
han=[cp for cp in cps if 0x3400<=cp<=0x9FFF or 0xF900<=cp<=0xFAFF]
punct=[cp for cp in cps if cp not in han]
# HMI vocabulary from the original Halden SC (622 hand-picked cockpit characters) goes first
hmi={int(x,16) for x in open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'hmi_charset.txt')).read().split()}
han.sort(key=lambda cp:(0 if cp in hmi else 1,-freq.get(chr(cp),0),cp))
sizes=[700,500,600,800,1000,1200]+[1500]*100
slices=[punct+han[:sizes[0]]]; i=sizes[0]; k=1
while i<len(han):
    slices.append(han[i:i+sizes[k]]); i+=sizes[k]; k+=1
# --- master: CJK-only glyph set, optional dark thinning
master=f'{BUILD}/sc_master_{w}_{"dark" if dark else "day"}.ttf'
if not os.path.exists(master):
    f=TTFont(f'ttf/Halden-{w}.ttf')
    # in Halden SC the characters Latin and Chinese share map straight to their Chinese forms
    for t in f['cmap'].tables:
        for cp,g in {0x00B7:'periodcentered.cjk',0x2026:'ellipsis.cjk',0x2014:'emdash.cjk',0x201C:'quotedblleft.cjk',
                     0x201D:'quotedblright.cjk',0x2018:'quoteleft.cjk',0x2019:'quoteright.cjk'}.items():
            if cp in t.cmap and g in f.getGlyphOrder(): t.cmap[cp]=g
    opts=subset.Options(); opts.layout_features=['halt','chws']; opts.layout_scripts=['hani','DFLT']; opts.name_IDs=['*']; opts.name_languages=['*']; opts.notdef_outline=True; opts.glyph_names=False
    opts.hinting=False
    s=subset.Subsetter(opts); s.populate(unicodes=cps); s.subset(f)
    if dark:
        st={'Regular':8,'Medium':8,'SemiBold':6}[w]
        thin_font(f,st,st)
    fam='Halden SC Dark' if dark else 'Halden SC'; ps=('HaldenSCDark' if dark else 'HaldenSC')+'-'+w
    nm=f['name']
    for nid in (1,2,3,4,6,16,17): nm.removeNames(nameID=nid)
    for nid,v in {1:fam if w=='Regular' else f'{fam} {w}',2:'Regular',3:f'{VERSION:.3f};PXTY;{ps}',4:f'{fam} {w}',6:ps,16:fam,17:w}.items():
        nm.setName(v,nid,3,1,0x409); nm.setName(v,nid,1,0,0)
    nm.removeNames(nameID=5); nm.setName(f'Version {VERSION:.3f}',5,3,1,0x409); nm.setName(f'Version {VERSION:.3f}',5,1,0,0)
    nm.setName('Halden SC: Simplified Chinese companion to Halden for web, built from the Halden desktop family. Han glyphs based on Source Han Sans CN.',10,3,1,0x409)
    f['head'].fontRevision=VERSION; f['OS/2'].fsType=0; f['OS/2'].achVendID='PXTY'
    f.save(master)
os.makedirs(outdir,exist_ok=True)
fname=('HaldenSCDark' if dark else 'HaldenSC')+'-'+w
ranges=[]
for n,sl in enumerate(slices):
    f=TTFont(master)
    opts=subset.Options(); opts.flavor='woff2'; opts.layout_features=['halt','chws']; opts.name_IDs=['*']; opts.notdef_outline=True; opts.hinting=False
    s=subset.Subsetter(opts); s.populate(unicodes=sl); s.subset(f)
    out=f'{outdir}/{fname}.{n}.woff2'; f.flavor='woff2'; f.save(out)
    # compact unicode-range string
    srt=sorted(sl); rr=[]; a=b=srt[0]
    for cp in srt[1:]:
        if cp==b+1: b=cp
        else: rr.append((a,b)); a=b=cp
    rr.append((a,b))
    ranges.append((n,os.path.getsize(out),','.join(f'U+{x:X}' if x==y else f'U+{x:X}-{y:X}' for x,y in rr)))
json.dump(ranges,open(f'{BUILD}/sc_ranges_{fname}.json','w'))
print(fname,'slices',len(slices),'total KB',sum(r[1] for r in ranges)//1024,'first slice KB',ranges[0][1]//1024,'chars',len(cps))
