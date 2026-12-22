"""Check generated fonts, including the bundled desktop and web families."""
import unittest
from build.nonnegative import pair_values
from test_bilingual import ROOT, load, TTFont, shape


class PairSpacing(unittest.TestCase):
    def test_pair_advances(self):
        paths = [*ROOT.glob('*/Halden*.ttf'), *ROOT.glob('webfonts/**/*.woff2')]
        self.assertEqual(len(paths), 252)
        for path in paths:
            with self.subTest(path=path), TTFont(path) as font:
                self.assertEqual(font['name'].getDebugName(5), 'Version 1.212')
                self.assertTrue(all(v.XAdvance >= 0 for v in pair_values(font)))

    def test_intro_pairs(self):
        for path in [*ROOT.glob('*/Halden*.ttf'), *ROOT.glob('webfonts/latin/*.latin.woff2')]:
            with self.subTest(path=path):
                font = load(path)
                for pair in ['fa', 'ke', 'To', 'AV']:
                    self.assertEqual(shape(font, pair, {}), shape(font, pair, {'kern': False}))
                self.assertNotEqual(shape(font, 'AI', {}), shape(font, 'AI', {'kern': False}))
