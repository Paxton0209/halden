"""Shaping and coverage tests for Halden's Chinese and English cockpit text."""
import io
from pathlib import Path
import unittest

from fontTools.ttLib import TTFont
import uharfbuzz as hb

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'webfonts'
WEIGHTS = ('Regular', 'Medium', 'SemiBold')


def load(path):
    with TTFont(path, recalcTimestamp=False) as font:
        font.flavor = None
        data = io.BytesIO()
        font.save(data)
        return hb.Font(hb.Face(data.getvalue()))


def shape(font, text, features):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, features)
    return [(g.codepoint, p.x_advance, p.x_offset) for g, p in zip(buf.glyph_infos, buf.glyph_positions)]


class BilingualTests(unittest.TestCase):
    def test_unit_boundaries(self):
        files = sorted((ROOT/'ttf').glob('Halden-*.ttf')) + sorted((WEB/'latin').glob('*.latin.woff2'))
        for file in files:
            font = load(file)
            for features in ({}, {'tnum': True}, {'pnum': True}):
                def space(s):
                    return shape(font, '12 ' + s, features)[2][1]
                with self.subTest(font=file.name, features=features):
                    normal, narrow = space('cars'), space('km/h')
                    self.assertLess(narrow, normal)
                    for word in 'AM PM May Mar MID LOW car day days map max for hrsLeft off and 12:30'.split():
                        self.assertEqual(space(word), normal, word)
                    for unit in 'km/h km mi mph yd ft kW kWh/100 m/s L/100 km² °C % min mins h kPa psi bar rpm RPM Hz GHz A V Nm dB'.split():
                        self.assertEqual(space(unit), narrow, unit)
                    if 'Display' in file.name:
                        self.assertEqual(space(''), narrow)

    def test_cockpit_text_coverage(self):
        samples = (ROOT/'tools/build/cockpit_zh.txt').read_text()
        han = {ord(c) for c in samples if '\u4e00' <= c <= '\u9fff'}
        for family in ('HaldenSC', 'HaldenSCDark'):
            for weight in WEIGHTS:
                covered = set()
                for i in (0, 1):
                    with TTFont(WEB/f'sc/{family}-{weight}.{i}.woff2') as f:
                        covered.update(f.getBestCmap())
                self.assertFalse(han-covered, (family, weight, sorted(han-covered)))

    def test_chinese_dash(self):
        for weight in WEIGHTS:
            for path in [ROOT/f'ttf/Halden-{weight}.ttf', *WEB.glob(f'HaldenSC*-{weight}.woff2'),
                         *(WEB/'sc').glob(f'HaldenSC*-{weight}.0.woff2')]:
                with self.subTest(path=path), TTFont(path) as f:
                    dash, dot = (('emdash.cjk','ellipsis.cjk') if path.suffix == '.ttf'
                                 else (f.getBestCmap()[0x2014], f.getBestCmap()[0x2026]))
                    a,b = f['glyf'][dash], f['glyf'][dot]
                    self.assertEqual((a.xMin, a.xMax, f['hmtx'][dash][0]), (0,1000,1000))
                    self.assertLessEqual(abs(a.yMin+a.yMax-b.yMin-b.yMax), 1)

    def test_dynamic_digits(self):
        for weight in WEIGHTS:
            for family in ('Halden','HaldenDark','HaldenDisplay','HaldenDisplayDark'):
                font = load(WEB/f'latin/{family}-{weight}.latin.woff2')
                features = {} if 'Display' in family else {'tnum': True}
                for samples in ([f'{h:02}:{m:02}' for h in range(24) for m in range(60)],
                                [f'{n} km/h' for n in range(100,1000)]):
                    values = [shape(font, s, features) for s in samples]
                    self.assertEqual(len({sum(g[1] for g in run) for run in values}), 1)
                    self.assertEqual(len({tuple(run[:2]) for s,run in zip(samples,values) if s.startswith('11')}), 1)
