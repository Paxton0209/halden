"""Update 1.206 desktop and daylight web cuts to 1.207. Input and output roots each contain ttf/ and webfonts/. Follow with build_dark.py, build_latin.py and the specimen build."""
from io import BytesIO
import sys, pathops
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib.builder import buildLigatureSubstSubtable,buildLookup,buildLigCaretList
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from pathlib import Path
from copy import deepcopy
from array import array
from bisect import bisect_left
import uharfbuzz as hb
import shutil
weights=['Regular','Medium','SemiBold']
name='t_t.liga'
def run(font,s,**opts):
 b=hb.Buffer();b.add_str(s);b.guess_segment_properties();hb.shape(font,b,opts)
 return [(i.codepoint,p.x_advance,p.x_offset,p.y_offset) for i,p in zip(b.glyph_infos,b.glyph_positions)]
def sculpt(g,n,q):
 c=g[n].coordinates
 def move(i,x,y,amp=1):
  a,b=c[i];c[i]=(a+round(q*amp*x),b+round(q*amp*y))
 # Each quadrant keeps the axial extrema and tangent direction.
 # Redistribute curvature at the shoulders, with greater emphasis on the sides.
 def quarter(ids,x,y,inside=False,amp=1):
  u,v,h,k=(7,15,9,9) if inside else (9,19,11,9)
  for j,dx,dy in zip(ids,[u,h,0],[0,k,v]):move(j,x*dx,y*dy,amp)
 def left(start,inside=False,amp=1):
  quarter([start+1,start+2,start+3],-1,-1,inside,amp)
  quarter([start+7,start+6,start+5],-1,1,inside,amp)
 def right(start,inside=False,amp=1):
  quarter([start+1,start+2,start+3],1,-1,inside,amp)
  quarter([start+7,start+6,start+5],1,1,inside,amp)
 if n=='o':
  left(0)
  quarter([9,10,11],1,1)
  quarter([15,14,13],1,-1)
  right(16,True)
  quarter([25,26,27],-1,1,True)
  quarter([31,30,29],-1,-1,True)
 if n in 'ag':
  p=0 if n=='a' else 18
  b=23 if n=='a' else 38
  left(p,False,.93)
  # Ease into the upright without closing either join; retain the g descender.
  for j,dx,dy in [(9,5,0),(10,4,3),(11,1,2)]:move(p+j,dx,dy)
  for j,dx,dy in [(1,5,0),(2,4,-3),(3,1,-2)]:move((p-j)%(23 if n=='a' else 38),dx,dy)
  right(b,True,.56)
  quarter([b+9,b+10,b+11],-1,1,True,.95)
  quarter([b+15,b+14,b+13],-1,-1,True,.95)
 if n=='c':
  left(0)
  quarter([20,21,22],-1,1,True)
  quarter([26,25,24],-1,-1,True)
  for i,dx,dy in [(9,4,0),(10,7,3),(11,6,5),(12,2,6),(15,3,2),(16,6,6),(17,5,3),(18,3,0)]:
   move(i,dx,dy);move(46-i,dx,-dy)
 if n=='e':
  left(0,False,.94)
  for i,dx,dy in [(9,5,0),(10,10,4),(11,9,9),(12,0,15),
                 (16,-1,-7),(17,-6,-8),(18,-10,-8),(19,-8,0),
                 (21,3,0),(22,5,-3),(23,3,-3),(26,2,-4),(27,5,-5),(28,5,0),
                 (31,2,6),(32,6,7),(33,10,8),(34,7,0)]:
   move(i,dx,dy)
  for i,dx,dy in [(-1,-2,6),(-2,-6,7),(-3,-10,8),(-4,-7,0)]:move(i,dx,dy)
 # Counterweight for the added shoulder area; retain aperture and bar heights.
 def offset(ids,x,y):
  for i in ids:move(i,x,y,1.92)
 if n=='o':
  offset([19,20,21],2,0);offset([27,28,29],-2,0)
  offset([31,16,17],0,-2);offset([23,24,25],0,2)
  for i,x,y in [(18,1,-1),(22,1,1),(26,-1,1),(30,-1,-1)]:move(i,x,y)
 if n=='c':
  offset([22,23,24],-2,0)
  offset([18,19,20],0,2);offset([26,27,28],0,-2)
  for i,x,y in [(21,-1,1),(25,-1,-1),(17,1,1),(29,1,-1)]:move(i,x,y)
 if n=='e':
  offset([15,16,29,len(c)-1],-2,0);offset([30,31],2,0)
  offset([19,20,21],0,-3);offset(range(34,len(c)-3),0,3)
  for i,x,y in [(17,-1,-1),(18,-1,-1),(32,1,1),(33,1,1),(-3,-1,1),(-2,-1,1)]:move(i,x,y)
 if n in 'ag':
  offset([b+11,b+12,b+13],-1,0);offset([b+9,b+10],-1,0);offset([b+14,b+15],-1,0)
 assert c.calcIntBounds()==(g[n].xMin,g[n].yMin,g[n].xMax,g[n].yMax)
def analyze(f,n):
 p=pathops.Path();f.getGlyphSet()[n].draw(p.getPen())
 z=pathops.simplify(p)
 assert abs(z.area-p.area)<1,(n,p.area,z.area)
 return p.area

def shape_font(f):
 f.flavor=None
 buf=BytesIO()
 f.save(buf)
 return hb.Font(hb.Face(buf.getvalue()))
def update(src,dest):
 old=TTFont(src,recalcBBoxes=False,recalcTimestamp=False)
 assert round(old['head'].fontRevision,3)==1.206
 fnt=shape_font(old)
 f=TTFont(src,recalcBBoxes=False,recalcTimestamp=False)
 g=f['glyf']
 def at(n,i,x=None,y=None):
  a=g[n].coordinates
  X,Y=a[i];a[i]=(x if x!=None else X,y if y!=None else Y)
 def shift(n,i,x=0,y=0):
  X,Y=g[n].coordinates[i];at(n,i,X+x,Y+y)
 # Square off the end of the hook, keeping the original turn and extremes.
 for n,inner,outer,corner in [('t',6,13,10),('l',9,0,13)]:
  a=g[n].coordinates
  top=a[inner][1]+2
  bottom=g[n].yMin
  for i in range(inner,corner):at(n,i,y=top)
  for i in range(corner,len(a) if n=='l' else outer+1):at(n,i,y=bottom)
  at(n,corner-1,x=g[n].xMax)
  at(n,outer,y=bottom)
  at(n,(outer+1)%len(a),y=bottom)
  shift(n,inner-1,-3);at(n,inner-1,y=top)
  shift(n,inner-2,0,-4)
  shift(n,outer+1,-5)
  shift(n,outer+2,0,-4)
 # Align terminal edges to horizontal. No change to bowls, widths or descender depth.
 for n,i in [('c',13),('c',32),('e',24),('s',4),('s',26),('g',4)]:
  a=g[n].coordinates
  mid=round((a[i][1]+a[i+1][1])/2)
  if n=='g':mid+=11
  at(n,i,y=mid);at(n,i+1,y=mid)
 for n,i,dx,dy in [('g',4,-4,0),('g',3,-6,2),('g',5,2,0),('g',6,-2,-6),('c',12,3,0),('c',15,-2,4),('c',31,-2,-4),('c',34,3,0),('e',23,1,-5),('e',26,4,0),('s',3,-3,0),('s',6,1,-3),('s',25,3,0),('s',28,-1,2)]:shift(n,i,dx,dy)

 base=list(g['a'].coordinates)
 for n in 'aogec':sculpt(g,n,.5)
 delta=[(x-u,y-v) for (x,y),(u,v) in zip(g['a'].coordinates,base)]
 for n in 'bdpq':
  assert list(g[n].endPtsOfContours)==[22,38]
  for i,(x,y) in enumerate(delta):
   j={'d':i,'b':-i%23,'p':(16-i)%23,'q':(7+i)%23}[n] if i<23 else (23+(23-i)%16 if n in 'bp' else i)
   shift(n,j,-x if n in 'bp' else x,y)
 # Smooth shoulders. Keep the opening, horizontal tangents and stems fixed.
 for i,x,y in [(7,-2,2),(8,-3,0),(10,4,0),(11,5,4),(12,0,8),(17,0,6),(18,6,6),(19,0,1),(20,-3,1),(21,-4,4),(22,0,6)]:
  for n in 'hn':shift(n,i,x,y)
  shift('u',(i-9)%23,-x,-y)
 for i,x,y in [(6,-1,1),(7,-3,0),(9,3,0),(10,3,2),(11,2,2),(15,-1,1),(16,-3,0),(18,4,0),(19,5,4),(20,0,8)]:
  shift('m',i,x,y)
 for k in [25,35]:
  for i,x,y in [(0,0,5),(1,5,5),(2,0,1),(3,-3,1),(4,-4,4),(5,0,5)]:shift('m',k+i,x,y)
 for n in 'aogecsltbdpqhnmu':
  t=g[n]
  assert t.coordinates.calcIntBounds()==(t.xMin,t.yMin,t.xMax,t.yMax),n
  analyze(f,n)
 left,right=[i[1] for i in run(fnt,'tt')]
 g=f['glyf'];t=g['t'];assert len(t.coordinates)==24 and name not in f.getGlyphOrder()
 # Trace the outline once, replacing the inner ends with two continuous edges.
 indices=[(i,left)for i in range(18)]+[(i,0)for i in range(2,24)]+[(i,left)for i in range(20,24)]
 lig=deepcopy(t)
 lig.coordinates=GlyphCoordinates([(t.coordinates[i][0]+dx,t.coordinates[i][1]) for i,dx in indices])
 lig.endPtsOfContours=[len(indices)-1];lig.flags=array('B',[t.flags[i] for i,_ in indices])
 lig.recalcBounds(g)
 h=f['hmtx'];_ = f['post']; gd=f['GDEF'].table; sub=f['GSUB'].table;pos=f['GPOS'].table
 # Preserve glyph IDs of all existing characters and kern the new glyph like t on both sides.
 order=f.getGlyphOrder()[:];g[name]=lig;f.setGlyphOrder(order+[name])
 h[name]=(left+right,lig.xMin)
 gd.GlyphClassDef.classDefs[name]=2
 assert gd.LigCaretList is None
 gd.LigCaretList=buildLigCaretList({name:[left]}, {}, f.getReverseGlyphMap())
 for lk in pos.LookupList.Lookup:
  for s in lk.SubTable:
   if lk.LookupType==9:s=s.ExtSubTable
   if not hasattr(s,'PairSet') and not hasattr(s,'Class1Record'):continue
   cov=s.Coverage.glyphs
   if s.Format==1:
    for ps in s.PairSet:
     for rec in list(ps.PairValueRecord):
      if rec.SecondGlyph=='t':
       clone=deepcopy(rec);clone.SecondGlyph=name;ps.PairValueRecord.append(clone);ps.PairValueCount+=1
    if 't' in cov:
     s.PairSet.append(deepcopy(s.PairSet[cov.index('t')]));s.PairSetCount+=1
   else:
    for d in [s.ClassDef1.classDefs,s.ClassDef2.classDefs]:
     if 't' in d:d[name]=d['t']
   if 't' in cov:cov.append(name)
 # Add a switchable standard ligature. Leave all previous lookups in their original order.
 lk=buildLookup([buildLigatureSubstSubtable({('t','t'):name})],table='GSUB')
 rec=ot.FeatureRecord();rec.FeatureTag='liga';rec.Feature=ot.Feature()
 rec.Feature.FeatureParams=None;rec.Feature.LookupListIndex=[len(sub.LookupList.Lookup)];rec.Feature.LookupCount=1
 sub.LookupList.Lookup.append(lk);sub.LookupList.LookupCount+=1
 features=sub.FeatureList.FeatureRecord
 idx=bisect_left([r.FeatureTag for r in features],'liga')
 features.insert(idx,rec);sub.FeatureList.FeatureCount+=1
 for script in sub.ScriptList.ScriptRecord:
  for lang in [script.Script.DefaultLangSys]+[x.LangSys for x in script.Script.LangSysRecord]:
   if lang is None:continue
   lang.FeatureIndex=sorted([i+(i>=idx) for i in lang.FeatureIndex]+[idx]);lang.FeatureCount=len(lang.FeatureIndex)
   if idx<=lang.ReqFeatureIndex<0xffff:lang.ReqFeatureIndex+=1

 for r in f['name'].names:
  if r.nameID in (3,5):
   r.string=r.toUnicode().replace('1.206','1.207').encode(r.getEncoding())
 f['head'].fontRevision=1.207
 f.save(dest)
 ff=TTFont(dest,checkChecksums=2)
 font=shape_font(ff)
 print(dest.name,ff['maxp'].numGlyphs,left+right,'bridge',left+t.coordinates[18][0]-t.coordinates[0][0],run(font,'Battery'))
 assert ff.getGlyphOrder()==order+[name]
 assert run(font,'tt')==[(len(order),left+right,0,0)]
 for s in ['tt','Settings','Battery','Letter','attitude','better','ttt','tttt','ttft','TT','Bluetooth','tt.','attest','tté','tț','a','1.5','21.5°C','Il1 ¼','120 km/h','14:51','当前车速 120 km/h']+[a+'tt'+b for a in "ATYF.Waefit 1" for b in "eiofltj.,a:9?"]:
  old=run(fnt,s)
  new=run(font,s)
  assert run(font,s,liga=False)==old,(s,'disabled')
  assert sum(x[1]for x in new)==sum(x[1]for x in old),(s,old,new)
  if 'tt' not in s:assert old==new
 for opt in ['cv11','cv13','ss07','calt','tnum']:
  s='Il1 ¼ 21.5°C 22.5°C 1.5 121.0 km 14:51 Navigation Charging 120 km/h'
  assert run(fnt,s,**{opt:True})==run(font,s,**{opt:True})
 for i in range(1000):
  for sep in '.,':
   s=f'{i//10:02}{sep}{i%10}'
   assert run(fnt,s,tnum=True)==run(font,s,tnum=True)

if __name__=='__main__':
 for w in weights:
  for file in [f'ttf/Halden-{w}.ttf', f'webfonts/Halden-{w}.woff2',f'webfonts/HaldenDisplay-{w}.woff2']:
   update(Path(sys.argv[1])/file,Path(sys.argv[2])/file)
