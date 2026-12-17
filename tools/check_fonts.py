#!/usr/bin/env python3
"""Halden font QA. Run from the repository root:  python3 tools/check_fonts.py

Fails (exit 1) when any of these regress:
  1. tabular figures: every .tf digit has one advance width per font
  2. day/night pairs: Halden Dark (and Display Dark) match the day cut in advance widths and kerning
  3. metadata: one version everywhere, fsType 0, vendor PXTY, copyright present (Adobe notice on Chinese fonts),
     fsSelection REGULAR bit set, win metrics equal within each family
  4. stylesheets: every url in fonts.css / fonts-sc.css exists, each slice only holds characters in its
     unicode-range, and fonts.css and fonts-sc.css never declare the same character twice for one face
  5. outlines: no self-intersecting or overlapping contours in the Latin web fonts
  6. typography: Display digits are tabular by default; desktop · … — match the web Latin glyphs; Chinese
     punctuation sits on the 1 em grid; Han text gets locl (Chinese punctuation forms), halt and chws
  7. the ¼ denominator uses the closed 4
  8. tabular 1 before a decimal point: 21.5 keeps the width of 22.5 and no wide gap opens after the 1
  9. Display proportional pair advances match across grades, tabular advances stay at 1.207 values
Requires: fonttools[woff], uharfbuzz, skia-pathops
"""
import glob, io, itertools, os, re, sys
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
DIGITS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}
WEIGHTS = ["Regular", "Medium", "SemiBold"]
errors = []


def fail(msg):
    errors.append(msg)
    print("  FAIL", msg)


def ok(msg):
    print("  ok  ", msg)


def latin_files():
    return sorted(glob.glob("ttf/*.ttf")) + sorted(
        p for p in glob.glob("webfonts/*.woff2") if "SC" not in os.path.basename(p))


def check_tnum():
    print("1. tabular figures")
    for p in latin_files():
        f = TTFont(p, lazy=True)
        hm = f["hmtx"]
        widths = {hm[g][0] for g in f.getGlyphOrder() if ".tf" in g and g.split(".")[0] in DIGITS}
        (ok if len(widths) == 1 else fail)(f"{p}: tabular digit widths {sorted(widths)}")


def hb_font(path):
    import uharfbuzz as hb
    f = TTFont(path)
    f.flavor = None
    buf = io.BytesIO()
    f.save(buf)
    return hb.Font(hb.Face(buf.getvalue()))


def run_width(font, text):
    import uharfbuzz as hb
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {})
    return sum(p.x_advance for p in buf.glyph_positions)


def check_pairs():
    print("2. day/night pairs")
    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,:;-–()\"'/ÀéÅçøß"
    for day, night in [("Halden", "HaldenDark"), ("HaldenDisplay", "HaldenDisplayDark")]:
        for w in WEIGHTS:
            a, b = f"webfonts/{day}-{w}.woff2", f"webfonts/{night}-{w}.woff2"
            if not (os.path.exists(a) and os.path.exists(b)):
                fail(f"missing {a} or {b}")
                continue
            ta, tb = TTFont(a, lazy=True), TTFont(b, lazy=True)
            if ta.getGlyphOrder() != tb.getGlyphOrder():
                fail(f"{night}-{w}: glyph order differs from {day}")
                continue
            adv = [g for g in ta.getGlyphOrder() if ta["hmtx"][g][0] != tb["hmtx"][g][0]]
            fa, fb = hb_font(a), hb_font(b)
            kern = [x + y for x, y in itertools.product(chars, repeat=2)
                    if run_width(fa, x + y) != run_width(fb, x + y)]
            (ok if not adv and not kern else fail)(
                f"{night}-{w}: {len(adv)} advance and {len(kern)} kerning differences vs {day}")


def check_meta():
    print("3. metadata")
    versions = set()
    for p in sorted(glob.glob("ttf/*.ttf")) + sorted(glob.glob("webfonts/*.woff2")) + sorted(glob.glob("webfonts/*/*.0.woff2")):
        f = TTFont(p, lazy=True)
        n, o = f["name"], f["OS/2"]
        versions.add(n.getDebugName(5))
        cp = n.getDebugName(0) or ""
        problems = []
        if o.fsType != 0: problems.append(f"fsType {o.fsType}")
        if o.achVendID != "PXTY": problems.append(f"vendor {o.achVendID!r}")
        if not cp: problems.append("no copyright")
        is_cjk = "SC" in os.path.basename(p) or p.startswith("ttf/")
        if is_cjk and "Adobe" not in cp: problems.append("no Adobe notice")
        if not o.fsSelection & 0x40: problems.append("REGULAR bit off")
        if "VF" in (n.getDebugName(1) or ""): problems.append("static font named VF")
        (fail if problems else ok)(f"{p}: {', '.join(problems) or 'clean'}")
    (ok if len(versions) == 1 else fail)(f"versions {sorted(versions)}")
    fams = {}
    for p in latin_files():
        fam = re.sub(r"-(Regular|Medium|SemiBold)\..*$", "", p)
        o = TTFont(p, lazy=True)["OS/2"]
        fams.setdefault(fam, set()).add((o.usWinAscent, o.usWinDescent))
    for fam, vals in fams.items():
        (ok if len(vals) == 1 else fail)(f"{fam}: win metrics {sorted(vals)}")


def parse_range(r):
    out = set()
    for part in r.replace(" ", "").split(","):
        part = part[2:]
        if "-" in part:
            a, b = part.split("-")
            out |= set(range(int(a, 16), int(b, 16) + 1))
        else:
            out.add(int(part, 16))
    return out


def check_css():
    print("4. stylesheets")
    seen = {}
    pat = re.compile(r'font-family:\s*"([^"]+)";\s*src:\s*url\("([^"?]+)[^"]*"\).*?font-weight:\s*(\d+).*?unicode-range:\s*([^;]+);', re.S)
    for css in ["fonts.css", "fonts-sc.css"]:
        faces = pat.findall(open(css, encoding="utf-8").read())
        missing, leaks, dupes = 0, 0, 0
        for fam, url, wt, rng in faces:
            cps = parse_range(rng)
            key = (fam, wt)
            dupes += len(seen.setdefault(key, set()) & cps)
            seen[key] |= cps
            if not os.path.exists(url):
                missing += 1
                continue
            extra = set(TTFont(url, lazy=True).getBestCmap()) - cps
            leaks += bool(extra)
        (ok if not (missing or leaks or dupes) else fail)(
            f"{css}: {len(faces)} faces, {missing} missing files, {leaks} slices with characters outside their range, "
            f"{dupes} characters declared twice")


def check_outlines():
    print("5. outlines")
    import pathops
    from fontTools.pens.areaPen import AreaPen
    for p in sorted(p for p in glob.glob("webfonts/*.woff2") if "SC" not in os.path.basename(p)):
        f = TTFont(p)
        gs = f.getGlyphSet()
        bad = []
        for g in f.getGlyphOrder():
            gl = f["glyf"][g]
            if gl.isComposite() or gl.numberOfContours <= 0:
                continue
            path = pathops.Path()
            gs[g].draw(path.getPen())
            a0 = AreaPen()
            gs[g].draw(a0)
            path.simplify(fix_winding=True)
            a1 = AreaPen()
            path.draw(a1)
            if abs(abs(a1.value) - abs(a0.value)) > max(4, 0.002 * abs(a0.value)):
                bad.append(g)
        (ok if not bad else fail)(f"{p}: {len(bad)} glyphs with overlaps {bad[:5]}")


def check_typography():
    print("6. typography")
    for p in sorted(glob.glob("webfonts/HaldenDisplay*.woff2")):
        cm = TTFont(p, lazy=True).getBestCmap()
        bad = [chr(c) for c in range(0x30, 0x3A) if not cm[c].endswith(".tf")]
        (ok if not bad else fail)(f"{p}: proportional default digits {bad}")
    for w in WEIGHTS:
        d, l = TTFont(f"ttf/Halden-{w}.ttf"), TTFont(f"webfonts/Halden-{w}.woff2", lazy=True)
        dc, lc = d.getBestCmap(), l.getBestCmap()
        shared = [hex(c) for c in (0x00B7, 0x2026, 0x2014) if d["hmtx"][dc[c]][0] != l["hmtx"][lc[c]][0]]
        grid = [chr(c) for c in (0x3001, 0x3002, 0xFF0C, 0xFF1A, 0xFF1B) if d["hmtx"][dc[c]][0] != 1000]
        feats = {}
        for t in ("GSUB", "GPOS"):
            tb = d[t].table
            for sr in tb.ScriptList.ScriptRecord:
                if sr.ScriptTag == "hani":
                    feats[t] = {tb.FeatureList.FeatureRecord[i].FeatureTag for i in sr.Script.DefaultLangSys.FeatureIndex}
        missing = [f for t, f in (("GSUB", "locl"), ("GPOS", "halt"), ("GPOS", "chws")) if f not in feats.get(t, set())]
        problems = (["shared punctuation differs from web " + ",".join(shared)] if shared else []) + \
                   (["off-grid " + "".join(grid)] if grid else []) + (["missing " + ",".join(missing)] if missing else [])
        (fail if problems else ok)(f"ttf/Halden-{w}.ttf: {'; '.join(problems) or 'clean'}")



def check_fraction_four():
    print("7. closed 4 in precomposed fractions")
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    for p in sorted(glob.glob("ttf/*.ttf") + glob.glob("webfonts/**/*.woff2", recursive=True)):
        with TTFont(p, lazy=True) as f:
            cmap = f.getBestCmap()
            if 0x00BC not in cmap:
                continue
            glyf = f["glyf"]
            quarter = glyf[cmap[0x00BC]]
            three_quarters = glyf[cmap[0x00BE]] if 0x00BE in cmap else None
            if not quarter.isComposite() or len(quarter.components) != 3:
                fail(f"{p}: ¼ must contain three components")
                continue
            denominator = quarter.components[-1].glyphName
            if three_quarters and three_quarters.isComposite() and denominator != three_quarters.components[-1].glyphName:
                fail(f"{p}: ¼ and ¾ use different denominators")
                continue
            glyphs = f.getGlyphSet()
            pen = DecomposingRecordingPen(glyphs)
            glyphs[denominator].draw(pen)
            closed = sum(op == "closePath" for op, _ in pen.value)
            (ok if closed == 2 else fail)(f"{p}: ¼ denominator has {closed} contours")


def check_one_point():
    print("8. tabular 1 before a decimal point")
    import uharfbuzz as hb
    from fontTools.pens.boundsPen import BoundsPen
    for p in latin_files():
        f = TTFont(p); font = hb_font(p); gs = f.getGlyphSet()
        def ink(text):
            buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties()
            hb.shape(font, buf, {"tnum": True, "calt": True, "kern": True})
            x, boxes = 0, []
            for i, q in zip(buf.glyph_infos, buf.glyph_positions):
                bp = BoundsPen(gs); gs[f.getGlyphName(i.codepoint)].draw(bp)
                boxes.append((x + q.x_offset + bp.bounds[0], x + q.x_offset + bp.bounds[2])); x += q.x_advance
            return [b[0] - a[1] for a, b in zip(boxes, boxes[1:])], x
        (g21, g1p, gp5), w1 = ink("21.5")
        _, w2 = ink("22.5")
        good = w1 == w2 and g1p < 1.25 * gp5
        (ok if good else fail)(f"{p}: 21.5 gaps {round(g21)} / {round(g1p)} / {round(gp5)}, width {w1} vs 22.5 {w2}")


def check_display_spacing():
    import uharfbuzz as hb
    print("9. Display proportional pairs and tabular widths")

    def advances(font, text, features):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(font, buf, features)
        return [p.x_advance for p in buf.glyph_positions]

    # Unchanged cell sizes from 1.207. Check shaping, not just hmtx, so an
    # accidental kern lookup on a contextual .tf alternate is caught too.
    for weight, cell in (("Regular", 638), ("Medium", 637), ("SemiBold", 637)):
        day, dark = [hb_font(f"webfonts/HaldenDisplay{grade}-{weight}.woff2")
                     for grade in ("", "Dark")]
        pnum = {"pnum": True}
        for a, b in itertools.product("0123456789", repeat=2):
            pair = a + b
            if advances(day, pair, pnum) != advances(dark, pair, pnum):
                fail(f"{weight}: different day and night spacing for {pair}")
            for font in (day, dark):
                for features in ({}, {"tnum": True}):
                    if advances(font, pair, features) != [cell, cell]:
                        fail(f"{weight}: tabular pair {pair} changed width")
        if advances(day, "120", pnum) == advances(day, "120", {"pnum": True, "kern": False}):
            fail(f"{weight}: missing proportional kerning for 120")


if __name__ == "__main__":
    for step in (check_tnum, check_pairs, check_meta, check_css, check_outlines, check_typography, check_fraction_four, check_one_point, check_display_spacing):
        step()
    print(f"\n{len(errors)} problem(s)")
    sys.exit(1 if errors else 0)
