#!/usr/bin/env python3
"""Tests for the stylesheet check (step 4) in check_fonts.py.

Run from the repository root:  python3 -m unittest discover -s tools -p "test_*.py"
Only the standard library and fontTools (already required by check_fonts.py) are used.
"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_fonts as cf  # noqa: E402

# Real fragments copied from fonts.css and fonts-sc.css (v3.2.9).
REAL_LATIN = '@font-face {\n  font-family: "Halden";\n  src: url("webfonts/latin/Halden-Regular.latin.woff2?v=3.2.9") format("woff2");\n  font-weight: 400; font-style: normal; font-display: swap;\n  unicode-range: U+0, U+20-7E, U+A0-AC, U+AE-FF, U+131, U+152-153, U+2BB-2BC, U+2C6, U+2DA, U+2DC, U+304, U+308, U+2000-200B, U+2010-2027, U+202F-2055, U+2057, U+205F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+FEFF;\n}@font-face {\n  font-family: "Halden";\n  src: url("webfonts/latin/Halden-Regular.latin-ext.woff2?v=3.2.9") format("woff2");\n  font-weight: 400; font-style: normal; font-display: swap;\n  unicode-range: U+100-130, U+132-148, U+14A-151, U+154-1C3, U+1C5-254, U+256-27B, U+27E-284, U+286-290, U+292-2A4, U+2A6-2BA, U+2BD-2C5, U+2C7-2CC, U+2CE-2D7, U+2DD-2FF, U+1D00, U+1D0D, U+1D1B, U+1D43, U+1D47-1D49, U+1D4D, U+1D4F-1D50, U+1D52, U+1D56-1D58, U+1D5B, U+1D62-1D65, U+1D9C, U+1DA0, U+1DBB, U+1DBF, U+1E00-1E9B, U+1E9D-1E9F, U+1EF2-1EFF, U+20A0-20AB, U+20AD-20AF, U+20B1-20B5, U+20B8-20BA, U+20BC-20BF, U+2113, U+2C7C, U+2C7F, U+A7FF;\n}'
REAL_SC_REGULAR = '@font-face {\n  font-family: "Halden SC";\n  src: url("webfonts/sc/HaldenSC-Regular.2.woff2?v=3.2.9") format("woff2");\n  font-weight: 400; font-style: normal; font-display: swap;\n  unicode-range: U+4E01, U+4E08, U+4E18, U+4E27, U+4E39, U+4E3D, U+4E43, U+4E4C, U+4E4F, U+4E58, U+4E73, U+4E88, U+4E95, U+4EA1, U+4EA6, U+4EA9, U+4EAD, U+4EC1, U+4EC7, U+4ED7, U+4ED9, U+4EF0, U+4EFF, U+4F0D, U+4F0F-4F11, U+4F19, U+4F1F, U+4F26, U+4F30, U+4F34, U+4F73, U+4F8D, U+4FAF, U+4FB5, U+4FC3, U+4FCA, U+4FD7, U+4FF1, U+500D, U+5018, U+501F, U+503E, U+5065, U+5076-5077, U+5085, U+50A8, U+50E7, U+5188, U+518C, U+51A0, U+51AC, U+51B0, U+51C9, U+51DD, U+51E1, U+51E4, U+51ED, U+51EF, U+520A, U+5211, U+5238, U+5242, U+5249, U+529D, U+52AA, U+52B2, U+52C7, U+52D2, U+52E4, U+5361-5362, U+5377, U+5385, U+5389, U+53D4, U+53F9, U+5409, U+5410, U+5413, U+541B, U+5428, U+5440, U+5446, U+5448, U+54B8, U+54ED, U+54F2, U+552E-552F, U+5531, U+5566, U+558A, U+5609, U+5708, U+5723, U+5740, U+574F, U+575B, U+5761, U+5766, U+57C3, U+57CB, U+5821, U+5830, U+5854, U+585E, U+5893, U+58A8, U+58C1, U+58EE, U+58F3, U+593A, U+5949, U+594B, U+5954, U+5956, U+5965, U+5974, U+5976, U+5999, U+59B9, U+59BB, U+59C6, U+59CA, U+59D0, U+5A03, U+5A46, U+5A5A, U+5A92, U+5B54, U+5B5D, U+5B64, U+5B87, U+5B8F, U+5BAA, U+5BBE-5BBF, U+5BC4, U+5BD2, U+5BE1, U+5BE8, U+5BFA-5BFB, U+5BFF, U+5C0A, U+5C16, U+5C24, U+5C38, U+5C3E, U+5C48, U+5C82, U+5C97, U+5CA9, U+5CAD, U+5CB3, U+5CE1, U+5CF0, U+5D07, U+5DDD, U+5DE7, U+5E01, U+5E05, U+5E10, U+5E45, U+5E78, U+5E7C, U+5E8A, U+5E99, U+5E9F, U+5EF7, U+5F03-5F04, U+5F26, U+5F2F, U+5F79, U+5F7C, U+5F90, U+5F92, U+5FA1, U+5FCC-5FCD, U+5FD8, U+5FE0, U+5FE7, U+6012, U+6050, U+6062, U+6068, U+6070, U+6084, U+6089, U+60A3, U+60A8, U+60B2, U+60DC, U+60E0, U+60E8, U+60EF, U+6108, U+6124, U+6148, U+61C2, U+620F, U+6212, U+622A, U+6234, U+6247, U+624E, U+626B-626C, U+6276, U+6293, U+629A, U+62A2, U+62B1, U+62B5, U+62CD, U+62D2, U+62D4, U+62DC, U+62DF, U+62E9, U+62F3, U+6302, U+632F, U+633A, U+6355, U+63AA, U+63CF, U+63ED, U+63F4, U+641E, U+642D, U+6444, U+6446-6447, U+6478, U+64A4, U+654F, U+656C, U+659C, U+65A4, U+65CB, U+65D7, U+65E6, U+65E8, U+6606, U+6620, U+6628, U+664B, U+6653, U+6676, U+6696, U+66B4, U+66F0, U+66F9, U+66FC, U+66FF, U+670B, U+675C, U+675F, U+676F-6770, U+6790, U+679A, U+679D, U+67D3, U+67F1, U+67F3, U+6842-6843, U+684C, U+6885, U+68A6, U+68B0, U+68C9, U+68CB, U+68EE, U+6B32, U+6B4C, U+6B8A-6B8B, U+6B91, U+6B96, U+6BC1, U+6C0F, U+6C27, U+6C57, U+6C61, U+6C64, U+6C7D, U+6C88, U+6C9F, U+6CC9, U+6CDB, U+6CE5, U+6CEA, U+6CF0, U+6D1B, U+6D25, U+6D53, U+6D59, U+6D5C, U+6D6A, U+6D6E, U+6D82, U+6D89, U+6D8C, U+6D93, U+6DA8, U+6DB2, U+6DE1, U+6DFB, U+6E14, U+6E58, U+6EB6, U+6ED1, U+6EDA, U+6F2B, U+6F5C, U+6F6E, U+6FB3, U+706D, U+707E, U+708E, U+7092, U+70B8, U+70BC, U+70DF, U+70E4, U+70E6-70E7, U+7164, U+718A, U+71C3, U+71D5, U+7206, U+7238-7239, U+7267, U+7275, U+72B9, U+72C2, U+72D0, U+72D7, U+731B, U+732A, U+73A9, U+73CD, U+73E0, U+7434, U+745E, U+74DC, U+7518, U+7533, U+756A, U+758F, U+7591, U+7597, U+75BE, U+75C7, U+7686, U+76C6, U+76D0, U+76D6-76D7, U+76DF, U+76FE, U+7709, U+775B, U+7761, U+77A7, U+77DB, U+786C, U+788E, U+7897, U+78C1, U+78E8, U+795D, U+7965, U+796D, U+79C0-79C1, U+79CB, U+79DF, U+79E6, U+7A00, U+7A0D-7A0E, U+7A74, U+7A77, U+7ADE, U+7AE5, U+7AF9, U+7BAD, U+7BB1, U+7BC7, U+7C4D, U+7C89, U+7CAE, U+7CCA, U+7CD6, U+7D1D, U+7D2B, U+7D2F, U+7EA4, U+7EB2, U+7EB5, U+7EB7-7EB8, U+7EBA, U+7ECD, U+7ED5, U+7ED8, U+7EE3, U+7EE9-7EEA, U+7EFC, U+7F18, U+7F5A, U+7F72, U+7F8A, U+7FBD, U+7FFB-7FFC, U+8010, U+8058, U+8083, U+809A, U+80A0, U+80A9, U+80C6, U+80D6, U+80DE, U+80F6, U+80F8, U+8109, U+810F, U+8131, U+814A, U+8150, U+8170, U+8179, U+817E-817F, U+820D, U+821E, U+8230, U+8247, U+82D7, U+8352, U+8361, U+83AB, U+83B1-83B2, U+83CC, U+8428, U+8463, U+846C, U+848B, U+84B8, U+864E, U+8651, U+865A, U+866B, U+86CB, U+8870, U+8881, U+888B, U+8896, U+88AD, U+88C1, U+8986, U+89E6, U+8A89, U+8BA2, U+8BA8, U+8BAF, U+8BBF, U+8BCF, U+8BDA, U+8BE2, U+8BE6, U+8BEF, U+8BFA, U+8BFE, U+8C0B, U+8C13, U+8C46, U+8C6A, U+8C8C, U+8D1D, U+8D21, U+8D24, U+8D2B, U+8D2D, U+8D2F, U+8D37-8D38, U+8D3C, U+8D4B, U+8D4F, U+8D56, U+8D5E, U+8D64, U+8D6B, U+8D74-8D75, U+8D8B, U+8DA3, U+8DC3, U+8DD1, U+8DE8, U+8DEA, U+8DF3, U+8DF5, U+8F70, U+8F88-8F89, U+8F9B, U+8F9E, U+8FBD, U+8FC1, U+8FC5, U+8FDD, U+8FDF, U+8FEB, U+8FF7, U+8FF9, U+9003, U+9012, U+903C, U+904D, U+906D, U+9093, U+90AE, U+90BB, U+90CE, U+90D1, U+90E1, U+90ED, U+9192, U+91CA, U+9286, U+9428, U+94A2, U+94DC, U+94FA, U+9505, U+951B, U+9526, U+955C, U+95EA, U+95EF, U+95F9, U+9601, U+9605, U+963B, U+9655, U+966A, U+9676-9677, U+9686, U+9690, U+9694, U+969C, U+96B6, U+96D5, U+9707, U+97E6, U+97E9, U+9877, U+9881, U+9887, U+9897, U+989C, U+9910, U+996E, U+9970, U+9A7B, U+9A82, U+9A91, U+9B3C, U+9B42, U+9B4F, U+9B54, U+9C81, U+9E1F, U+9E21, U+9E7F, U+9EA6, U+9EBB, U+9ECE, U+9ED8, U+9F13, U+9F3B, U+9F84;\n}'


def face(family='"Halden"', src='url("a.woff2")', weight="400", rng="U+20-7E", style=None, extra=""):
    parts = [f"font-family: {family}" if family is not None else "",
             f"src: {src}" if src is not None else "",
             f"font-weight: {weight}" if weight is not None else "",
             f"font-style: {style}" if style is not None else "",
             f"unicode-range: {rng}" if rng is not None else "",
             extra]
    return "@font-face {\n  " + ";\n  ".join(p for p in parts if p) + ";\n}\n"


class FakeFonts:
    """load_cmap stand-in: paths are matched by file name."""

    def __init__(self, cmaps=None, broken=()):
        self.cmaps, self.broken, self.loaded = dict(cmaps or {}), set(broken), []

    def __call__(self, path):
        name = os.path.basename(path)
        self.loaded.append(path)
        if name in self.broken:
            raise ValueError("not a font")
        if name not in self.cmaps:
            raise FileNotFoundError(path)
        return self.cmaps[name]


def cps(*ranges):
    return {c for lo, hi in ranges for c in range(lo, hi + 1)}


def cmap_for(css_text):
    """A cmap per referenced file equal to its whole declared range (no leaks)."""
    out = {}
    faces, _ = cf.parse_font_faces(css_text)
    for _, decls in faces:
        d = {n: v for n, v, _ in decls}
        name = os.path.basename(cf.local_font_path(cf.parse_src(d["src"])[0], "."))
        out[name] = cps(*cf.parse_unicode_range(d["unicode-range"]))
    return out


def audit(*texts, fonts=None):
    sheets = [(f"s{i}.css", "", t) for i, t in enumerate(texts)]
    return cf.audit_stylesheets(sheets, fonts if fonts is not None else FakeFonts({"a.woff2": cps((0x41, 0x5A))}))


def problems(result):
    return result["syntax"] + result["missing"] + result["leaks"] + result["dupes"]


class UnicodeRangeTests(unittest.TestCase):
    def test_valid_forms(self):
        self.assertEqual(cf.parse_unicode_range("U+0"), [(0, 0)])
        self.assertEqual(cf.parse_unicode_range("u+4e00-9fff"), [(0x4E00, 0x9FFF)])
        self.assertEqual(cf.parse_unicode_range("U+4??"), [(0x400, 0x4FF)])
        self.assertEqual(cf.parse_unicode_range("U+10FFFF"), [(0x10FFFF, 0x10FFFF)])
        self.assertEqual(cf.parse_unicode_range(" U+41 ,\n U+20-7E "), [(0x20, 0x7E)])

    def test_gaps_and_order_are_kept(self):
        # U+AD is deliberately left out in the real Latin slice
        self.assertEqual(cf.parse_unicode_range("U+AE-FF, U+20-7E, U+A0-AC"),
                         [(0x20, 0x7E), (0xA0, 0xAC), (0xAE, 0xFF)])
        self.assertEqual(cf.parse_unicode_range("U+20-7E, U+7F"), [(0x20, 0x7F)])  # adjacent ranges merge

    def test_invalid_forms(self):
        for bad in ["", " ", "U+", "U+GG", "20-7E", "U+20,", "U+1234567", "U+7E-20", "U+110000",
                    "U+10FFFF-110000", "U+4?1", "U+4?-50", "U+20 U+30", "U+-20", "U+20-", "U+0-10FFFF0"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cf.parse_unicode_range(bad)

    def test_parse_range_compat(self):
        self.assertEqual(cf.parse_range("U+41-43, U+61"), {0x41, 0x42, 0x43, 0x61})


class DescriptorTests(unittest.TestCase):
    def test_src(self):
        self.assertEqual(cf.parse_src('url("a/b.woff2?v=3.2.9") format("woff2")'), ["a/b.woff2?v=3.2.9"])
        self.assertEqual(cf.parse_src("url('a.woff2') format('woff2')"), ["a.woff2"])
        self.assertEqual(cf.parse_src("local(Halden), url(a.woff2) format(woff2)"), ["a.woff2"])
        for bad in ["local(Halden)", 'url("")', "a.woff2", 'url("a.woff2") nonsense', 'format("woff2")']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cf.parse_src(bad)

    def test_local_path(self):
        self.assertEqual(cf.local_font_path("webfonts/a.woff2?v=3.2.9#x", "css"),
                         os.path.normpath("css/webfonts/a.woff2"))
        self.assertEqual(cf.local_font_path("a%20b.woff2", ""), "a b.woff2")
        for bad in ["https://cdn.example/a.woff2", "//cdn.example/a.woff2", "data:font/woff2;base64,AA",
                    "/webfonts/a.woff2", "?v=1"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cf.local_font_path(bad, "")

    def test_weight_family_style(self):
        self.assertEqual(cf.parse_weight("600"), 600)
        self.assertEqual(cf.parse_weight("normal"), 400)
        for bad in ["0", "1001", "400 600", "heavy", "", "400.5"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cf.parse_weight(bad)
        self.assertEqual(cf.parse_family('"Halden SC Dark"'), "Halden SC Dark")
        self.assertEqual(cf.parse_family("Halden   Display"), "Halden Display")
        for bad in ['""', '"A", "B"', "", '"Halden'] :
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cf.parse_family(bad)
        with self.assertRaises(ValueError):
            cf.parse_style("slanted")


class RealFragmentTests(unittest.TestCase):
    def test_real_latin_fragment(self):
        fonts = FakeFonts(cmap_for(REAL_LATIN))
        (r,) = cf.audit_stylesheets([("fonts.css", "", REAL_LATIN)], fonts)
        self.assertEqual(r["faces"], 2)  # "}@font-face" with no newline between blocks
        self.assertEqual(problems(r), [])
        self.assertEqual(sorted(os.path.basename(p) for p in fonts.loaded),
                         ["Halden-Regular.latin-ext.woff2", "Halden-Regular.latin.woff2"])  # query string dropped

    def test_real_fragments_with_holes(self):
        sc_medium = REAL_SC_REGULAR.replace("Regular", "Medium").replace("font-weight: 400", "font-weight: 500")
        sc_text = REAL_SC_REGULAR + sc_medium
        cmaps = {**cmap_for(REAL_LATIN), **cmap_for(sc_text)}
        # Fonts lack part of their declared range: a legal hole, not an error.
        cmaps = {k: {c for c in v if c % 3} for k, v in cmaps.items()}
        r1, r2 = cf.audit_stylesheets([("fonts.css", "", REAL_LATIN), ("fonts-sc.css", "", sc_text)], FakeFonts(cmaps))
        self.assertEqual((r1["faces"], r2["faces"]), (2, 2))
        self.assertEqual(problems(r1) + problems(r2), [])

    def test_real_fragment_leak_and_cross_sheet_duplicate(self):
        cmaps = cmap_for(REAL_SC_REGULAR)
        name = next(iter(cmaps))
        cmaps[name] = cmaps[name] | {0x4E00}  # U+4E00 is not in this slice's range
        again = REAL_SC_REGULAR.replace(".2.woff2", ".9.woff2")  # same face declared again in the other sheet
        cmaps.update({name.replace(".2.", ".9."): set()})
        r1, r2 = cf.audit_stylesheets([("fonts.css", "", REAL_SC_REGULAR), ("fonts-sc.css", "", again)], FakeFonts(cmaps))
        self.assertEqual(len(r1["leaks"]), 1)
        self.assertIn("U+4E00", r1["leaks"][0])
        n = sum(hi - lo + 1 for lo, hi in cf.parse_unicode_range(re.search(r"unicode-range:([^;]+);", REAL_SC_REGULAR).group(1)))
        self.assertEqual(r2["dupe_chars"], n)
        self.assertIn("fonts.css:1", r2["dupes"][0])


class StructureTests(unittest.TestCase):
    def assertOne(self, result, needle, kind="syntax"):
        self.assertTrue(any(needle in p for p in result[kind]), f"{needle!r} not in {problems(result)}")

    def test_clean_block(self):
        (r,) = audit(face())
        self.assertEqual((r["faces"], problems(r)), (1, []))

    def test_empty_and_comment_only_sheets_fail(self):
        for text in ["", "   \n", "/* @font-face { font-family: \"Halden\"; } */", ":root { color: red; }"]:
            with self.subTest(text=text):
                (r,) = audit(text)
                self.assertEqual(r["faces"], 0)
                self.assertOne(r, "no @font-face rules found")

    def test_missing_descriptor_does_not_borrow_from_next_block(self):
        for d, kw in [("font-family", "family"), ("src", "src"), ("font-weight", "weight"), ("unicode-range", "rng")]:
            with self.subTest(missing=d):
                (r,) = audit(face(**{kw: None}) + face(rng="U+80-FF"))
                self.assertEqual(r["faces"], 2)
                self.assertEqual(len(r["syntax"]), 1, r["syntax"])
                self.assertIn(f"without {d}", r["syntax"][0])
                self.assertIn("s0.css:1:", r["syntax"][0])

    def test_reordered_commented_and_mixed_syntax(self):
        text = """@charset "utf-8";
/* @font-face { font-family: "Ghost"; src: url("ghost.woff2"); font-weight: 400; unicode-range: U+0-10FFFF; } */
:root { --x: "}"; }
@FONT-FACE {
  unicode-range: u+41-5a; /* trailing } comment */
  font-display: swap;
  font-weight: normal;
  src: url(a.woff2?v=1) format(woff2);
  font-family: 'Halden'
}
@media (min-width: 1px) { .a { color: red } }
@font-face{font-style:normal;unicode-range:U+4??;font-family:"Halden";font-weight:500;src:url('a.woff2')}"""
        fonts = FakeFonts({"a.woff2": cps((0x41, 0x5A))})
        (r,) = audit(text, fonts=fonts)
        self.assertEqual(r["faces"], 2)
        # the second face maps A-Z although only U+400-4FF is declared
        self.assertEqual(r["syntax"] + r["missing"] + r["dupes"], [])
        self.assertEqual(len(r["leaks"]), 1)
        self.assertIn("s0.css:12", r["leaks"][0])
        self.assertNotIn("ghost.woff2", " ".join(fonts.loaded))

    def test_duplicate_descriptor(self):
        (r,) = audit(face(extra='font-weight: 500'))
        self.assertOne(r, "font-weight declared twice")

    def test_invalid_values_are_reported_with_line(self):
        for kw, val, needle in [("rng", "U+7E-20", "reversed"), ("rng", "U+20-110000", "past U+10FFFF"),
                                ("rng", "U+20,", "bad unicode-range item"), ("rng", '""', "bad unicode-range item"),
                                ("weight", "400 600", "unsupported font-weight"), ("family", '"A", "B"', "one name"),
                                ("src", "local(Halden)", "no url()"), ("src", 'url("https://x.test/a.woff2")', "not a file"),
                                ("style", "slanted", "font-style")]:
            with self.subTest(val=val):
                (r,) = audit("\n\n" + face(**{kw: val}))
                self.assertOne(r, needle)
                self.assertTrue(r["syntax"][0].startswith("s0.css:"), r["syntax"])
                self.assertEqual(r["missing"] + r["leaks"], [])  # nothing else is checked for a broken block

    def test_broken_structure(self):
        cases = [("@font-face { font-family: \"Halden\";", "unterminated block"),
                 (face() + "}", "unmatched '}'"),
                 (face() + "/* never closed", "unterminated comment"),
                 ("@font-face { font-family: \"Halden; }", "unterminated string"),
                 ("font-weight: 400;\n" + face(), "statement outside any rule"),
                 ("@font-face;\n" + face(), "statement outside any rule"),
                 (face() + "@font-face", "text after the last rule"),
                 (face().rstrip()[:-1] + "src: url(\"b.woff2\"\n}", "unclosed '('")]
        for text, needle in cases:
            with self.subTest(needle=needle):
                (r,) = audit(text)
                self.assertOne(r, needle)

    def test_block_level_problems(self):
        cases = [("@media screen { " + face() + "}", "nested inside another rule"),
                 ("@font-face foo " + face()[len("@font-face "):], "unexpected rule prelude"),
                 ("@font-face { font-family: \"Halden\"; .x { } }", "nested block"),
                 ("@font-face { font-family \"Halden\"; }", "not a declaration")]
        for text, needle in cases:
            with self.subTest(needle=needle):
                (r,) = audit(text + face(rng="U+41"))
                self.assertOne(r, needle)

    def test_files(self):
        (r,) = audit(face(src='url("missing.woff2?v=1")'))
        self.assertEqual(len(r["missing"]), 1)
        self.assertIn("missing file", r["missing"][0])
        self.assertNotIn("?v=1", r["missing"][0])
        (r,) = audit(face(src='url("bad.woff2")'), fonts=FakeFonts(broken={"bad.woff2"}))
        self.assertIn("cannot read", r["missing"][0])
        (r,) = audit(face(), fonts=FakeFonts({"a.woff2": None}))
        self.assertIn("no Unicode cmap", r["leaks"][0])

    def test_cmap_outside_range(self):
        fonts = FakeFonts({"a.woff2": cps((0x41, 0x5A), (0xAD, 0xAD))})
        (r,) = audit(face(rng="U+20-7E, U+A0-AC, U+AE-FF"), fonts=fonts)
        self.assertEqual(len(r["leaks"]), 1)
        self.assertIn("1 characters", r["leaks"][0])
        self.assertIn("U+00AD", r["leaks"][0])

    def test_duplicates(self):
        (r,) = audit(face(rng="U+20-7E") + face(rng="U+41-5A, U+100"))  # same sheet
        self.assertEqual(r["dupe_chars"], 26)
        r1, r2 = audit(face(rng="U+20-7E"), face(rng="u+7e-80"))  # across sheets
        self.assertEqual((r1["dupe_chars"], r2["dupe_chars"]), (0, 1))
        self.assertIn("s0.css:1", r2["dupes"][0])
        (r,) = audit(face(family='"Halden"') + face(family='"halden"'))  # family names match case-insensitively
        self.assertEqual(r["dupe_chars"], 0x7E - 0x20 + 1)

    def test_no_false_duplicates(self):
        text = (face() + face(weight="500") + face(style="italic") + face(family='"Halden Dark"')
                + face(rng="U+7F-9F") + face(rng="U+A0-AC, U+AE-FF"))
        (r,) = audit(text, fonts=FakeFonts({"a.woff2": set()}))
        self.assertEqual(problems(r), [])

    def test_url_relative_to_stylesheet(self):
        fonts = FakeFonts({"a.woff2": set()})
        cf.audit_stylesheets([("css/s.css", "css", face(src='url("../fonts/a.woff2")'))], fonts)
        self.assertEqual(fonts.loaded, [os.path.normpath("fonts/a.woff2")])


def build_font(path, codepoints):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    names = [f"u{c:04X}" for c in codepoints]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef"] + names)
    fb.setupCharacterMap(dict(zip(codepoints, names)))
    empty = TTGlyphPen(None).glyph()
    fb.setupGlyf({g: empty for g in [".notdef"] + names})
    fb.setupHorizontalMetrics({g: (500, 0) for g in [".notdef"] + names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Test", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(path)


class CheckCssTests(unittest.TestCase):
    """check_css end to end with real font files built by fontTools."""

    def run_check(self, sheets):
        before = len(cf.errors)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cf.check_css(sheets)
        new = cf.errors[before:]
        del cf.errors[before:]
        return new, out.getvalue()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        os.makedirs(os.path.join(self.dir, "webfonts"))
        build_font(os.path.join(self.dir, "webfonts", "latin.woff2"), [0x41, 0x42, 0x7A])
        build_font(os.path.join(self.dir, "webfonts", "sc.woff2"), [0x4E00, 0x4E01])

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text, bom=False):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8-sig" if bom else "utf-8") as fh:
            fh.write(text)
        return path

    def test_pass(self):
        a = self.write("fonts.css", face(src='url("webfonts/latin.woff2?v=3.2.9")', rng="U+20-7E"), bom=True)
        b = self.write("fonts-sc.css", face(family='"Halden SC"', src='url("webfonts/sc.woff2?v=3.2.9")', rng="U+4E00-9FFF"))
        errors, out = self.run_check([a, b])
        self.assertEqual(errors, [], out)
        self.assertIn("1 faces", out)

    def test_fail_cases(self):
        a = self.write("fonts.css", face(src='url("webfonts/latin.woff2")', rng="U+41-42")  # z leaks
                       + face(src='url("webfonts/gone.woff2")', rng="U+100"))
        b = self.write("fonts-sc.css", "/* emptied by mistake */\n")
        errors, out = self.run_check([a, b, os.path.join(self.dir, "nope.css")])
        self.assertEqual(len(errors), 3, out)
        self.assertIn("U+007A", out)
        self.assertIn("gone.woff2", out)
        self.assertIn("no @font-face rules found", out)
        self.assertIn("cannot read stylesheet", out)

    def test_detail_limit(self):
        text = "".join(face(src='url("webfonts/latin.woff2")', rng="U+41-7A") for _ in range(30))
        errors, out = self.run_check([self.write("fonts.css", text)])
        self.assertEqual(len(errors), 1)
        self.assertIn("more", out)

    def test_default_call_unchanged(self):
        import inspect
        self.assertTrue(all(p.default is not p.empty for p in inspect.signature(cf.check_css).parameters.values()))
        self.assertEqual(cf.SHEETS, ("fonts.css", "fonts-sc.css"))
        with open(cf.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("for step in (check_tnum, check_pairs, check_meta, check_css, check_outlines, check_typography, "
                      "check_fraction_four, check_one_point, check_display_spacing, check_stable_one):", src)


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "fonts.css")) and os.path.exists(os.path.join(ROOT, "fonts-sc.css")),
                     "repository stylesheets not present")
class RepositoryStylesheetTests(unittest.TestCase):
    """The real fonts.css / fonts-sc.css: structure, files and duplicates (cmaps are left to check_fonts.py)."""

    def test_repository_stylesheets(self):
        def exists_only(path):
            if not os.path.isfile(path):
                raise FileNotFoundError(path)
            return set()
        sheets = []
        for name in cf.SHEETS:
            with open(os.path.join(ROOT, name), encoding="utf-8-sig") as fh:
                sheets.append((name, ROOT, fh.read()))
        for r in cf.audit_stylesheets(sheets, exists_only):
            with self.subTest(sheet=r["sheet"]):
                self.assertGreater(r["faces"], 0)
                self.assertEqual(problems(r)[:10], [])


if __name__ == "__main__":
    unittest.main()
