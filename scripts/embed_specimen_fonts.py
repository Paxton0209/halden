"""Run after regenerating webfonts, or after changing the page's text, with
python3 scripts/embed_specimen_fonts.py. Requires fonttools[woff].
Only the demo page uses these cuts. No changes to the public CSS or to webfonts/.

1. Latin: the first-screen Text and Display faces (day and night) are embedded in the page,
   so the first paint is Halden even when a font request stalls.
2. Chinese: every Halden SC / Halden SC Dark character the page itself can show is cut from
   the public slices into small page files under assets/specimen/. They are declared after
   the public rules, so they win for those characters; anything else (text typed into the
   editable samples) still falls through to the public slices in fonts.css and fonts-sc.css.
"""
import hashlib
import html
import re
from pathlib import Path
from base64 import b64encode
from io import BytesIO
from fontTools import subset
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1]
page = root / "index.html"
latin_start = "<!-- BEGIN embedded Halden specimen faces -->"
latin_end = "<!-- END embedded Halden specimen faces -->"
sc_start = "<!-- BEGIN page Halden SC subsets -->"
sc_end = "<!-- END page Halden SC subsets -->"
sc_dir = root / "assets" / "specimen"

# The page sets calt and case (font-feature-settings), tnum and pnum (font-variant-numeric).
# The rest are the features browsers apply by default (fontTools' default list).
# Unused alternates (ss01-ss08, cv01-cv13, salt, aalt, sups...) only add glyphs to the embedded faces.
LATIN_FEATURES = subset.Options().layout_features + ['case', 'cpsp', 'tnum', 'pnum']

# Include complete Latin word and numeric runs, with punctuation and units.
ranges = [(0x20, 0x7e), (0xa0, 0xa0), (0xb0, 0xb0), (0xb7, 0xb7),
          (0x2010, 0x2015), (0x2018, 0x201d), (0x2026, 0x2026), (0x202f, 0x202f),
          (0x2009, 0x2009), (0x2212, 0x2212)]
points = {n for lo, hi in ranges for n in range(lo, hi + 1)}
unicode_range = ','.join(f'U+{a:X}-{b:X}' if a != b else f'U+{a:X}' for a,b in ranges)


def cut(path, unicodes, features, keep_bounds=False):
    # keep_bounds: keep the parent font's head bounding box, so a page cut reports the same font box as its slice
    font = TTFont(path, recalcTimestamp=False, recalcBBoxes=not keep_bounds)
    options = subset.Options()
    options.layout_features = features
    sub = subset.Subsetter(options)
    sub.populate(unicodes=unicodes)
    sub.subset(font)
    buf = BytesIO()
    font.save(buf)
    return buf.getvalue(), set(font.getBestCmap())


def face(family, style, weight):
    filename = family.replace(' ', '') + '-' + style + '.latin.woff2'
    data, _ = cut(root / 'webfonts' / 'latin' / filename, points, LATIN_FEATURES)
    data = b64encode(data).decode('ascii')
    return f'''@font-face {{
  font-family: "{family}";
  font-weight: {weight}; font-style: normal; font-display: block;
  unicode-range: {unicode_range};
  src: url("data:font/woff2;base64,{data}") format("woff2");
}}'''


def css_ranges(cps):
    cps, out, i = sorted(cps), [], 0
    while i < len(cps):
        j = i
        while j + 1 < len(cps) and cps[j + 1] == cps[j] + 1:
            j += 1
        out.append(f'U+{cps[i]:X}' if i == j else f'U+{cps[i]:X}-{cps[j]:X}')
        i = j + 1
    return ', '.join(out)


def parse_ranges(text):
    cps = set()
    for part in text.split(','):
        lo, _, hi = part.strip()[2:].partition('-')
        cps.update(range(int(lo, 16), int(hi or lo, 16) + 1))
    return cps


def page_characters(text):
    """Every character the page can show: markup, i18n attributes and script strings."""
    for a, b in [(latin_start, latin_end), (sc_start, sc_end)]:
        if a in text:
            text = text.split(a)[0] + text.split(b, 1)[1]
    text = re.sub(r'base64,[A-Za-z0-9+/=]+', '', text)
    text += html.unescape(text)
    text += ''.join(chr(int(h, 16)) for h in re.findall(r'\\u([0-9a-fA-F]{4})', text))
    return {ord(c) for c in text}


def sc_faces(chars):
    rules, written = [], set()
    for css in ['fonts.css', 'fonts-sc.css']:
        for block in re.findall(r'@font-face\s*{(.*?)}', (root / css).read_text(), re.S):
            family = re.search(r'font-family:\s*"([^"]+)"', block).group(1)
            if not family.startswith('Halden SC'):
                continue
            src = re.search(r'url\("([^"?]+)', block).group(1)
            weight = re.search(r'font-weight:\s*(\d+)', block).group(1)
            wanted = chars & parse_ranges(re.search(r'unicode-range:\s*([^;]+);', block).group(1))
            if not wanted:
                continue
            data, covered = cut(root / src, wanted, ['*'], keep_bounds=True)
            name = Path(src).name
            (sc_dir / name).write_bytes(data)
            written.add(name)
            version = hashlib.sha1(data).hexdigest()[:8]
            rules.append(f'''@font-face {{
  font-family: "{family}";
  src: url("assets/specimen/{name}?v={version}") format("woff2");
  font-weight: {weight}; font-style: normal; font-display: swap;
  unicode-range: {css_ranges(covered & wanted)};
}}''')
    for stale in sc_dir.glob('*.woff2'):
        if stale.name not in written:
            stale.unlink()
    return rules


def main():
    text = page.read_text()
    sc_dir.mkdir(parents=True, exist_ok=True)
    sc_rules = sc_faces(page_characters(text))

    latin_rules = []
    for theme in ['', ' Dark']:
        for wt, style in [(400, 'Regular'), (500, 'Medium'), (600, 'SemiBold')]:
            latin_rules.append(face('Halden' + theme, style, wt))
        latin_rules.append(face('Halden Display' + theme, 'Medium', 500))

    before, rest = text.split(latin_start)
    _, after = rest.split(latin_end)
    if sc_start in after:
        after = after.split(sc_start)[0] + after.split(sc_end, 1)[1].lstrip('\n')
    after = '\n' + sc_start + '\n<style>\n' + '\n'.join(sc_rules) + '\n</style>\n' + sc_end + after
    page.write_text(before + latin_start + '\n<style>\n' + '\n'.join(latin_rules) + '\n</style>\n' + latin_end + after)


if __name__ == '__main__':
    main()
