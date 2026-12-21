"""Check Text and Display defaults on desktop and on the web."""

import unittest
from test_bilingual import ROOT, WEB, WEIGHTS, TTFont, load, shape


class ReadingTests(unittest.TestCase):
    def test_readings(self):
        for path in [*ROOT.glob("*/Halden*.ttf"), *WEB.glob("latin/*.latin.woff2")]:
            with self.subTest(path=path):
                font = load(path)
                original = shape(font, "aá", {})
                if "Display" in path.name:
                    self.assertNotEqual(original, shape(font, "aá", {"cv11": True}))
                else:
                    self.assertEqual(original, shape(font, "aá", {"cv11": True}))
                    self.assertNotEqual(original, shape(font, "aá", {"ss09": True}))
                tnum = {"tnum": True}
                # Sliced fonts can omit glyph names. Get the unadjusted
                # tabular figure by turning off optical substitutions.
                digit = shape(font, "1", {"tnum": True, "calt": False})[0]
                self.assertEqual(shape(font, "08:15", tnum)[3], digit)
                self.assertEqual(shape(font, "11:15", tnum)[1], digit)
                self.assertEqual(
                    len(
                        {tuple(shape(font, str(i), tnum)[:2]) for i in range(110, 120)}
                    ),
                    1,
                )
                self.assertEqual(
                    len(
                        {
                            sum(g[1] for g in shape(font, str(i), tnum))
                            for i in range(10, 100)
                        }
                    ),
                    1,
                )

    def test_han(self):
        for weight in WEIGHTS:
            font = TTFont(ROOT / "ttf" / f"Halden-{weight}.ttf")
            for char in "今令含念冷零铃领":
                name = font.getBestCmap()[ord(char)]
                self.assertEqual(font["hmtx"][name][0], 1000)
                self.assertGreater(font["glyf"][name].numberOfContours, 2)
