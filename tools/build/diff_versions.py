import sys, json
from fontTools.ttLib import TTFont
V123, V124, OUT = sys.argv[1], sys.argv[2], sys.argv[3]  # folders holding Halden-{w}.ttf, output json
res={}
for w in ['Regular','Medium','SemiBold']:
    a=TTFont(f'{V123}/Halden-{w}.ttf'); b=TTFont(f'{V124}/Halden-{w}.ttf')
    cma=a.getBestCmap(); cmb=b.getBestCmap()
    ga=a['glyf']; gb=b['glyf']; changed=[]
    for cp,gn in cmb.items():
        if not (0x3400<=cp<=0x9fff or 0xf900<=cp<=0xfaff): continue
        x=ga[cma[cp]] if cp in cma else None; y=gb[gn]
        if x is None: continue
        if x.isComposite() or y.isComposite(): continue
        if x.numberOfContours!=y.numberOfContours or (x.numberOfContours>0 and list(x.coordinates)!=list(y.coordinates)): changed.append(chr(cp))
    res[w]=''.join(changed); print(w,len(changed),''.join(changed[:120]))
json.dump(res,open(OUT,'w'),ensure_ascii=False)
s=set(res['Regular'])&set(res['Medium'])&set(res['SemiBold']); print('common',len(s))
