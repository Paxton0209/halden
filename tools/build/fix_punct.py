"""Halden 1.2.5 punctuation for the desktop family (Latin + Simplified Chinese in one font).
- U+00B7, U+2026, U+2014 default to the Latin glyphs used by the web fonts; their Chinese forms become *.cjk
- new full-width Chinese quotes (*.cjk) drawn from Source Han Sans CN, weight- and baseline-matched to Halden
- GSUB locl under the 'hani' script swaps those 7 characters to the Chinese forms inside Han text
- 、。，：；back on the 1 em grid (advance 1000)
- GPOS halt (half-width punctuation) and chws (contextual half-width spacing between adjacent punctuation)
Usage: fix_punct.py WEIGHT DESKTOP.ttf LATIN_WEB.woff2"""
import sys, copy, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pathops
from fontTools.ttLib import TTFont, TTCollection
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib import builder as otl
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen
from thin import thin_glyph

NOTO = os.environ.get("NOTO_CJK_DIR", "/usr/share/fonts/opentype/noto/")
SH_SRC = {"Regular": ("Regular", -5.0), "Medium": ("Medium", -6.0), "SemiBold": ("Medium", 12.0)}
SHARED = {0x00B7: "periodcentered", 0x2026: "ellipsis", 0x2014: "emdash"}
QUOTES = {0x201C: "quotedblleft", 0x201D: "quotedblright", 0x2018: "quoteleft", 0x2019: "quoteright"}
GRID = [0x3001, 0x3002, 0xFF0C, 0xFF1A, 0xFF1B]
# full-width punctuation with its blank half on the right (closing / trailing) and on the left (opening)
RIGHT_SPACE = [0x3001, 0x3002, 0xFF0C, 0xFF0E, 0xFF1A, 0xFF1B, 0xFF01, 0xFF1F, 0xFF09, 0x3015, 0xFF3D, 0xFF5D,
               0x3009, 0x300B, 0x300D, 0x300F, 0x3011, 0x3019, 0x3017]
LEFT_SPACE = [0xFF08, 0x3014, 0xFF3B, 0xFF5B, 0x3008, 0x300A, 0x300C, 0x300E, 0x3010, 0x3018, 0x3016]


def glyph_from_glyphset(gs, name, transform=None):
    pen = TTGlyphPen(gs)
    target = Cu2QuPen(pen, max_err=0.5, reverse_direction=False)
    if transform:
        target = TransformPen(target, transform)
    gs[name].draw(target)
    return pen.glyph()


def add_glyph(font, name, glyph, advance):
    order = font.getGlyphOrder()
    if name not in order:
        order.append(name)
        font.setGlyphOrder(order)
        font["glyf"].glyphOrder = order
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (advance, getattr(glyph, "xMin", 0))
    if "post" in font and hasattr(font["post"], "extraNames"):
        pass


def centre_y(gs, cmap, ch):
    p = BoundsPen(gs)
    gs[cmap[ord(ch)]].draw(p)
    return (p.bounds[1] + p.bounds[3]) / 2


def sorted_features(table):
    """Sort FeatureList by tag and remap every LangSys."""
    fl = table.FeatureList.FeatureRecord
    order = sorted(range(len(fl)), key=lambda i: (fl[i].FeatureTag, i))
    remap = {old: new for new, old in enumerate(order)}
    table.FeatureList.FeatureRecord = [fl[i] for i in order]
    for sr in table.ScriptList.ScriptRecord:
        langs = [sr.Script.DefaultLangSys] + [l.LangSys for l in sr.Script.LangSysRecord]
        for ls in langs:
            if ls is None:
                continue
            ls.FeatureIndex = sorted(remap[i] for i in ls.FeatureIndex)
            ls.FeatureCount = len(ls.FeatureIndex)
            if ls.ReqFeatureIndex != 0xFFFF:
                ls.ReqFeatureIndex = remap[ls.ReqFeatureIndex]
    table.FeatureList.FeatureCount = len(table.FeatureList.FeatureRecord)


def add_feature_for_hani(table, tag, lookup):
    table.LookupList.Lookup.append(lookup)
    table.LookupList.LookupCount = len(table.LookupList.Lookup)
    li = len(table.LookupList.Lookup) - 1
    fr = ot.FeatureRecord()
    fr.FeatureTag = tag
    fr.Feature = ot.Feature()
    fr.Feature.FeatureParams = None
    fr.Feature.LookupListIndex = [li]
    fr.Feature.LookupCount = 1
    table.FeatureList.FeatureRecord.append(fr)
    fi = len(table.FeatureList.FeatureRecord) - 1
    hani = next((sr for sr in table.ScriptList.ScriptRecord if sr.ScriptTag == "hani"), None)
    if hani is None:
        dflt = next(sr for sr in table.ScriptList.ScriptRecord if sr.ScriptTag == "DFLT")
        hani = ot.ScriptRecord()
        hani.ScriptTag = "hani"
        hani.Script = ot.Script()
        hani.Script.DefaultLangSys = copy.deepcopy(dflt.Script.DefaultLangSys)
        hani.Script.LangSysRecord = []
        hani.Script.LangSysCount = 0
        table.ScriptList.ScriptRecord.append(hani)
        table.ScriptList.ScriptRecord.sort(key=lambda r: r.ScriptTag)
        table.ScriptList.ScriptCount = len(table.ScriptList.ScriptRecord)
    hani.Script.DefaultLangSys.FeatureIndex.append(fi)
    hani.Script.DefaultLangSys.FeatureCount = len(hani.Script.DefaultLangSys.FeatureIndex)


def main(weight, desktop, latin):
    D = TTFont(desktop)
    W = TTFont(latin)
    cmap = D.getBestCmap()
    wgs = W.getGlyphSet()
    glyf, hm = D["glyf"], D["hmtx"]
    glyph_map = {n: i for i, n in enumerate(D.getGlyphOrder())}
    subst = {}
    # 1. shared punctuation: keep the Chinese form as *.cjk, put the Latin form back on the default glyph
    for cp, name in SHARED.items():
        g = cmap[cp]
        cjk = name + ".cjk"
        add_glyph(D, cjk, copy.deepcopy(glyf[g]), hm[g][0])
        lat = glyph_from_glyphset(wgs, name)
        glyf[g] = lat
        lat.recalcBounds(glyf)
        hm[g] = (W["hmtx"][name][0], getattr(lat, "xMin", 0))
        subst[g] = cjk
    # 2. full-width Chinese quotes from Source Han Sans CN
    shname, delta = SH_SRC[weight]
    S = TTCollection(NOTO + f"NotoSansCJK-{shname}.ttc").fonts[2]
    sgs, scm = S.getGlyphSet(), S.getBestCmap()
    dgs = D.getGlyphSet()
    dy = centre_y(dgs, cmap, "一") - centre_y(sgs, scm, "一")
    for cp, name in QUOTES.items():
        g = glyph_from_glyphset(sgs, scm[cp], (1, 0, 0, 1, 0, dy))
        p = pathops.Path()
        g.draw(p.getPen(), None)
        p.simplify(fix_winding=True, clockwise=True)
        pen = TTGlyphPen(None)
        p.draw(Cu2QuPen(pen, max_err=0.5))
        g = pen.glyph()
        thin_glyph(g, -delta, -delta)
        add_glyph(D, name + ".cjk", g, 1000)
        subst[cmap[cp]] = name + ".cjk"
    glyph_map = {n: i for i, n in enumerate(D.getGlyphOrder())}
    # 3. 1 em grid
    for cp in GRID:
        g = cmap[cp]
        hm[g] = (1000, hm[g][1])
    # 4. locl for Han text
    gsub = D["GSUB"].table
    add_feature_for_hani(gsub, "locl", otl.buildLookup([otl.buildSingleSubstSubtable(subst)]))
    sorted_features(gsub)
    # 5. halt and chws
    right = sorted({cmap[c] for c in RIGHT_SPACE if c in cmap} | {"quotedblright.cjk", "quoteright.cjk"})
    left = sorted({cmap[c] for c in LEFT_SPACE if c in cmap} | {"quotedblleft.cjk", "quoteleft.cjk"})
    halt_vals = {g: otl.buildValue({"XAdvance": -500}) for g in right}
    halt_vals.update({g: otl.buildValue({"XPlacement": -500, "XAdvance": -500}) for g in left})
    gpos = D["GPOS"].table
    add_feature_for_hani(gpos, "halt", otl.buildLookup(otl.buildSinglePos(halt_vals, glyph_map)))
    pairs = {}
    for a in right:
        for b in right + left:
            pairs[(a, b)] = (otl.buildValue({"XAdvance": -500}), None)   # 。」 ，「 → trim the first
    for a in left:
        for b in left:
            pairs[(a, b)] = (None, otl.buildValue({"XPlacement": -500, "XAdvance": -500}))  # （「 → trim the second
    sub = otl.buildPairPosGlyphs(pairs, glyph_map)
    add_feature_for_hani(gpos, "chws", otl.buildLookup(sub))
    sorted_features(gpos)
    D.save(desktop)
    print(weight, "locl", len(subst), "halt", len(halt_vals), "chws classes", len(right), len(left), "dy", round(dy, 1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
# (applied after main in 1.2.5: Chinese em dash spans the full em so a doubled dash —— reads as one line; see fix_emdash_cjk.py)
