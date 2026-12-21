"""Build 1.209 from an untouched 1.208 directory. Rebuild Latin slices afterwards."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools.ttLib import TTFont


def remove_exception(font):
    # The 1.208 ignore rule suppresses ONE_OC between a leading 1 and
    # any digit except 1. Keep all substitutions for end digits intact.
    table = font["GSUB"].table
    indices = {i for record in table.FeatureList.FeatureRecord if record.FeatureTag == "calt"
               for i in record.Feature.LookupListIndex}
    matches = []
    for i in indices:
        lookup = table.LookupList.Lookup[i]
        if lookup.LookupType != 6:
            continue
        for sub in lookup.SubTable:
            if (sub.Format == 3 and not sub.SubstCount and sub.InputGlyphCount == 1
                    and sub.InputCoverage[0].glyphs == ["one.tf"]
                    and sub.BacktrackGlyphCount == sub.LookAheadGlyphCount == 1
                    and set(sub.BacktrackCoverage[0].glyphs) == {"one.tf.or", "one.tf.orh"}
                    and "zero" in sub.LookAheadCoverage[0].glyphs
                    and "one.tf" not in sub.LookAheadCoverage[0].glyphs):
                matches.append((lookup, sub))
    if len(matches) != 1:
        raise ValueError(f"Expected one 1.208 digit exception, found {len(matches)}")
    lookup, sub = matches[0]
    lookup.SubTable.remove(sub)
    lookup.SubTableCount = len(lookup.SubTable)


def build(job):
    src, dest = job
    with TTFont(src, recalcTimestamp=False) as font:
        if font["name"].getDebugName(5) != "Version 1.208":
            raise ValueError(f"Expected 1.208 in {src}")
        if not src.name.startswith("HaldenSC"):
            remove_exception(font)
        font["head"].fontRevision = 1.209
        for record in font["name"].names:
            if record.nameID in (3, 5):
                record.string = record.toUnicode().replace("1.208", "1.209").encode(record.getEncoding())
        dest.parent.mkdir(parents=True, exist_ok=True)
        font.save(dest)
    return dest.name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error("Use separate source and output directories")
    jobs = [(src, args.output / src.relative_to(args.source))
            for pattern in ("ttf/*.ttf", "webfonts/*.woff2", "webfonts/sc/*.woff2")
            for src in sorted(args.source.glob(pattern))]
    with ProcessPoolExecutor(max_workers=5) as pool:
        for name in pool.map(build, jobs):
            print(name, flush=True)
