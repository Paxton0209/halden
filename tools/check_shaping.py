#!/usr/bin/env python3
"""Halden shaping regression: desktop TTF vs unsliced WOFF2 of the same Latin font.

Run from anywhere:  python3 tools/check_shaping.py [--root DIR] [--json] [--examples N] [--strict]
Exit status: 0 every pair compared and equal; 1 a difference, a missing partner, an unreadable file,
no pair compared at all, or (with --strict) a skipped pair; 2 bad arguments or uharfbuzz missing.

Pairs are ttf/<Font>-<Weight>.ttf and webfonts/<Font>-<Weight>.woff2. ttf/Halden-* is always expected;
ttf/HaldenDark-* must be complete once one of them exists; every TTF needs its WOFF2. Display families
have no desktop TTF and are not compared. A pair whose version strings (name ID 5) differ is skipped:
two design versions are not compared (check_fonts.py step 3 already fails on mixed versions).

For each pair the WOFF2 is decompressed with fontTools and both files are shaped with HarfBuzz
(direction LTR, script Latn, language en) over representative text, figures and cockpit units, plus
every shared code point of Basic Latin, Latin-1, General Punctuation and a few symbols, under six
feature sets: default, kern off, tnum, tnum + kern off, pnum, pnum + kern off. A text is used only
when both fonts map every character in it; other texts are counted as skipped, not failed.

Glyphs are matched by meaning, never by glyph ID or name:
  - the code points (shared by both fonts) that map to the glyph, and
  - its outline bounds scaled to the em (1 unit of the coarser grid tolerance), and
  - its default advance scaled to the em, only for glyphs that are unencoded or encoded only outside
    the ranges whose static advances check_font_pairs.py already compares.
Positions are compared, for matched glyphs only, as the GPOS part: shaped x advance minus the glyph's default advance,
x/y offsets and y advance, scaled to the em (exact for equal units per em, else 1 coarse unit).

Reported as failures:  missing-partner, unreadable, no-comparison, mapping (glyph count or glyph
meaning differs), cluster (cluster sequence differs), position (GPOS adjustment differs).
Reported as skipped:   pairs with different versions; texts with characters one font lacks.

Not checked here: static advances and coverage (check_font_pairs.py, check_typography), day/night pairs
and the specific spacing promises (check_fonts.py steps 2, 8, 9), Chinese text, other scripts.
Requires: fonttools[woff], uharfbuzz
"""
import argparse
import glob
import io
import json
import os
import re
import sys

from fontTools.pens.boundsPen import ControlBoundsPen
from fontTools.ttLib import TTFont

WEIGHTS = ("Regular", "Medium", "SemiBold")
STEM = re.compile(r"([A-Za-z]+)-(Regular|Medium|SemiBold)")
# Static advances of encoded glyphs in these ranges are compared by check_font_pairs.py.
STATIC_ADVANCE_RANGES = ((0x20, 0x7E), (0xA0, 0xFF), (0x2000, 0x206F), (0x20AC, 0x20AC))
COVERAGE_RANGES = STATIC_ADVANCE_RANGES + ((0x2212, 0x2212), (0x2113, 0x2113), (0x2190, 0x2193))
CHUNK = 24

TEXTS = [
    # text
    "Battery", "Settings", "Il1 lI1 1lI", "K7XQ2P", "USB-C", "AVATAR", "Tolerance", "Wave", "office affix",
    "The quick brown fox jumps over the lazy dog", "Ångström façade naïve", "“Halden” ‘test’ … · —",
    "Drive Mode: Sport", "Tire Pressure", "Range 412 km",
    # figures
    "0123456789", "21.5", "22.5", "11:11", "14:51", "08:45", "12:54", "08:45–17:30", "2026-0417",
    "1,234.5", "−12", "100", "120", "188", "¼ ½ ¾", "1/4",
    # values with units
    "120 km/h", "88 km/h", "21.5 °C", "−4 °C", "72 %", "350 kW", "12.4 kWh/100 km", "3 h 20 min",
    "2 days", "14:41 34", "21.5 · 14:51", "65 mph", "2.4 bar", "36 psi", "500 m", "1.2 km", "15 kWh",
    "3 L/100 km",
]
FEATURE_SETS = [
    ("default", {}),
    ("kern off", {"kern": False}),
    ("tnum", {"tnum": True}),
    ("tnum kern off", {"tnum": True, "kern": False}),
    ("pnum", {"pnum": True}),
    ("pnum kern off", {"pnum": True, "kern": False}),
]
FAIL_CATEGORIES = ("missing-partner", "unreadable", "no-comparison", "mapping", "cluster", "position")


class HarfBuzzShaper:
    """uharfbuzz backend. Clusters are code point indices of the text."""

    def __init__(self):
        import uharfbuzz
        self.hb = uharfbuzz

    def load(self, data):
        face = self.hb.Face(data)
        font = self.hb.Font(face)
        font.scale = (face.upem, face.upem)
        return font

    def shape(self, font, text, features):
        buf = self.hb.Buffer()
        cps = [ord(c) for c in text]
        if hasattr(buf, "add_codepoints"):
            buf.add_codepoints(cps)
        else:
            buf.add_str(text)
        buf.direction = "ltr"
        buf.script = "Latn"
        buf.language = "en"
        self.hb.shape(font, buf, features)
        return [(i.codepoint, i.cluster, p.x_advance, p.y_advance, p.x_offset, p.y_offset)
                for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def in_ranges(cp, ranges):
    return any(lo <= cp <= hi for lo, hi in ranges)


def feature_label(features):
    return next((name for name, f in FEATURE_SETS if f == features), repr(features))


class FontFile:
    def __init__(self, root, rel, shaper):
        with open(os.path.join(root, rel), "rb") as fh:
            data = fh.read()
        if data[:4] in (b"wOF2", b"wOFF"):  # HarfBuzz needs the plain sfnt
            web = TTFont(io.BytesIO(data))
            web.flavor = None
            out = io.BytesIO()
            web.save(out, reorderTables=False)
            data = out.getvalue()
        f = TTFont(io.BytesIO(data), lazy=True)
        self.rel = rel
        self.font = f
        self.upem = f["head"].unitsPerEm
        self.cmap = f.getBestCmap() or {}
        self.order = f.getGlyphOrder()
        self.hmtx = f["hmtx"]
        self.version = (f["name"].getDebugName(5) or "").strip()
        self.glyphs = f.getGlyphSet()
        self.handle = shaper.load(data)
        self._bounds = {}

    def bounds(self, name):
        if name not in self._bounds:
            pen = ControlBoundsPen(self.glyphs)
            self.glyphs[name].draw(pen)
            self._bounds[name] = pen.bounds
        return self._bounds[name]


class Pair:
    def __init__(self, a, b):
        self.a, self.b = a, b
        self.shared = set(a.cmap) & set(b.cmap)
        self.rev = {}
        for font in (a, b):
            rev = {}
            for cp in sorted(self.shared):
                rev.setdefault(font.cmap[cp], []).append(cp)
            self.rev[font.rel] = {g: tuple(cps) for g, cps in rev.items()}
        self.tol = 1.0 / min(a.upem, b.upem) + 1e-9
        self.exact = a.upem == b.upem

    def meaning(self, font, gid):
        name = font.order[gid] if gid < len(font.order) else f"gid{gid}"
        cps = self.rev[font.rel].get(name, ())
        bounds = font.bounds(name) if name in font.glyphs else None
        bounds = None if bounds is None else tuple(v / font.upem for v in bounds)
        with_advance = not cps or not any(in_ranges(cp, STATIC_ADVANCE_RANGES) for cp in cps)
        advance = font.hmtx[name][0] / font.upem if with_advance and name in font.glyphs else None
        return name, cps, bounds, advance

    def close(self, x, y, exact=False):
        if x is None or y is None:
            return x is y
        if isinstance(x, tuple):
            return len(x) == len(y) and all(self.close(p, q, exact) for p, q in zip(x, y))
        return abs(x - y) <= (1e-9 if exact else self.tol)

    def same_meaning(self, ma, mb):
        return ma[1] == mb[1] and self.close(ma[2], mb[2]) and self.close(ma[3], mb[3])


def describe(font, meaning):
    name, cps, bounds, _ = meaning
    where = ",".join(f"U+{c:04X}" for c in cps) if cps else "unencoded"
    box = "empty" if bounds is None else "box " + " ".join(f"{round(v * font.upem)}" for v in bounds)
    return f"{name} [{where}; {box}]"


def coverage_texts(shared):
    cps = [cp for cp in sorted(shared) if in_ranges(cp, COVERAGE_RANGES) and chr(cp).isprintable() and cp != 0x20]
    return ["".join(chr(c) for c in cps[i:i + CHUNK]) for i in range(0, len(cps), CHUNK)]


def compare_pair(pair, shaper, report, label):
    a, b = pair.a, pair.b
    texts, skipped = [], []
    for text in TEXTS:
        missing = sorted({c for c in text if ord(c) not in pair.shared})
        (skipped if missing else texts).append((text, missing))
    texts = [t for t, _ in texts] + coverage_texts(pair.shared)
    shaped = 0
    for text in texts:
        for fname, features in FEATURE_SETS:
            ra, rb = shaper.shape(a.handle, text, features), shaper.shape(b.handle, text, features)
            shaped += 1
            where = f"{text!r} [{fname}]"
            if len(ra) != len(rb):
                names = lambda f, r: " ".join(f.order[g[0]] if g[0] < len(f.order) else str(g[0]) for g in r)
                report.fail("mapping", label, "glyph count differs",
                            f"{where}: {len(ra)} glyphs ({names(a, ra)}) vs {len(rb)} ({names(b, rb)})")
                continue
            matched = []
            for i, (ga, gb) in enumerate(zip(ra, rb)):
                ma, mb = pair.meaning(a, ga[0]), pair.meaning(b, gb[0])
                if pair.same_meaning(ma, mb):
                    matched.append(i)
                else:
                    report.fail("mapping", label, "different glyph at the same place",
                                f"{where} #{i}: {describe(a, ma)} vs {describe(b, mb)}")
            if [g[1] for g in ra] != [g[1] for g in rb]:
                report.fail("cluster", label, "cluster sequence differs",
                            f"{where}: {[g[1] for g in ra]} vs {[g[1] for g in rb]}")
            for i in matched:  # a changed glyph brings its own positioning; report it once, as mapping
                ga, gb = ra[i], rb[i]
                na, nb = pair.meaning(a, ga[0])[0], pair.meaning(b, gb[0])[0]
                da = (ga[2] - (a.hmtx[na][0] if na in a.glyphs else 0), ga[3], ga[4], ga[5])
                db = (gb[2] - (b.hmtx[nb][0] if nb in b.glyphs else 0), gb[3], gb[4], gb[5])
                va, vb = tuple(v / a.upem for v in da), tuple(v / b.upem for v in db)
                if not pair.close(va, vb, exact=pair.exact):
                    report.fail("position", label, "GPOS adjustment differs (x adv delta, y adv, x off, y off)",
                                f"{where} #{i} {na}: {da}/{a.upem} vs {db}/{b.upem}")
    if skipped:
        chars = sorted({c for _, m in skipped for c in m})
        report.notes.append(f"{label}: {len(skipped)} of {len(TEXTS)} texts skipped, characters not mapped by "
                            f"both fonts: {' '.join(f'U+{ord(c):04X}' for c in chars[:8])}{' …' if len(chars) > 8 else ''}")
    return shaped


class Report:
    def __init__(self, examples):
        self.examples = examples
        self.groups = {}
        self.skips = []
        self.notes = []
        self.pairs = []

    def fail(self, category, subject, relation, item):
        self.groups.setdefault((category, subject, relation), []).append(item)

    def result(self, root):
        problems = []
        for (cat, subject, relation), items in sorted(self.groups.items(),
                                                     key=lambda kv: (FAIL_CATEGORIES.index(kv[0][0]), kv[0][1], kv[0][2])):
            problems.append({"category": cat, "subject": subject, "relation": relation, "count": len(items),
                             "examples": [x if len(x) <= 240 else x[:239] + "…" for x in items[:self.examples]]})
        return {"root": root, "pairs": self.pairs, "problems": problems, "skipped": sorted(self.skips),
                "notes": self.notes}


def discover(root):
    ttf, web, unrecognized = {}, {}, []
    for kind, pattern, ext, store in (("ttf", "ttf/*.ttf", ".ttf", ttf), ("web", "webfonts/*.woff2", ".woff2", web)):
        for path in sorted(glob.glob(os.path.join(root, pattern))):
            base = os.path.basename(path)
            m = STEM.fullmatch(base[:-len(ext)])
            if m:
                store[(m.group(1), m.group(2))] = os.path.relpath(path, root).replace(os.sep, "/")
            elif kind == "ttf":
                unrecognized.append(os.path.relpath(path, root).replace(os.sep, "/"))
    return ttf, web, unrecognized


def audit(root, shaper, examples=5):
    report = Report(examples)
    ttf, web, unrecognized = discover(root)
    for rel in unrecognized:
        report.notes.append(f"not checked (name not in the release layout): {rel}")
    expected = {("Halden", w) for w in WEIGHTS}
    if any(fam == "HaldenDark" for fam, _ in ttf):
        expected |= {("HaldenDark", w) for w in WEIGHTS}
    for fam, w in sorted(expected - set(ttf)):
        report.fail("missing-partner", f"{fam} desktop", "TTF missing", f"ttf/{fam}-{w}.ttf")
    loaded = {}

    def load(rel):
        if rel not in loaded:
            try:
                loaded[rel] = FontFile(root, rel, shaper)
            except Exception as e:  # report and carry on
                loaded[rel] = None
                report.fail("unreadable", rel, "cannot be opened or shaped", f"{type(e).__name__}: {e}"[:200])
        return loaded[rel]

    compared = 0
    for key in sorted(ttf):
        fam, w = key
        if key not in web:
            report.fail("missing-partner", ttf[key], "no WOFF2 partner", f"webfonts/{fam}-{w}.woff2")
            continue
        label = f"{ttf[key]} vs {web[key]}"
        a, b = load(ttf[key]), load(web[key])
        if not (a and b):
            continue
        if not a.version or a.version != b.version:
            report.skips.append(f"{label}: version {a.version!r} vs {b.version!r}, different design versions are "
                                f"not compared")
            continue
        pair = Pair(a, b)
        shaped = compare_pair(pair, shaper, report, label)
        if shaped == 0:
            report.skips.append(f"{label}: no text uses only characters both fonts map")
            continue
        compared += 1
        report.pairs.append(f"{label}: {shaped // len(FEATURE_SETS)} texts x {len(FEATURE_SETS)} feature sets, "
                            f"units per em {a.upem} / {b.upem}")
    no_ttf = sorted({fam for fam, _ in web} - {fam for fam, _ in ttf} - {fam for fam, _ in expected})
    if no_ttf:
        report.notes.append(f"web only, no desktop TTF to compare: {', '.join(no_ttf)}")
    if compared == 0:
        report.fail("no-comparison", "release", "no TTF / WOFF2 pair was compared", "nothing shaped")
    return report.result(root)


def exit_code(result, strict=False):
    return 1 if result["problems"] or (strict and result["skipped"]) else 0


def format_text(result):
    lines = [f"Halden shaping regression under {result['root']}"]
    for p in result["pairs"]:
        lines.append(f"pair {p}")
    by_cat = {}
    for p in result["problems"]:
        by_cat.setdefault(p["category"], []).append(p)
    for cat in FAIL_CATEGORIES:
        items = by_cat.get(cat, [])
        lines.append(f"{'FAIL' if items else 'ok  '} {cat}: {len(items)} group(s)")
        for p in items:
            more = f" (+{p['count'] - len(p['examples'])} more)" if p["count"] > len(p["examples"]) else ""
            lines.append(f"       {p['subject']}  {p['relation']}: {p['count']}{more}")
            for ex in p["examples"]:
                lines.append(f"         - {ex}")
    for s in result["skipped"]:
        lines.append(f"SKIP {s}")
    for n in result["notes"]:
        lines.append(f"note {n}")
    lines.append(f"{len(result['pairs'])} pair(s) compared, {len(result['problems'])} problem group(s), "
                 f"{len(result['skipped'])} skipped")
    return "\n".join(lines)


def main(argv=None, shaper=None):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Compare HarfBuzz shaping of Halden desktop TTFs and unsliced WOFF2s.")
    ap.add_argument("--root", default=here, help="repository root (default: the one holding this script)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--examples", type=int, default=5, help="examples shown per group (default 5)")
    ap.add_argument("--strict", action="store_true", help="also fail when a pair is skipped")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.root):
        print(f"not a directory: {args.root}", file=sys.stderr)
        return 2
    if args.examples < 1:
        print("--examples must be at least 1", file=sys.stderr)
        return 2
    if shaper is None:
        try:
            shaper = HarfBuzzShaper()
        except ImportError:
            print("uharfbuzz is not installed: pip install uharfbuzz", file=sys.stderr)
            return 2
    result = audit(args.root, shaper, args.examples)
    print(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True) if args.json else format_text(result))
    return exit_code(result, args.strict)


if __name__ == "__main__":
    sys.exit(main())
