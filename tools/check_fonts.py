#!/usr/bin/env python3
"""Halden font QA. Run from the repository root:  python3 tools/check_fonts.py

Fails (exit 1) when any of these regress:
  1. tabular figures: every .tf digit has one advance width per font
  2. day/night pairs: Halden Dark (and Display Dark) match the day cut in advance widths and kerning
  3. metadata: one version everywhere, fsType 0, vendor PXTY, copyright present (Adobe notice on Chinese fonts),
     fsSelection REGULAR bit set, win metrics equal within each family
  4. stylesheets: fonts.css / fonts-sc.css parse block by block (no empty sheet, missing or invalid descriptor,
     bad unicode-range), every url exists, each slice only holds characters in its unicode-range, and no
     character is declared twice for one family, weight and style within or across the two sheets
  5. outlines: no self-intersecting or overlapping contours in the Latin web fonts
  6. typography: Display digits are tabular by default; desktop · … — match the web Latin glyphs; Chinese
     punctuation sits on the 1 em grid; Han text gets locl (Chinese punctuation forms), halt and chws
  7. the ¼ denominator uses the closed 4
  8. tabular 1 before a decimal point: 21.5 keeps the width of 22.5 and no wide gap opens after the 1
  9. Display proportional pair advances match across grades, tabular advances stay at 1.207 values
 10. the first two digits of 110–119 retain their ink positions
Requires: fonttools[woff], uharfbuzz, skia-pathops
"""
import glob, io, itertools, os, re, sys
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


# ---------------------------------------------------------------------------
# 4. stylesheets
#
# The check parses each @font-face block on its own instead of running one
# regex over the whole file, so a block with a missing descriptor can never
# borrow one from the next block, reordered descriptors and comments are
# fine, and a sheet with no faces fails. It supports the CSS subset this
# repository uses and reports anything else as a syntax problem rather than
# guessing.
# ---------------------------------------------------------------------------
SHEETS = ("fonts.css", "fonts-sc.css")
REQUIRED_DESCRIPTORS = ("font-family", "src", "font-weight", "unicode-range")
MAX_CODEPOINT = 0x10FFFF
DETAIL_LIMIT = 20


class CssError(Exception):
    def __init__(self, pos, msg):
        super().__init__(msg)
        self.pos, self.msg = pos, msg


def _string_end(text, i):
    """Index just past the quoted string that starts at text[i]."""
    quote, j = text[i], i + 1
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == quote:
            return j + 1
        if c == "\n":
            break
        j += 1
    raise CssError(i, "unterminated string")


def _strip_comments(text):
    """Blank out /* */ comments (outside strings), keeping offsets and newlines."""
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c in "\"'":
            j = _string_end(text, i)
            out.append(text[i:j])
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                raise CssError(i, "unterminated comment")
            out.append(re.sub(r"[^\n]", " ", text[i:j + 2]))
            i = j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _first_char(text, start):
    return start + len(text[start:]) - len(text[start:].lstrip())


def _top_level_rules(text):
    """Return (prelude, prelude_pos, body, body_pos) for each top-level block."""
    rules, depth, start, i = [], 0, 0, 0
    prelude = prelude_pos = body_pos = None
    while i < len(text):
        c = text[i]
        if c in "\"'":
            i = _string_end(text, i)
            continue
        if c == "{":
            if depth == 0:
                prelude, prelude_pos, body_pos = text[start:i].strip(), _first_char(text, start), i + 1
            depth += 1
        elif c == "}":
            if depth == 0:
                raise CssError(i, "unmatched '}'")
            depth -= 1
            if depth == 0:
                rules.append((prelude, prelude_pos, text[body_pos:i], body_pos))
                start = i + 1
        elif c == ";" and depth == 0:
            statement = text[start:i].strip()
            if not statement.startswith("@") or "@font-face" in statement.lower():
                raise CssError(_first_char(text, start), f"statement outside any rule: {statement[:40]!r}")
            start = i + 1  # @charset, @import and the like
        i += 1
    if depth:
        raise CssError(body_pos - 1, "unterminated block")
    if text[start:].strip():
        raise CssError(_first_char(text, start), "text after the last rule")
    return rules


def _split_top(value, sep):
    """Split on sep outside strings and parentheses; return (piece, offset) pairs."""
    pieces, depth, start, i = [], 0, 0, 0
    while i < len(value):
        c = value[i]
        if c in "\"'":
            i = _string_end(value, i)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth < 0:
                raise CssError(i, "unmatched ')'")
        elif c in "{}":
            raise CssError(i, "nested block inside @font-face")
        elif c == sep and depth == 0:
            pieces.append((value[start:i], start))
            start = i + 1
        i += 1
    if depth:
        raise CssError(start, "unclosed '('")
    pieces.append((value[start:], start))
    return pieces


def _declarations(body, base):
    out = []
    for chunk, off in _split_top(body, ";"):
        if not chunk.strip():
            continue
        pos = base + _first_char(chunk, 0) + off
        name, colon, value = chunk.partition(":")
        if not colon or not name.strip():
            raise CssError(pos, f"not a declaration: {chunk.strip()[:40]!r}")
        out.append((name.strip().lower(), value.strip(), pos))
    return out


def parse_family(value):
    m = re.fullmatch(r'"([^"\\]+)"|\'([^\'\\]+)\'|(-?[A-Za-z_][\w-]*(?:\s+-?[A-Za-z_][\w-]*)*)', value)
    if not m:
        raise ValueError(f"font-family must be one name, got {value!r}")
    quoted = m.group(1) or m.group(2)
    return quoted if quoted else " ".join(m.group(3).split())


_SRC_URL = re.compile(
    r'url\(\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'()]*))\s*\)'
    r'(?:\s*format\(\s*(?:"[^"]*"|\'[^\']*\'|[\w-]+)\s*\))?'
    r'(?:\s*tech\(\s*[\w\s,()-]*\))?', re.I)
_SRC_LOCAL = re.compile(r'local\(\s*(?:"[^"]*"|\'[^\']*\'|[^"\'()]+)\s*\)', re.I)


def parse_src(value):
    """Return the url() targets of a src descriptor, in order."""
    urls = []
    for item, _ in _split_top(value, ","):
        item = item.strip()
        m = _SRC_URL.fullmatch(item)
        if m:
            url = next((g for g in m.groups() if g is not None), "")
            if not url.strip():
                raise ValueError("empty url()")
            urls.append(url.strip())
        elif not _SRC_LOCAL.fullmatch(item):
            raise ValueError(f"unsupported src entry {item[:60]!r}")
    if not urls:
        raise ValueError("src has no url()")
    return urls


def local_font_path(url, css_dir):
    """Map a url() to a file path next to the stylesheet; query and fragment are dropped."""
    from urllib.parse import unquote, urlsplit
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or url.startswith("//"):
        raise ValueError(f"not a file in this repository: {url}")
    path = unquote(parts.path)
    if not path:
        raise ValueError(f"url has no path: {url}")
    if path.startswith("/"):
        raise ValueError(f"root-relative url is not checked: {url}")
    return os.path.normpath(os.path.join(css_dir, path))


def parse_weight(value):
    named = {"normal": 400, "bold": 700}
    if value.lower() in named:
        return named[value.lower()]
    if re.fullmatch(r"\d+", value) and 1 <= int(value) <= 1000:
        return int(value)
    raise ValueError(f"unsupported font-weight {value!r} (one number 1-1000, normal or bold)")


def parse_style(value):
    if value.lower() not in ("normal", "italic", "oblique"):
        raise ValueError(f"unsupported font-style {value!r}")
    return value.lower()


_URANGE = re.compile(r"[uU]\+([0-9A-Fa-f?]{1,6})(?:-([0-9A-Fa-f]{1,6}))?")


def merge_ranges(ranges):
    out = []
    for lo, hi in sorted(ranges):
        if out and lo <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def parse_unicode_range(value):
    """Return merged (first, last) code point ranges. Gaps between items are fine."""
    if not value.strip():
        raise ValueError("empty unicode-range")
    ranges = []
    for item in value.split(","):
        token = item.strip()
        m = _URANGE.fullmatch(token)
        if not m:
            raise ValueError(f"bad unicode-range item {token!r}")
        first, last = m.groups()
        if "?" in first:
            if last is not None or not re.fullmatch(r"[0-9A-Fa-f]*\?+", first):
                raise ValueError(f"bad wildcard {token!r}")
            lo, hi = int(first.replace("?", "0"), 16), int(first.replace("?", "F"), 16)
        else:
            lo = int(first, 16)
            hi = int(last, 16) if last is not None else lo
        if hi > MAX_CODEPOINT:
            raise ValueError(f"{token} goes past U+10FFFF")
        if lo > hi:
            raise ValueError(f"{token} is reversed")
        ranges.append((lo, hi))
    return merge_ranges(ranges)


def parse_range(r):
    """Set of code points in a unicode-range value (kept for older callers)."""
    return {cp for lo, hi in parse_unicode_range(r) for cp in range(lo, hi + 1)}


def intersect_ranges(a, b):
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo <= hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def outside_ranges(codepoints, ranges):
    import bisect
    starts = [lo for lo, _ in ranges]
    bad = []
    for cp in sorted(codepoints):
        k = bisect.bisect_right(starts, cp) - 1
        if k < 0 or cp > ranges[k][1]:
            bad.append(cp)
    return bad


def _u(cps):
    shown = ", ".join(f"U+{c:04X}" for c in cps[:3])
    return shown + (f" and {len(cps) - 3} more" if len(cps) > 3 else "")


def _font_cmap(path):
    """Code points a font maps, or None when it has no Unicode cmap. Missing files raise FileNotFoundError."""
    with TTFont(path, lazy=True) as f:
        cmap = f.getBestCmap()
        return None if cmap is None else set(cmap)


def parse_font_faces(text):
    """Split a stylesheet into @font-face descriptor lists.

    Returns (faces, problems): faces are (line, [(name, value, line)]),
    problems are (line, message). A broken sheet structure raises CssError.
    """
    def line(pos):
        return text.count("\n", 0, pos) + 1

    clean = _strip_comments(text)
    faces, problems = [], []
    for prelude, ppos, body, bpos in _top_level_rules(clean):
        name = prelude.lower()
        if name == "@font-face":
            try:
                decls = [(n, v, line(p)) for n, v, p in _declarations(body, bpos)]
            except CssError as e:
                problems.append((line(e.pos), e.msg))
                decls = None
            faces.append((line(ppos), decls))
        elif "@font-face" in name:
            problems.append((line(ppos), f"unexpected rule prelude {prelude[:40]!r}"))
        elif "@font-face" in body.lower():
            problems.append((line(ppos), "@font-face nested inside another rule is not checked"))
    return faces, problems


def audit_stylesheets(sheets, load_cmap=_font_cmap):
    """Check stylesheets given as (label, css_dir, text), in order.

    Returns one dict per sheet with the face count and problems grouped as
    syntax, missing, leaks (slices whose cmap goes past their unicode-range)
    and dupes (characters declared twice for one family, weight and style,
    within a sheet or across sheets). A unicode-range may have gaps and may
    list characters the font lacks; neither is a problem.
    """
    seen = {}   # (family, weight, style) -> [(ranges, where)]
    cmaps = {}
    results = []
    for label, css_dir, text in sheets:
        res = {"sheet": label, "faces": 0, "syntax": [], "missing": [], "leaks": [], "dupes": [], "dupe_chars": 0}
        results.append(res)
        try:
            faces, problems = parse_font_faces(text)
        except CssError as e:
            res["syntax"].append(f"{label}:{text.count(chr(10), 0, e.pos) + 1}: {e.msg}")
            continue
        res["syntax"] += [f"{label}:{ln}: {msg}" for ln, msg in problems]
        res["faces"] = len(faces)
        if not faces:
            res["syntax"].append(f"{label}: no @font-face rules found")
        for ln, decls in faces:
            where = f"{label}:{ln}"
            if decls is None:
                continue
            values, bad = {}, []
            for name, value, dln in decls:
                if name in values:
                    bad.append(f"{label}:{dln}: {name} declared twice in one @font-face")
                values[name] = (value, dln)
            missing = [d for d in REQUIRED_DESCRIPTORS if d not in values]
            if missing:
                bad.append(f"{where}: @font-face without {', '.join(missing)}")
            parsed = {}
            for name, parse in (("font-family", parse_family), ("src", parse_src), ("font-weight", parse_weight),
                                ("font-style", parse_style), ("unicode-range", parse_unicode_range)):
                if name in values:
                    value, dln = values[name]
                    try:
                        parsed[name] = parse(value)
                    except ValueError as e:
                        bad.append(f"{label}:{dln}: {e}")
            paths = []
            for url in parsed.get("src", []):
                try:
                    paths.append(local_font_path(url, css_dir))
                except ValueError as e:
                    bad.append(f"{where}: {e}")
            res["syntax"] += bad
            if bad:
                continue
            ranges = parsed["unicode-range"]
            key = (parsed["font-family"].casefold(), parsed["font-weight"], parsed.get("font-style", "normal"))
            for other, other_where in seen.get(key, []):
                common = intersect_ranges(ranges, other)
                if common:
                    n = sum(hi - lo + 1 for lo, hi in common)
                    res["dupe_chars"] += n
                    res["dupes"].append(
                        f"{where}: {n} characters ({_u([lo for lo, _ in common])}) also declared at {other_where} "
                        f"for {parsed['font-family']} {key[1]} {key[2]}")
            seen.setdefault(key, []).append((ranges, where))
            for path in paths:
                if path not in cmaps:
                    try:
                        cmaps[path] = load_cmap(path)
                    except FileNotFoundError:
                        cmaps[path] = FileNotFoundError
                    except Exception as e:  # a corrupt slice must fail the check, not crash it
                        cmaps[path] = e
                cmap = cmaps[path]
                if cmap is FileNotFoundError:
                    res["missing"].append(f"{where}: missing file {path}")
                elif isinstance(cmap, Exception):
                    res["missing"].append(f"{where}: cannot read {path}: {type(cmap).__name__}: {cmap}")
                elif cmap is None:
                    res["leaks"].append(f"{where}: {path} has no Unicode cmap")
                else:
                    extra = outside_ranges(cmap, ranges)
                    if extra:
                        res["leaks"].append(f"{where}: {path} maps {len(extra)} characters outside its unicode-range ({_u(extra)})")
    return results


def check_css(sheets=SHEETS, load_cmap=_font_cmap):
    print("4. stylesheets")
    inputs = []
    for css in sheets:
        try:
            with open(css, encoding="utf-8-sig") as fh:
                inputs.append((css, os.path.dirname(css), fh.read()))
        except (OSError, UnicodeDecodeError) as e:
            fail(f"{css}: cannot read stylesheet ({e})")
    for r in audit_stylesheets(inputs, load_cmap):
        details = r["syntax"] + r["missing"] + r["leaks"] + r["dupes"]
        summary = (f"{r['sheet']}: {r['faces']} faces, {len(r['syntax'])} syntax problems, {len(r['missing'])} missing files, "
                   f"{len(r['leaks'])} slices with characters outside their range, {r['dupe_chars']} characters declared twice")
        (fail if details else ok)(summary)
        for d in details[:DETAIL_LIMIT]:
            print("        -", d)
        if len(details) > DETAIL_LIMIT:
            print(f"        - … {len(details) - DETAIL_LIMIT} more")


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



def check_stable_one():
    import uharfbuzz as hb
    print("10. tabular 1 in changing speed readouts")
    for path in latin_files() + sorted(glob.glob("webfonts/latin/*.latin.woff2")):
        font = hb_font(path)
        features = {} if "Display" in path else {"tnum": True}
        reference = None
        for suffix in ("", " km/h"):
            positions = set()
            for speed in range(110, 120):
                buf = hb.Buffer()
                buf.add_str(str(speed) + suffix)
                buf.guess_segment_properties()
                hb.shape(font, buf, features)
                x = 0
                edges = []
                for info, pos in zip(buf.glyph_infos[:3], buf.glyph_positions[:3]):
                    bounds = font.get_glyph_extents(info.codepoint)
                    edges.append(x + pos.x_offset + bounds.x_bearing)
                    x += pos.x_advance
                positions.add((edges[0], edges[1], x))
                # A trailing space selects the half-shifted final 1 for unit spacing.
                # Only the bare speed should have three symmetric stems.
                if speed == 111 and not suffix and abs((edges[1] - edges[0]) - (edges[2] - edges[1])) > 2:
                    fail(f"{path}: unequal intervals in 111{suffix}: {edges}")
            if reference is None:
                reference = positions
            if len(positions) != 1 or positions != reference:
                fail(f"{path}: unstable 110–119{suffix}: {sorted(positions)}")


if __name__ == "__main__":
    os.chdir(ROOT)  # here rather than at import, so tests can import this module
    for step in (check_tnum, check_pairs, check_meta, check_css, check_outlines, check_typography, check_fraction_four, check_one_point, check_display_spacing, check_stable_one):
        step()
    print(f"\n{len(errors)} problem(s)")
    sys.exit(1 if errors else 0)
