#!/usr/bin/env python3
"""Tests for tools/check_shaping.py with small generated fonts.

Run from the repository root:  python3 -m unittest discover -s tools -p "test_check_shaping.py"
Shaping uses uharfbuzz when installed. Without it the tests fall back to a minimal ctypes binding to the
system libharfbuzz (test-only); with neither, the shaping tests are skipped and say so.
"""
import contextlib
import copy
import ctypes
import ctypes.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_shaping as cs  # noqa: E402

from fontTools.fontBuilder import FontBuilder  # noqa: E402
from fontTools.pens.ttGlyphPen import TTGlyphPen  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402

try:
    import brotli  # noqa: F401
    WOFF2 = True
except ImportError:
    WOFF2 = False


# ---------------------------------------------------------------------------
# Shaping backend for the tests
# ---------------------------------------------------------------------------
class _Feature(ctypes.Structure):
    _fields_ = [("tag", ctypes.c_uint32), ("value", ctypes.c_uint32), ("start", ctypes.c_uint), ("end", ctypes.c_uint)]


class _Info(ctypes.Structure):
    _fields_ = [("codepoint", ctypes.c_uint32), ("mask", ctypes.c_uint32), ("cluster", ctypes.c_uint32),
                ("var1", ctypes.c_uint32), ("var2", ctypes.c_uint32)]


class _Pos(ctypes.Structure):
    _fields_ = [("x_advance", ctypes.c_int32), ("y_advance", ctypes.c_int32), ("x_offset", ctypes.c_int32),
                ("y_offset", ctypes.c_int32), ("var", ctypes.c_uint32)]


class CtypesShaper:
    """Same interface as check_shaping.HarfBuzzShaper, on the system libharfbuzz. Test use only."""

    def __init__(self, path):
        hb = self.hb = ctypes.CDLL(path)
        P, U, I, S = ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_char_p
        sig = {"hb_blob_create": (P, [S, U, I, P, P]), "hb_face_create": (P, [P, U]), "hb_face_get_upem": (U, [P]),
               "hb_font_create": (P, [P]), "hb_font_set_scale": (None, [P, I, I]), "hb_buffer_create": (P, []),
               "hb_buffer_add_utf32": (None, [P, ctypes.POINTER(ctypes.c_uint32), I, U, I]),
               "hb_buffer_set_direction": (None, [P, I]), "hb_script_from_string": (ctypes.c_uint32, [S, I]),
               "hb_buffer_set_script": (None, [P, ctypes.c_uint32]), "hb_language_from_string": (P, [S, I]),
               "hb_buffer_set_language": (None, [P, P]), "hb_feature_from_string": (I, [S, I, ctypes.POINTER(_Feature)]),
               "hb_shape": (None, [P, P, ctypes.POINTER(_Feature), U]),
               "hb_buffer_get_glyph_infos": (ctypes.POINTER(_Info), [P, ctypes.POINTER(U)]),
               "hb_buffer_get_glyph_positions": (ctypes.POINTER(_Pos), [P, ctypes.POINTER(U)]),
               "hb_buffer_destroy": (None, [P]), "hb_blob_destroy": (None, [P]), "hb_face_destroy": (None, [P]),
               "hb_font_destroy": (None, [P]), "hb_version_string": (S, [])}
        for name, (res, args) in sig.items():
            fn = getattr(hb, name)
            fn.restype, fn.argtypes = res, args
        self.version = hb.hb_version_string().decode()
        self._fonts = []

    def load(self, data):
        hb = self.hb
        blob = hb.hb_blob_create(data, len(data), 0, None, None)  # mode 0: HarfBuzz copies the data
        face = hb.hb_face_create(blob, 0)
        font = hb.hb_font_create(face)
        upem = hb.hb_face_get_upem(face)
        hb.hb_font_set_scale(font, upem, upem)
        hb.hb_face_destroy(face)
        hb.hb_blob_destroy(blob)
        self._fonts.append(font)
        return font

    def shape(self, font, text, features):
        hb = self.hb
        buf = hb.hb_buffer_create()
        cps = (ctypes.c_uint32 * len(text))(*[ord(c) for c in text])
        hb.hb_buffer_add_utf32(buf, cps, len(text), 0, len(text))
        hb.hb_buffer_set_direction(buf, 4)  # LTR
        hb.hb_buffer_set_script(buf, hb.hb_script_from_string(b"Latn", -1))
        hb.hb_buffer_set_language(buf, hb.hb_language_from_string(b"en", -1))
        feats = (_Feature * max(1, len(features)))()
        for i, (tag, on) in enumerate(sorted(features.items())):
            hb.hb_feature_from_string(f"{tag}={int(on)}".encode(), -1, ctypes.byref(feats[i]))
        hb.hb_shape(font, buf, feats, len(features))
        n = ctypes.c_uint()
        infos = hb.hb_buffer_get_glyph_infos(buf, ctypes.byref(n))
        poss = hb.hb_buffer_get_glyph_positions(buf, ctypes.byref(n))
        out = [(infos[i].codepoint, infos[i].cluster, poss[i].x_advance, poss[i].y_advance, poss[i].x_offset,
                poss[i].y_offset) for i in range(n.value)]
        hb.hb_buffer_destroy(buf)
        return out


def make_shaper():
    try:
        return cs.HarfBuzzShaper()
    except ImportError:
        pass
    path = ctypes.util.find_library("harfbuzz")
    return CtypesShaper(path) if path else None


SHAPER = make_shaper()
BACKEND = (None if SHAPER is None else
           "uharfbuzz" if isinstance(SHAPER, cs.HarfBuzzShaper) else f"system libharfbuzz {SHAPER.version} via ctypes")
needs_shaper = unittest.skipIf(SHAPER is None, "neither uharfbuzz nor a system libharfbuzz is available")


# ---------------------------------------------------------------------------
# Synthetic fonts: cmap + hmtx + GSUB (liga, tnum, pnum, contextual calt) + GPOS kern
# ---------------------------------------------------------------------------
DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
CHARS = {0x20: "space", 0x25: "percent", 0x2C: "comma", 0x2D: "hyphen", 0x2E: "period", 0x2F: "slash",
         0x3A: "colon", 0xB0: "degree", 0x2013: "endash"}
CHARS.update({0x30 + i: d for i, d in enumerate(DIGITS)})
CHARS.update({cp: chr(cp) for cp in list(range(0x41, 0x5B)) + list(range(0x61, 0x7B))})
EXTRA = ["one.tf", "f_f", "f_i", "colon.case"]
ADVANCE = {"space": 250, "period": 200, "colon": 200, "colon.case": 200, "comma": 200, "one": 400,
           "one.tf": 560, "f_f": 600, "f_i": 560, "i": 240, "l": 240, "I": 260}


def base_advance(g):
    return ADVANCE.get(g, 560 if g in DIGITS else 520)


def build_font(path, version="Version 3.2.9", upem=1000, rename=None, reverse_order=False, kern=None,
               drop=(), woff2=None):
    """Write a valid font. rename maps base glyph names to the names used in this file."""
    s = upem / 1000
    rename = rename or (lambda g: g)
    base = [".notdef"] + sorted(set(CHARS.values())) + EXTRA
    order = [".notdef"] + (base[1:][::-1] if reverse_order else base[1:])
    names = [rename(g) for g in order]
    fb = FontBuilder(upem, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({cp: rename(g) for cp, g in CHARS.items()})
    glyphs, metrics = {}, {}
    for idx, g in enumerate(base):
        adv = base_advance(g)
        pen = TTGlyphPen(None)
        x0 = 40 + (idx % 7) * 6 + (60 if g == "one.tf" else 0)  # one.tf: the 1 shifted in a wider cell
        if g != "space":
            x1 = x0 + max(40, min(adv, 400) - 100)
            top = 480 + idx * 3
            for x, y in ((x0, 0), (x0, top), (x1, top), (x1, 0)):
                (pen.moveTo if (x, y) == (x0, 0) else pen.lineTo)((round(x * s), round(y * s)))
            pen.closePath()
        glyphs[rename(g)] = pen.glyph()
        metrics[rename(g)] = (round(adv * s), round((x0 if g != "space" else 0) * s))
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=round(800 * s), descent=-round(200 * s))
    fb.setupNameTable({"familyName": "Halden Test", "styleName": "Regular", "version": version})
    fb.setupOS2()
    fb.setupPost()
    kern = {("T", "o"): -80, ("A", "V"): -60, ("one", "period"): -40, ("W", "a"): -50, **(kern or {})}
    r = rename
    fea = f"""
languagesystem DFLT dflt;
languagesystem latn dflt;
feature liga {{ sub {r('f')} {r('f')} by {r('f_f')}; sub {r('f')} {r('i')} by {r('f_i')}; }} liga;
feature tnum {{ sub {r('one')} by {r('one.tf')}; }} tnum;
feature pnum {{ sub {r('one.tf')} by {r('one')}; }} pnum;
feature calt {{ sub [{' '.join(r(d) for d in DIGITS)}] {r('colon')}' [{' '.join(r(d) for d in DIGITS)}] by {r('colon.case')}; }} calt;
feature kern {{ {' '.join(f'pos {r(x)} {r(y)} {round(v * s)};' for (x, y), v in sorted(kern.items()))} }} kern;
"""
    fb.addOpenTypeFeatures(fea)
    for tag in drop:
        del fb.font[tag]
    save(fb.font, path, woff2)


def save(font, path, woff2=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if woff2 is None:
        woff2 = path.endswith(".woff2")
    font.flavor = "woff2" if (woff2 and WOFF2) else None
    font.save(path)


def load(path):
    with open(path, "rb") as fh:
        return TTFont(io.BytesIO(fh.read()))


def convert(src, dst, drop=(), upem=None):
    """Turn a TTF into its WOFF2, optionally losing tables or changing units per em."""
    with open(src, "rb") as fh:
        f = TTFont(io.BytesIO(fh.read()))
    if upem:
        from fontTools.ttLib.scaleUpem import scale_upem
        scale_upem(f, upem)
    for tag in drop:
        del f[tag]
    save(f, dst, True)


class ShapingCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.mkdtemp(prefix="halden-shape-")
        for w in cs.WEIGHTS:
            ttf = os.path.join(cls.template, f"ttf/Halden-{w}.ttf")
            build_font(ttf)
            convert(ttf, os.path.join(cls.template, f"webfonts/Halden-{w}.woff2"))
        # Display has no desktop TTF by design
        build_font(os.path.join(cls.template, "webfonts/HaldenDisplay-Regular.woff2"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.template)

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="halden-shape-case-")
        shutil.copytree(self.template, self.root, dirs_exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def p(self, rel):
        return os.path.join(self.root, rel)

    def audit(self, examples=5):
        return cs.audit(self.root, SHAPER, examples)

    def cats(self, result):
        return sorted({p["category"] for p in result["problems"]})

    def group(self, result, category, subject_part=""):
        hits = [p for p in result["problems"] if p["category"] == category and subject_part in p["subject"]]
        self.assertTrue(hits, f"no {category} {subject_part!r}: {json.dumps(result['problems'], indent=1)}")
        return hits[0]

    def all_examples(self, result, category):
        """Every failing (text, feature set) for a category, from an audit with unlimited examples."""
        return [e for p in result["problems"] if p["category"] == category for e in p["examples"]]


@needs_shaper
class ConversionTests(ShapingCase):
    def test_clean_conversion_passes(self):
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))
        self.assertEqual(len(result["pairs"]), 3)
        self.assertEqual(result["skipped"], [])
        self.assertTrue(any("web only, no desktop TTF to compare: HaldenDisplay" in n for n in result["notes"]))
        # texts with characters the test fonts lack are skipped, never failed
        self.assertTrue(any("6 of 49 texts skipped" in n and "U+00C5" in n for n in result["notes"]), result["notes"])
        self.assertEqual(cs.exit_code(result), 0)

    def test_glyph_ids_and_names_are_not_assumed(self):
        for w in cs.WEIGHTS:
            build_font(self.p(f"webfonts/Halden-{w}.woff2"), rename=lambda g: "g_" + g.replace(".", "_").replace("_", "x"),
                       reverse_order=True)
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))

    def test_units_per_em_is_normalized(self):
        convert(self.p("ttf/Halden-Medium.ttf"), self.p("webfonts/Halden-Medium.woff2"), upem=2048)
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))
        self.assertTrue(any("1000 / 2048" in p for p in result["pairs"]))

    def test_shaper_sees_the_features(self):
        a = cs.FontFile(self.root, "ttf/Halden-Regular.ttf", SHAPER)
        names = lambda text, f: [a.order[g[0]] for g in SHAPER.shape(a.handle, text, f)]
        self.assertEqual(names("1", {"tnum": True}), ["one.tf"])
        self.assertEqual(names("office", {}), ["o", "f_f", "i", "c", "e"])
        self.assertEqual(names("1:1", {}), ["one", "colon.case", "one"])
        To = SHAPER.shape(a.handle, "To", {})
        self.assertEqual(To[0][2], base_advance("T") - 80)
        self.assertEqual(SHAPER.shape(a.handle, "To", {"kern": False})[0][2], base_advance("T"))


@needs_shaper
class RegressionTests(ShapingCase):
    def test_gpos_lost(self):
        convert(self.p("ttf/Halden-Regular.ttf"), self.p("webfonts/Halden-Regular.woff2"), drop=["GPOS"])
        result = self.audit(examples=1000)
        self.assertEqual(self.cats(result), ["position"])
        g = self.group(result, "position", "Halden-Regular")
        examples = self.all_examples(result, "position")
        self.assertTrue(any("'Tolerance' [default]" in e for e in examples))
        self.assertFalse(any("kern off]" in e for e in examples), "kern off must not differ when only GPOS kern is lost")
        self.assertIn("ttf/Halden-Regular.ttf vs webfonts/Halden-Regular.woff2", g["subject"])
        self.assertEqual(cs.exit_code(result), 1)

    def test_gsub_lost(self):
        convert(self.p("ttf/Halden-SemiBold.ttf"), self.p("webfonts/Halden-SemiBold.woff2"), drop=["GSUB"])
        result = self.audit(examples=1000)
        self.assertIn("mapping", self.cats(result))
        self.assertNotIn("position", self.cats(result))  # kerning survived
        examples = self.all_examples(result, "mapping")
        self.assertTrue(any("'office affix' [default]: 10 glyphs" in e for e in examples))  # ligatures gone
        self.assertTrue(any("[tnum]" in e and "one.tf [unencoded" in e and "one [U+0031" in e for e in examples))
        self.assertTrue(any("'14:51' [default]" in e and "colon.case" in e for e in examples))  # contextual calt
        counts = self.group(result, "mapping", "SemiBold")
        self.assertTrue(any(p["relation"] == "glyph count differs" for p in result["problems"]))
        self.assertGreater(counts["count"], 0)

    def test_changed_kern_value(self):
        build_font(self.p("webfonts/Halden-Medium.woff2"), kern={("A", "V"): -70})
        result = self.audit(examples=1000)
        self.assertEqual(self.cats(result), ["position"])
        examples = self.all_examples(result, "position")
        self.assertTrue(examples)
        self.assertTrue(all(e.startswith("'AVATAR' [") and "kern off" not in e for e in examples), examples)

    def test_static_advance_change_is_left_to_other_checks(self):
        # same GPOS and GSUB, but a different hmtx advance for 'x' (encoded, in a range check_font_pairs.py covers)
        f = load(self.p("ttf/Halden-Regular.ttf"))
        adv, lsb = f["hmtx"]["x"]
        f["hmtx"]["x"] = (adv + 30, lsb)
        save(f, self.p("webfonts/Halden-Regular.woff2"), True)
        self.assertEqual(self.audit()["problems"], [])

    def test_unencoded_alternate_with_other_advance(self):
        f = load(self.p("ttf/Halden-Regular.ttf"))
        adv, lsb = f["hmtx"]["one.tf"]
        f["hmtx"]["one.tf"] = (adv + 30, lsb)
        save(f, self.p("webfonts/Halden-Regular.woff2"), True)
        result = self.audit(examples=1000)
        self.assertEqual(self.cats(result), ["mapping"])
        self.assertTrue(all("[tnum" in e for e in self.all_examples(result, "mapping")))

    def test_output_is_capped(self):
        convert(self.p("ttf/Halden-Regular.ttf"), self.p("webfonts/Halden-Regular.woff2"), drop=["GPOS"])
        result = self.audit(examples=2)
        g = self.group(result, "position")
        self.assertEqual(len(g["examples"]), 2)
        self.assertGreater(g["count"], 2)
        self.assertIn("more)", cs.format_text(result))


@needs_shaper
class LayoutTests(ShapingCase):
    def test_missing_woff2_partner(self):
        os.remove(self.p("webfonts/Halden-Medium.woff2"))
        result = self.audit()
        self.assertEqual(self.cats(result), ["missing-partner"])
        self.assertEqual(self.group(result, "missing-partner")["examples"], ["webfonts/Halden-Medium.woff2"])
        self.assertEqual(len(result["pairs"]), 2)

    def test_missing_ttf(self):
        os.remove(self.p("ttf/Halden-SemiBold.ttf"))
        result = self.audit()
        self.assertEqual(self.group(result, "missing-partner", "Halden desktop")["examples"], ["ttf/Halden-SemiBold.ttf"])

    def test_partial_dark_desktop(self):
        build_font(self.p("ttf/HaldenDark-Regular.ttf"))
        result = self.audit()
        self.assertEqual(self.group(result, "missing-partner", "HaldenDark desktop")["count"], 2)
        self.group(result, "missing-partner", "ttf/HaldenDark-Regular.ttf")  # and it has no WOFF2

    def test_empty_directory(self):
        empty = tempfile.mkdtemp()
        try:
            result = cs.audit(empty, SHAPER)
        finally:
            os.rmdir(empty)
        self.assertEqual(self.cats(result), ["missing-partner", "no-comparison"])
        self.assertEqual(result["pairs"], [])
        self.assertEqual(cs.exit_code(result), 1)

    def test_different_versions_are_skipped(self):
        build_font(self.p("webfonts/Halden-Regular.woff2"), version="Version 3.3.0", drop=["GPOS"])
        result = self.audit()
        self.assertEqual(result["problems"], [])  # the GPOS loss is not compared across versions
        self.assertEqual(len(result["skipped"]), 1)
        self.assertIn("different design versions", result["skipped"][0])
        self.assertEqual(cs.exit_code(result), 0)
        self.assertEqual(cs.exit_code(result, strict=True), 1)

    def test_all_pairs_skipped_is_not_green(self):
        for w in cs.WEIGHTS:
            build_font(self.p(f"webfonts/Halden-{w}.woff2"), version="Version 9")
        result = self.audit()
        self.assertEqual(self.cats(result), ["no-comparison"])

    def test_unreadable(self):
        with open(self.p("webfonts/Halden-Regular.woff2"), "wb") as fh:
            fh.write(b"wOF2 not really")
        result = self.audit()
        self.assertEqual(self.cats(result), ["unreadable"])
        self.assertEqual(len(result["pairs"]), 2)


class CliTests(ShapingCase):
    SCRIPT = os.path.join(HERE, "check_shaping.py")
    RUNNER = ("import sys; sys.path.insert(0, {here!r}); import check_shaping as c, test_check_shaping as t; "
              "sys.exit(c.main(sys.argv[1:], shaper=t.SHAPER))")

    def run_cli(self, *args, runner=None):
        code = runner or self.RUNNER.format(here=HERE)
        return subprocess.run([sys.executable, "-B", "-c", code, *args], capture_output=True, text=True, timeout=300)

    @needs_shaper
    def test_exit_codes_and_determinism(self):
        ok = self.run_cli("--root", self.root)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("3 pair(s) compared, 0 problem group(s), 0 skipped", ok.stdout)
        convert(self.p("ttf/Halden-Regular.ttf"), self.p("webfonts/Halden-Regular.woff2"), drop=["GSUB"])
        os.remove(self.p("webfonts/Halden-Medium.woff2"))
        first, second = self.run_cli("--root", self.root), self.run_cli("--root", self.root)
        self.assertEqual(first.returncode, 1)
        self.assertEqual(first.stdout, second.stdout)
        j1, j2 = self.run_cli("--root", self.root, "--json"), self.run_cli("--root", self.root, "--json")
        self.assertEqual(j1.stdout, j2.stdout)
        self.assertEqual({p["category"] for p in json.loads(j1.stdout)["problems"]}, {"missing-partner", "mapping"})

    @needs_shaper
    def test_strict_and_empty(self):
        build_font(self.p("webfonts/Halden-Medium.woff2"), version="Version 0.1")
        self.assertEqual(self.run_cli("--root", self.root).returncode, 0)
        self.assertEqual(self.run_cli("--root", self.root, "--strict").returncode, 1)
        empty = tempfile.mkdtemp()
        try:
            self.assertEqual(self.run_cli("--root", empty).returncode, 1)
        finally:
            os.rmdir(empty)

    def test_bad_arguments_and_missing_uharfbuzz(self):
        self.assertEqual(self.run_cli("--root", self.p("nope")).returncode, 2)
        self.assertEqual(self.run_cli("--root", self.root, "--examples", "0").returncode, 2)
        no_hb = ("import sys; sys.modules['uharfbuzz'] = None; sys.path.insert(0, {here!r}); import check_shaping as c; "
                 "sys.exit(c.main(sys.argv[1:]))").format(here=HERE)
        r = self.run_cli("--root", self.root, runner=no_hb)
        self.assertEqual(r.returncode, 2)
        self.assertIn("uharfbuzz is not installed", r.stderr)


if __name__ == "__main__":
    print(f"shaping backend: {BACKEND or 'none (shaping tests skipped)'}", file=sys.stderr)
    unittest.main()
