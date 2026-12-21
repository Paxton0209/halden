"""Build Halden 1.210 from a separate, complete 1.209 checkout."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import copy
import re
import sys

from fontTools import subset
from fontTools.otlLib.builder import buildCoverage
from fontTools.ttLib import TTFont

# Case-sensitive. A slash, exponent, digit or punctuation can follow a unit.
# Words after a number, including AM and PM, retain their original space.
UNITS = """
km m cm mm kmh kph mph mi yd ft kmpl rpm RPM rps
kWh Wh MWh mWh kW W MW mW hp PS Nm N kNm
V mV kV A mA Ah mAh Hz kHz MHz GHz kPa Pa MPa bar psi PSI
h hr hrs min mins s sec ms d L l mL ml gal kg g mg t lb lbs
dB dBA TB GB MB KB kB B Mbps kbps Gbps lx lm ns µs μs µm μm
Ω kΩ ° ℃ ℉ % ‰ x
""".split()


def revise_units(font, display):
    """Replace only the calt lookup. Leave the unrelated frac space alone."""
    table = font['GSUB'].table
    indices = {i for r in table.FeatureList.FeatureRecord if r.FeatureTag == 'calt'
               for i in r.Feature.LookupListIndex}
    found = []
    for i in indices:
        lookup = table.LookupList.Lookup[i]
        if lookup.LookupType != 6:
            continue
        for st in lookup.SubTable:
            if (st.Format == 3 and st.SubstCount == 1 and st.InputGlyphCount == 1
                    and set(st.InputCoverage[0].glyphs) == {'space', 'space.tf'}
                    and st.BacktrackGlyphCount == 1):
                found.append((lookup, st))
    if len(found) != 1:
        raise ValueError('Expected exactly one unit-space lookup')
    lookup, rule = found[0]
    letters = lookup.SubTable[0].LookAheadCoverage[0]
    if not {'A', 'z'}.issubset(letters.glyphs):
        raise ValueError('Unexpected word guard')
    cmap = font.getBestCmap()
    gids = font.getReverseGlyphMap()
    rules = []

    def add(context, ignore=False):
        sub = copy.copy(rule)
        sub.LookAheadCoverage = context
        sub.LookAheadGlyphCount = len(context)
        if ignore:
            sub.SubstCount = 0
            sub.SubstLookupRecord = []
        rules.append(sub)

    # Test longer tokens first. At each length, block a partial match
    # before allowing a shorter unit such as A in AM or m in map.
    for size in range(max(map(len, UNITS)), 0, -1):
        add([letters] * (size + 1), ignore=True)
        for unit in UNITS:
            if len(unit) != size or any(ord(ch) not in cmap for ch in unit):
                continue
            add([buildCoverage([cmap[ord(ch)]], gids) for ch in unit])
    if display:
        # A terminal space permits the unit to be set in another size.
        add([buildCoverage(list(gids), gids)], ignore=True)
        add([])
    lookup.SubTable = rules
    lookup.SubTableCount = len(rules)


def center_dash(font, desktop):
    """Use the CJK ellipsis axis and restore a full cell after OLED thinning."""
    cmap = font.getBestCmap()
    name = 'emdash.cjk' if desktop else cmap[0x2014]
    dot = 'ellipsis.cjk' if desktop else cmap[0x2026]
    glyf = font['glyf']
    dash, ref = glyf[name], glyf[dot]
    width = font['hmtx'][name][0]
    if width != 1000 or dash.isComposite():
        raise ValueError('Unexpected Chinese dash')
    dy = round((ref.yMin + ref.yMax - dash.yMin - dash.yMax) / 2)
    for i, (x, y) in enumerate(dash.coordinates):
        dash.coordinates[i] = (round((x-dash.xMin)*width/(dash.xMax-dash.xMin)), y+dy)
    dash.recalcBounds(glyf)
    font['hmtx'][name] = (width, 0)


def stamp(f):
    if f['name'].getDebugName(5) != 'Version 1.209':
        raise ValueError('Build from 1.209 only')
    f['head'].fontRevision = 1.210
    for rec in f['name'].names:
        if rec.nameID in (3, 5):
            rec.string = rec.toUnicode().replace('1.209', '1.210').encode(rec.getEncoding())


def convert(job):
    src, dst = job
    f = TTFont(src, recalcTimestamp=False)
    stamp(f)
    desktop = src.suffix == '.ttf'
    if not src.name.startswith('HaldenSC'):
        revise_units(f, 'Display' in src.name)
    if desktop or src.name.startswith('HaldenSC'):
        center_dash(f, desktop)
    f.save(dst)


def move_han(src, dst, base):
    """Relocate existing glyphs with their exact grade, outlines and metrics."""
    paths = sorted((src/'webfonts/sc').glob(base+'.*.woff2'))
    fonts = {int(p.name.split('.')[1]): TTFont(p, recalcTimestamp=False) for p in paths}
    samples = Path(__file__).with_name('cockpit_zh.txt').read_text()
    needed = {ord(c) for c in samples if '\u4e00' <= c <= '\u9fff'}
    for i in (0, 1):
        needed.difference_update(fonts[i].getBestCmap())
    target = fonts[1]
    center_dash(fonts[0], False)
    for i, f in sorted(fonts.items()):
        if i < 2:
            continue
        cmap = f.getBestCmap()
        promote = needed.intersection(cmap)
        if not promote:
            continue
        for cp in sorted(promote):
            name = cmap[cp]
            glyph = f['glyf'][name]
            if glyph.isComposite() or name in target.getGlyphOrder():
                raise ValueError(f'Unexpected source glyph {name}')
            target['glyf'][name] = glyph
            target['hmtx'][name] = f['hmtx'][name]
            for table in target['cmap'].tables:
                if table.isUnicode():
                    table.cmap[cp] = name
        needed.difference_update(promote)
        options = subset.Options()
        options.name_IDs = ['*']
        options.name_languages = ['*']
        options.layout_features = ['*']
        options.notdef_outline = True
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=set(cmap)-promote)
        subsetter.subset(f)
    if needed:
        raise ValueError(needed)
    for i, f in sorted(fonts.items()):
        stamp(f)
        f.save(dst/'webfonts/sc'/f'{base}.{i}.woff2')


def ranges(cmap):
    out = []
    for n in sorted(cmap):
        if out and n == out[-1][-1]+1:
            out[-1][-1] = n
        else:
            out.append([n,n])
    return ', '.join(f'U+{a:X}' if a == b else f'U+{a:X}-{b:X}' for a,b in out)


def css(dst):
    def update(m):
        f = TTFont(dst/m.group(2), lazy=True)
        return m.group(1) + ranges(f.getBestCmap()) + ';'
    for filename in ('fonts.css','fonts-sc.css'):
        path = dst/filename
        text = path.read_text().replace('1.2.9','1.2.10').replace('3.2.10','3.2.11')
        text = text.replace('1,200 in all, about 89% of running\n   text', '1,216 in all')
        text = text.replace('27,883 characters', '27,887 code points')
        text = re.sub(r'(src: url\("(webfonts/sc/[^?]+)\?[^;]+;[^}]*?unicode-range: )[^;]+;', update, text)
        path.write_text(text)


if __name__ == '__main__':
    src, dst = (Path(arg).resolve() for arg in sys.argv[1:])
    if src == dst:
        raise ValueError('Use a separate source directory')
    jobs = [(p,dst/p.relative_to(src)) for pat in ('ttf/*.ttf','webfonts/*.woff2')
            for p in sorted(src.glob(pat))]
    with ProcessPoolExecutor(max_workers=5) as pool:
        list(pool.map(convert, jobs))
        runs = [pool.submit(move_han, src, dst, base+'-'+weight)
                for base in ('HaldenSC','HaldenSCDark') for weight in ('Regular','Medium','SemiBold')]
        for job in runs:
            job.result()
    css(dst)
