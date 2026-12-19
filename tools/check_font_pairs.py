#!/usr/bin/env python3
"""Halden release integrity: offline consistency checks between font files.

Run from anywhere:  python3 tools/check_font_pairs.py [--root DIR] [--json] [--examples N]
Exit status: 0 clean, 1 problems found (a missing or unreadable file always counts), 2 bad arguments.

This complements tools/check_fonts.py and checks what the README promises across files:

  missing-partner  every font the release layout needs is present: ttf/Halden-*.ttf, the 12 unsliced
                   Latin web fonts, Latin slices for each of them and Chinese slices for Halden SC and
                   Halden SC Dark. Optional groups (ttf/HaldenDark-*.ttf, unsliced webfonts/HaldenSC*.woff2)
                   must be complete once any file of the group exists.
  missing-chars    character coverage, by code point:
                     weights    Regular, Medium and SemiBold of one family cover the same characters
                     day/night  each Dark font covers exactly what its day font covers (Latin, SC, desktop)
                     desktop    ttf/Halden(-Dark)-W covers every Halden SC character of the same weight and
                                grade, and the web Latin characters in Basic Latin, Latin-1, General
                                Punctuation and the euro sign ("Simplified Chinese, English, and numerals")
                     slices     Latin slices cover their whole font. SC standalone files are legacy HMI subsets.
  advance          default advance per code point (scaled when units per em differ):
                     day/night  Halden SC vs SC Dark and desktop Halden vs Halden Dark for every shared code
                                point; Latin web day/night only where the cmap points at different glyph names
                     desktop    ttf vs web Latin in the ranges above, ttf vs Halden SC for the rest of SC
                     slices     every slice vs its unsliced file
  metadata         usWeightClass is 400/500/600 as in the file name; desktop fonts are named so apps group
                   them as Halden / Halden Dark with Regular, Medium, SemiBold; desktop PostScript and full
                   names are unique; unsliced web fonts keep one family name across weights
  glyph-count      the six day Latin cuts (Halden, Halden Display x 3 weights) have the same number of glyphs
                   ("2,933 glyphs per weight across all 12 static Latin cuts"; Dark cuts already match their
                   day cuts through check_fonts.py)
  unreadable       a file that fontTools cannot open

Left out on purpose:
  already in check_fonts.py  tabular widths; Latin web day/night glyph order, advances by glyph and kerning;
                             version, fsType, vendor, copyright, REGULAR bit, win metrics; stylesheets;
                             outlines; desktop · … — vs web; Chinese punctuation grid and features
  intended differences       advances across weights; Text vs Display coverage and advances; desktop
                             characters the web fonts lack (Han extension from Source Han Sans); web Latin
                             outside the ranges above (Cyrillic, Greek, Latin Extended) missing from desktop;
                             the exact counts 2,933 and 27,883 (counts are printed as notes)
Requires: fonttools (plus brotli for WOFF2, as in fonttools[woff])
"""
import argparse
import glob
import json
import os
import re
import sys
import unicodedata

from fontTools.ttLib import TTFont

WEIGHTS = {"Regular": 400, "Medium": 500, "SemiBold": 600}
LATIN_WEB = ("Halden", "HaldenDisplay", "HaldenDark", "HaldenDisplayDark")
SC_WEB = ("HaldenSC", "HaldenSCDark")
DESKTOP = ("Halden", "HaldenDark")
DESKTOP_NAMES = {"Halden": "Halden", "HaldenDark": "Halden Dark"}
DAY_OF = {"HaldenDark": "Halden", "HaldenDisplayDark": "HaldenDisplay", "HaldenSCDark": "HaldenSC"}
SC_OF = {"Halden": "HaldenSC", "HaldenDark": "HaldenSCDark"}
DESKTOP_LATIN = ((0x20, 0x7E), (0xA0, 0xFF), (0x2000, 0x206F), (0x20AC, 0x20AC))
# check_typography in check_fonts.py already compares these between ttf/Halden-W and webfonts/Halden-W.
QA_SHARED_PUNCTUATION = {0x00B7, 0x2026, 0x2014}
CATEGORIES = ("missing-partner", "unreadable", "missing-chars", "advance", "metadata", "glyph-count")

STEM = r"([A-Za-z]+)-(Regular|Medium|SemiBold)"
KIND_NAMES = {"ttf": "desktop", "web": "unsliced web", "latin": "Latin slices", "sc": "Chinese slices"}


class Font:
    """The parts of one font file these checks need."""

    def __init__(self, rel, f):
        self.rel = rel
        self.upem = f["head"].unitsPerEm
        cmap = f.getBestCmap() or {}
        hmtx = f["hmtx"]
        self.chars = {cp: (g, hmtx[g][0]) for cp, g in cmap.items()}
        self.num_glyphs = f["maxp"].numGlyphs
        self.weight_class = f["OS/2"].usWeightClass if "OS/2" in f else None
        name = f["name"]
        self.names = {i: name.getDebugName(i) for i in (1, 2, 4, 6, 16, 17)}


class Logical:
    """One family and weight as a user receives it: a single file, or the union of its slices."""

    def __init__(self, label, fonts):
        self.label = label
        self.upem = fonts[0].upem
        self.chars = {}
        for font in fonts:  # first slice in sorted order wins a code point
            for cp, (g, adv) in font.chars.items():
                if cp not in self.chars:
                    self.chars[cp] = (g, adv * self.upem / font.upem)


class Report:
    def __init__(self, examples):
        self.examples = examples
        self.groups = {}
        self.notes = []

    def add(self, category, subject, relation, items):
        items = list(items)
        if not items:
            return
        key = (category, subject, relation)
        self.groups.setdefault(key, []).extend(items)

    def problems(self):
        out = []
        for (cat, subject, relation), items in sorted(self.groups.items(), key=lambda kv: (CATEGORIES.index(kv[0][0]), kv[0][1], kv[0][2])):
            out.append({"category": cat, "subject": subject, "relation": relation,
                        "count": len(items), "examples": items[:self.examples]})
        return out


def char_label(cp):
    ch = chr(cp)
    shown = ch if unicodedata.category(ch)[0] not in "CZM" else ""
    return f"U+{cp:04X} {shown}".rstrip()


def in_ranges(cp, ranges):
    return any(lo <= cp <= hi for lo, hi in ranges)


def same_advance(a, ua, b, ub):
    if ua == ub:
        return round(a, 3) == round(b, 3)
    return abs(a / ua - b / ub) * max(ua, ub) <= 1 + 1e-6  # one unit of the finer grid


def discover(root):
    """Find release fonts by path. Returns (files, unrecognized) with files keyed by kind."""
    files = {"ttf": {}, "web": {}, "latin": {}, "sc": {}}
    unrecognized = []
    patterns = [("ttf", "ttf/*.ttf", re.compile(STEM + r"\.ttf")),
                ("web", "webfonts/*.woff2", re.compile(STEM + r"\.woff2")),
                ("latin", "webfonts/latin/*.woff2", re.compile(STEM + r"\.[^/]+\.woff2")),
                ("sc", "webfonts/sc/*.woff2", re.compile(STEM + r"\.[^/]+\.woff2"))]
    for kind, pattern, regex in patterns:
        for path in sorted(glob.glob(os.path.join(root, pattern))):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            m = regex.fullmatch(os.path.basename(path))
            if not m:
                unrecognized.append(rel)
                continue
            files[kind].setdefault((m.group(1), m.group(2)), []).append(rel)
    return files, unrecognized


def expected_layout(files):
    """(kind, family, weight, label, reason) for every font the release needs."""
    need = []
    for w in WEIGHTS:
        need.append(("ttf", "Halden", w, f"ttf/Halden-{w}.ttf", "the desktop family (README)"))
        for fam in LATIN_WEB:
            need.append(("web", fam, w, f"webfonts/{fam}-{w}.woff2", "a Latin web family (README, check_fonts.py)"))
            need.append(("latin", fam, w, f"webfonts/latin/{fam}-{w}.*.woff2", "Latin slices loaded by fonts.css (README)"))
        for fam in SC_WEB:
            need.append(("sc", fam, w, f"webfonts/sc/{fam}-{w}.*.woff2", "Chinese slices loaded by fonts.css / fonts-sc.css (README)"))
    if any(fam == "HaldenDark" for fam, _ in files["ttf"]):
        need += [("ttf", "HaldenDark", w, f"ttf/HaldenDark-{w}.ttf", "the rest of desktop Halden Dark")
                 for w in WEIGHTS]
    if any(fam in SC_WEB for fam, _ in files["web"]):
        need += [("web", fam, w, f"webfonts/{fam}-{w}.woff2", "the rest of unsliced Halden SC / SC Dark")
                 for fam in SC_WEB for w in WEIGHTS]
    return need


def load_all(root, files, report):
    fonts = {}
    for kind in files:
        for key, rels in files[kind].items():
            for rel in rels:
                try:
                    with open(os.path.join(root, rel), "rb") as stream, TTFont(stream, lazy=True) as f:
                        fonts[rel] = Font(rel, f)
                except Exception as e:  # report and keep going
                    report.add("unreadable", rel, "fontTools cannot open it", [f"{type(e).__name__}: {e}"[:200]])
    return fonts


def coverage(report, a, b, relation, required=None):
    """Report code points of b (or `required`) that a lacks."""
    want = set(b.chars) if required is None else required
    lacking = sorted(want - set(a.chars))
    report.add("missing-chars", a.label, f"lacks characters of {b.label} ({relation})", map(char_label, lacking))


def advances(report, a, b, relation, cps, glyph_differs_only=False):
    bad = []
    for cp in sorted(cps):
        if cp not in a.chars or cp not in b.chars:
            continue
        (ga, xa), (gb, xb) = a.chars[cp], b.chars[cp]
        if glyph_differs_only and ga == gb:
            continue
        if not same_advance(xa, a.upem, xb, b.upem):
            bad.append(f"{char_label(cp)} {xa:g}/{a.upem} vs {xb:g}/{b.upem}")
    report.add("advance", a.label, f"vs {b.label} ({relation})", bad)


def audit(root, examples=5):
    report = Report(examples)
    files, unrecognized = discover(root)
    for rel in unrecognized:
        report.notes.append(f"not checked (name not in the release layout): {rel}")

    for kind, fam, w, label, reason in expected_layout(files):
        if (fam, w) not in files[kind]:
            report.add("missing-partner", f"{fam} {KIND_NAMES[kind]}", f"missing files, needed as {reason}", [label])

    fonts = load_all(root, files, report)

    def logical(kind, fam, w):
        rels = [r for r in files[kind].get((fam, w), []) if r in fonts]
        if not rels or len(rels) != len(files[kind][(fam, w)]):
            return None  # missing or partly unreadable: already reported
        label = rels[0] if len(rels) == 1 and kind in ("ttf", "web") else f"webfonts/{kind}/{fam}-{w}.*.woff2"
        return Logical(label, [fonts[r] for r in rels])

    # build_sc.py publishes full SC coverage through slices. Standalone
    # SC files retain the original cockpit vocabulary, not the full release.
    hmi = None
    charset = os.path.join(root, "tools", "build", "hmi_charset.txt")
    if os.path.isfile(charset):
        with open(charset, encoding="utf-8") as fh:
            hmi = {int(v, 16) for v in fh.read().split()}

    def web(fam, w):
        """Read SC from published slices, Latin from its unsliced web font."""
        if fam in SC_WEB:
            return logical("sc", fam, w)
        if (fam, w) in files["web"]:
            return logical("web", fam, w)
        return logical("latin" if fam in LATIN_WEB else "sc", fam, w)

    families = [("ttf", fam) for fam in DESKTOP] + [("web", fam) for fam in LATIN_WEB + SC_WEB]
    get = {"ttf": lambda fam, w: logical("ttf", fam, w), "web": web}

    # weights: one family, one character set
    for kind, fam in families:
        present = [(w, get[kind](fam, w)) for w in WEIGHTS]
        present = [(w, lf) for w, lf in present if lf]
        union = set().union(*(set(lf.chars) for _, lf in present)) if present else set()
        for w, lf in present:
            lacking = sorted(union - set(lf.chars))
            report.add("missing-chars", lf.label, f"lacks characters other weights of {fam} have (weights)",
                       map(char_label, lacking))

    # day/night
    for kind, night in [("web", f) for f in DAY_OF] + [("ttf", "HaldenDark")]:
        day = DAY_OF[night]
        for w in WEIGHTS:
            a, b = get[kind](night, w), get[kind](day, w)
            if not (a and b):
                continue  # the absent side is already reported as missing-partner
            coverage(report, a, b, "day/night")
            coverage(report, b, a, "day/night")
            latin_web = kind == "web" and night in LATIN_WEB
            advances(report, a, b, "day/night", set(a.chars) & set(b.chars), glyph_differs_only=latin_web)

    # desktop vs web
    for fam in DESKTOP:
        for w in WEIGHTS:
            desk, lat, sc = logical("ttf", fam, w), web(fam, w), web(SC_OF[fam], w)
            if not desk:
                continue
            if lat:
                need = {cp for cp in lat.chars if in_ranges(cp, DESKTOP_LATIN)}
                coverage(report, desk, lat, "desktop", need)
                skip = QA_SHARED_PUNCTUATION if fam == "Halden" else set()
                advances(report, desk, lat, "desktop", need - skip)
            if sc:
                coverage(report, desk, sc, "desktop")
                latin = set(lat.chars) if lat else set()
                advances(report, desk, sc, "desktop", set(sc.chars) - latin)

    # slices vs unsliced
    for kind, fams in (("latin", LATIN_WEB), ("sc", SC_WEB)):
        for fam in fams:
            for w in WEIGHTS:
                whole, parts = logical("web", fam, w), logical(kind, fam, w)
                if whole and parts:
                    coverage(report, parts, whole, "slices")
                    required = set(parts.chars) & hmi if kind == "sc" and hmi is not None else None
                    coverage(report, whole, parts, "slices", required)
                    advances(report, parts, whole, "slices", set(parts.chars))

    # metadata
    for rel, font in sorted(fonts.items()):
        m = re.search(STEM, os.path.basename(rel))
        expected = WEIGHTS[m.group(2)]
        if font.weight_class != expected:
            subject = rel if not rel.startswith(("webfonts/latin/", "webfonts/sc/")) else \
                re.sub(r"\.[^/]+\.woff2$", ".*.woff2", rel)
            report.add("metadata", subject, f"usWeightClass should be {expected}", [f"{rel}: {font.weight_class}"])
    desktop = {}
    for (fam, w), rels in sorted(files["ttf"].items()):
        font = fonts.get(rels[0])
        if not font or fam not in DESKTOP_NAMES:
            continue
        family = font.names[16] or font.names[1]
        style = font.names[17] or font.names[2]
        if family != DESKTOP_NAMES[fam]:
            report.add("metadata", rels[0], "apps would not list it under its family",
                       [f"typographic family {family!r}, expected {DESKTOP_NAMES[fam]!r}"])
        if (style or "").replace(" ", "").casefold() != w.casefold():
            report.add("metadata", rels[0], "style name does not match the weight", [f"{style!r}, expected {w!r}"])
        for nid, what in ((6, "PostScript name"), (4, "full name")):
            desktop.setdefault((nid, what, font.names[nid]), []).append(rels[0])
    for (nid, what, value), rels in sorted(desktop.items(), key=lambda kv: (kv[0][0], str(kv[0][2]))):
        if len(rels) > 1 or not value:
            for rel in rels:
                report.add("metadata", rel, f"{what} must be unique among desktop fonts",
                           [f"{value!r} also in {', '.join(r for r in rels if r != rel) or 'no other file (empty)'}"])
    for fam in LATIN_WEB + SC_WEB:
        names = {}
        for w in WEIGHTS:
            rels = files["web"].get((fam, w))
            if rels and rels[0] in fonts:
                f = fonts[rels[0]]
                names.setdefault(f.names[16] or f.names[1], []).append(rels[0])
        if len(names) > 1:
            for value, rels in sorted(names.items(), key=lambda kv: str(kv[0])):
                report.add("metadata", f"webfonts/{fam}-*.woff2", "family name differs between weights",
                           [f"{rel}: {value!r}" for rel in rels])

    # glyph count across the six day Latin cuts
    counts = {}
    for fam in ("Halden", "HaldenDisplay"):
        for w in WEIGHTS:
            rels = files["web"].get((fam, w))
            if rels and rels[0] in fonts:
                counts.setdefault(fonts[rels[0]].num_glyphs, []).append(rels[0])
    if len(counts) > 1:
        common = max(counts, key=lambda n: (len(counts[n]), -n))
        for n, rels in sorted(counts.items()):
            if n != common:
                for rel in rels:
                    report.add("glyph-count", rel, f"other day Latin cuts have {common} glyphs", [f"{n} glyphs"])

    # notes
    for n, rels in sorted(counts.items()):
        report.notes.append(f"{n} glyphs: {', '.join(rels)}")
    for fam in SC_WEB:
        sizes = []
        for w in WEIGHTS:
            lf = web(fam, w)
            if lf:
                sizes.append(f"{w} {len(lf.chars)}")
        if sizes:
            report.notes.append(f"{fam} characters per weight: {', '.join(sizes)}")
    if not any(f == "HaldenDark" for f, _ in files["ttf"]):
        report.notes.append("ttf/HaldenDark-*.ttf not in this tree: desktop day/night not checked")
    if not any(f in SC_WEB for f, _ in files["web"]):
        report.notes.append("no unsliced webfonts/HaldenSC*.woff2: Chinese checks use the union of its slices")
    return {"root": root, "fonts": len(fonts), "problems": report.problems(), "notes": report.notes}


def format_text(result):
    lines = [f"Halden release integrity: {result['fonts']} font files read under {result['root']}"]
    by_cat = {}
    for p in result["problems"]:
        by_cat.setdefault(p["category"], []).append(p)
    for cat in CATEGORIES:
        items = by_cat.get(cat, [])
        lines.append(f"{'FAIL' if items else 'ok  '} {cat}: {len(items)} group(s)")
        for p in items:
            more = f" (+{p['count'] - len(p['examples'])} more)" if p["count"] > len(p["examples"]) else ""
            lines.append(f"       {p['subject']}  {p['relation']}: {p['count']}")
            lines.append(f"         e.g. {'; '.join(p['examples'])}{more}")
    for note in result["notes"]:
        lines.append(f"note {note}")
    lines.append(f"{len(result['problems'])} problem group(s)")
    return "\n".join(lines)


def main(argv=None):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Offline consistency checks between Halden release fonts.")
    ap.add_argument("--root", default=here, help="repository root (default: the one holding this script)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--examples", type=int, default=5, help="examples shown per group (default 5)")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.root):
        print(f"not a directory: {args.root}", file=sys.stderr)
        return 2
    if args.examples < 1:
        print("--examples must be at least 1", file=sys.stderr)
        return 2
    result = audit(args.root, args.examples)
    print(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True) if args.json else format_text(result))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
