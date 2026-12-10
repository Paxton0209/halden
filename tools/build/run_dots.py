"""Rebuild top-dot junctions for one weight.
Usage: run_dots.py WEIGHT SRC.ttf OUT.ttf HALDEN_v1.2.3.ttf HALDEN_v1.2.4.ttf changed.json report.json
changed.json maps weight -> string of characters whose outlines differ between v1.2.3 and v1.2.4."""
import sys, json, collections, time, copy
import os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from fix_dots import *
w=sys.argv[1]; src=sys.argv[2]; dst=sys.argv[3]; v123=sys.argv[4]; v124=sys.argv[5]; changed=sys.argv[6]; report=sys.argv[7]
chars=json.load(open(changed))[w]
H=TTFont(src); V3=TTFont(v123); V4=TTFont(v124)
cm3=V3.getBestCmap(); cmh=H.getBestCmap()
stats=collections.Counter(); per={}; t=time.time()
for ch in chars:
    gh=cmh[ord(ch)]; g3=cm3[ord(ch)]
    H['glyf'][gh]=copy.deepcopy(V3['glyf'][g3]); H['hmtx'][gh]=V3['hmtx'][g3]
    try: st,log=fix_char(H,ch,w,V4)
    except Exception as ex: st,log='error',[str(ex)[:80]]
    stats[st]+=1; per[ch]=(st,log)
    for l in log: stats['j_'+l]+=1
H.save(dst)
json.dump(per,open(report,'w'),ensure_ascii=False)
print(w,dict(stats),'time',round(time.time()-t,1))
