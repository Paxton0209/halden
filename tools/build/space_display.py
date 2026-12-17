"""Build 1.208 from a separate 1.207 root. See tools/build/README.md."""
import argparse
import io
import itertools
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import uharfbuzz as hb
from fontTools.otlLib import builder
from fontTools.ttLib import TTFont
from digit_spacing import Font, DIG

WEIGHTS = ('Regular', 'Medium', 'SemiBold')
GLYPHS = 'zero one two three four five six seven eight nine'.split()
# Added left and right bearings in the 1000-unit Display em. Keep the
# leading 1 close to its label. Pair corrections below handle uneven shapes.
BEARINGS = [(8, 8), (4, 10), (11, 9), (9, 9), (10, 7),
            (12, 7), (9, 7), (8, 6), (9, 9), (9, 7)]


def optical_font(path):
    # The repository's optical scanner reads outlines from WOFF2, but
    # HarfBuzz needs an uncompressed sfnt for shaping.
    font = Font(str(path))
    buf = io.BytesIO()
    font.f.flavor = None
    font.f.save(buf)
    font.hb = hb.Font(hb.Face(buf.getvalue()))
    return font


def adjustments(root, weight):
    text, display = (optical_font(root / f'webfonts/{face}-{weight}.woff2')
                     for face in ('Halden', 'HaldenDisplay'))
    pairs = {}
    for i, j in itertools.product(DIG, repeat=2):
        pair = i + j
        # Match the text cut's optical gap. Cap deep open contours at .32 em.
        goal = text.pair(pair, {'pnum': True}, 320)
        (a, x), (b, y) = display.shape(pair, {'pnum': True})
        assert (a, b) == (GLYPHS[int(i)], GLYPHS[int(j)])
        lo, hi = 0, 64
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if display.gap(a, x, b, y + mid, 320) < goal:
                lo = mid
            else:
                hi = mid
        pairs[a, b] = min((lo, hi), key=lambda n: abs(display.gap(a, x, b, y+n, 320) - goal))
    return pairs


def apply_spacing(font, targets, factor):
    bearings = {g: (round(l*factor), round(r*factor))
                for g, (l, r) in zip(GLYPHS, BEARINGS)}
    glyf, metrics = font['glyf'], font['hmtx']
    for name, (left, right) in bearings.items():
        glyph = glyf[name]
        assert glyph.numberOfContours > 0
        glyph.coordinates.translate((left, 0))
        advance, lsb = metrics[name]
        metrics[name] = advance + left + right, lsb + left
    # Composite tabular figures and symbols reuse proportional outlines.
    # Undo the translation at each reference without changing their metrics.
    for name in glyf.keys():
        glyph = glyf[name]
        if not glyph.isComposite():
            continue
        for part in glyph.components:
            if part.glyphName in bearings:
                assert part.getComponentInfo()[1][:4] == (1, 0, 0, 1)
                part.x -= bearings[part.glyphName][0]
                part.flags &= ~0x200  # use the parent advance, not the widened child

    pairs = {}
    for (a, b), delta in targets.items():
        kern = round(delta*factor) - bearings[a][1] - bearings[b][0]
        if kern:
            pairs[a, b] = (builder.buildValue({'XAdvance': kern}), None)
    table = font['GPOS'].table
    lookups = table.LookupList
    subtables = builder.buildPairPosGlyphs(pairs, font.getReverseGlyphMap())
    lookups.Lookup.append(builder.buildLookup(subtables))
    lookups.LookupCount = len(lookups.Lookup)
    for record in table.FeatureList.FeatureRecord:
        if record.FeatureTag == 'kern':
            feature = record.Feature
            feature.LookupListIndex.append(lookups.LookupCount - 1)
            feature.LookupCount = len(feature.LookupListIndex)


def build(job):
    src, dest, targets, factor = job
    f = TTFont(src, recalcTimestamp=False)
    assert f['name'].getDebugName(5) == 'Version 1.207', src
    if targets:
        # Apply the same spacing to both grades without re-thinning the dark outlines.
        apply_spacing(f, targets, factor)
    f['head'].fontRevision = 1.208
    for record in f['name'].names:
        if record.nameID in (3, 5):
            record.string = record.toUnicode().replace('1.207', '1.208').encode(record.getEncoding())
    dest.parent.mkdir(parents=True, exist_ok=True)
    f.save(dest)
    return dest.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--preview', type=float, choices=(0.5, 1., 1.5))
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        sys.exit('Keep the 1.207 originals separate.')
    jobs = []
    for weight in ('Medium',) if args.preview else WEIGHTS:
        targets = adjustments(args.source, weight)
        for grade in ('', 'Dark'):
            path = Path(f'webfonts/HaldenDisplay{grade}-{weight}.woff2')
            jobs.append((args.source/path, args.output/path, targets, args.preview or 1.))
    if not args.preview:
        # The desktop family is Text. Its design and the existing Chinese
        # slices are unchanged. Reissue their version metadata only.
        for pattern in ('ttf/*.ttf', 'webfonts/*.woff2', 'webfonts/sc/*.woff2'):
            for src in sorted(args.source.glob(pattern)):
                if not src.name.startswith('HaldenDisplay'):
                    jobs.append((src, args.output/src.relative_to(args.source), None, 1.))
    with ProcessPoolExecutor(max_workers=5) as pool:
        for name in pool.map(build, jobs):
            print(name, flush=True)


if __name__ == '__main__':
    main()
