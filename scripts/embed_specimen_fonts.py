"""Run after regenerating webfonts with python3 scripts/embed_specimen_fonts.py.
Requires fonttools[woff]. Only the demo page embeds these cuts. No changes to the public CSS.
"""
from pathlib import Path
from base64 import b64encode
from io import BytesIO
from fontTools import subset
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1]
page = root / "index.html"
start = "<!-- BEGIN embedded Halden specimen faces -->"
end = "<!-- END embedded Halden specimen faces -->"
# Include complete Latin word and numeric runs, with punctuation and units.
ranges = [(0x20, 0x7e), (0xa0, 0xa0), (0xb0, 0xb0), (0xb7, 0xb7),
          (0x2010, 0x2015), (0x2018, 0x201d), (0x2026, 0x2026), (0x202f, 0x202f),
          (0x2009, 0x2009), (0x2212, 0x2212)]
points = {n for lo, hi in ranges for n in range(lo, hi + 1)}
unicode_range = ','.join(f'U+{a:X}-{b:X}' if a != b else f'U+{a:X}' for a,b in ranges)

def face(family, style, weight):
    filename = family.replace(' ', '') + '-' + style + '.latin.woff2'
    font = TTFont(root / 'webfonts' / 'latin' / filename, recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = ['*']
    sub = subset.Subsetter(options)
    sub.populate(unicodes=points)
    sub.subset(font)
    buf = BytesIO()
    font.save(buf)
    data = b64encode(buf.getvalue()).decode('ascii')
    return f'''@font-face {{
  font-family: "{family}";
  font-weight: {weight}; font-style: normal; font-display: block;
  unicode-range: {unicode_range};
  src: url("data:font/woff2;base64,{data}") format("woff2");
}}'''

rules = []
for theme in ['', ' Dark']:
    for wt, style in [(400, 'Regular'), (500, 'Medium'), (600, 'SemiBold')]:
        rules.append(face('Halden' + theme, style, wt))
    rules.append(face('Halden Display' + theme, 'Medium', 500))
before, rest = page.read_text().split(start)
_, after = rest.split(end)
page.write_text(before + start + '\n<style>\n' + '\n'.join(rules) + '\n</style>\n' + end + after)
