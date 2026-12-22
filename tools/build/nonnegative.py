"""Build Halden 1.212 from a separate 1.211 tree, or audit the result."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from fontTools.ttLib import TTFont


def pair_values(font):
    if "kern" in font:
        raise ValueError("Unexpected legacy kern table")
    if "GPOS" not in font:
        return
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for sub in lookup.SubTable:
            kind = lookup.LookupType
            if kind == 9:
                kind, sub = sub.ExtensionLookupType, sub.ExtSubTable
            if kind != 2:
                continue
            if sub.Format == 1:
                rows = (s.PairValueRecord for s in sub.PairSet)
            elif sub.Format == 2:
                rows = (r.Class2Record for r in sub.Class1Record)
            else:
                raise ValueError(f"Unknown pair format {sub.Format}")
            for row in rows:
                for pair in row:
                    for value in (pair.Value1, pair.Value2):
                        if value is not None and hasattr(value, "XAdvance"):
                            yield value


def normalize(font):
    changes = 0
    for value in pair_values(font):
        if value.XAdvance < 0:
            # In chws the second opening mark shifts with its trimmed cell.
            # Restore both together. Single-position halt and accents are separate.
            if getattr(value, "XPlacement", None) == value.XAdvance:
                value.XPlacement = 0
            value.XAdvance = 0
            changes += 1
    return changes


def process(job):
    source, dest, rel = job
    with TTFont(source / rel, recalcTimestamp=False, recalcBBoxes=False) as font:
        old = [v.XAdvance for v in pair_values(font)]
        if font["name"].getDebugName(5) != "Version 1.211":
            raise ValueError(str(rel))
        changes = normalize(font)
        font["head"].fontRevision = 1.212
        for name in font["name"].names:
            if name.nameID in (3, 5):
                name.string = name.toUnicode().replace("1.211", "1.212").encode(name.getEncoding())
        font.save(dest / rel)
    with TTFont(dest / rel) as font:
        if [v.XAdvance for v in pair_values(font)] != [max(0, x) for x in old]:
            raise ValueError(f"Pair mismatch: {rel}")
    return changes, sum(x > 0 for x in old)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.dest.resolve():
        parser.error("Use a separate output checkout")
    inputs = [p.relative_to(args.source) for pat in ("ttf/*.ttf", "desktop-display/*.ttf",
              "webfonts/**/*.woff2") for p in args.source.glob(pat)]
    if len(inputs) != 252:
        raise ValueError(f"Incomplete input: {len(inputs)} files")
    with ProcessPoolExecutor(6) as pool:
        counts = list(pool.map(process, [(args.source, args.dest, p) for p in inputs]))
    print("Files, removed negative and retained positive records:", len(inputs),
          sum(c[0] for c in counts), sum(c[1] for c in counts))
