#!/usr/bin/env python3
"""Tests for tools/check_font_pairs.py with small generated fonts.

Run from the repository root:  python3 -m unittest discover -s tools -p "test_check_font_pairs.py"
Uses only the standard library and fontTools. With brotli installed (fonttools[woff]) the .woff2
fixtures are real WOFF2; without it they are plain sfnt files, which fontTools opens the same way.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_font_pairs as cfp  # noqa: E402

from fontTools.fontBuilder import FontBuilder  # noqa: E402
from fontTools.pens.ttGlyphPen import TTGlyphPen  # noqa: E402

try:
    import brotli  # noqa: F401
    WOFF2 = True
except ImportError:
    WOFF2 = False

WEIGHT_CLASS = {"Regular": 400, "Medium": 500, "SemiBold": 600}
WEIGHT_STEP = {"Regular": 0, "Medium": 10, "SemiBold": 20}  # advances grow with weight, by design
FAMILY_NAMES = {"Halden": "Halden", "HaldenDisplay": "Halden Display", "HaldenDark": "Halden Dark",
                "HaldenDisplayDark": "Halden Display Dark", "HaldenSC": "Halden SC", "HaldenSCDark": "Halden SC Dark"}

# Latin web fonts use 2000 units per em; desktop and Chinese fonts use 1000, so scaling is always exercised.
LATIN = {0x30: 600, 0x41: 600, 0x42: 620, 0x61: 500, 0xE9: 500, 0xB7: 280, 0x2014: 900, 0x2026: 800,
         0x201C: 400, 0x101: 500, 0x416: 650}           # ā (Latin Extended) and Ж (Cyrillic) are web-only
SC = {0x4E00: 1000, 0x4E01: 1000, 0x3001: 1000, 0x201C: 1000}  # “ takes its Chinese form in Halden SC
DESKTOP_EXTRA = {0x4E02: 1000}                           # Han extension from Source Han Sans


def gname(cp):
    return f"uni{cp:04X}"


def latin_spec(fam, w):
    step = WEIGHT_STEP[w]
    return {"upem": 2000, "chars": {cp: (gname(cp), (adv + step) * 2) for cp, adv in LATIN.items()},
            "weight": WEIGHT_CLASS[w], "family": FAMILY_NAMES[fam], "style": w, "ps": f"{fam}-{w}"}


def sc_spec(fam, w, cps=None):
    chars = {cp: (gname(cp), adv) for cp, adv in SC.items() if cps is None or cp in cps}
    return {"upem": 1000, "chars": chars, "weight": WEIGHT_CLASS[w], "family": FAMILY_NAMES[fam], "style": w,
            "ps": f"{fam}-{w}"}


def desktop_spec(fam, w):
    step = WEIGHT_STEP[w]
    chars = {cp: (gname(cp), adv) for cp, adv in {**SC, **DESKTOP_EXTRA}.items()}
    chars.update({cp: (gname(cp), adv + step) for cp, adv in LATIN.items() if cp not in (0x101, 0x416)})
    return {"upem": 1000, "chars": chars, "weight": WEIGHT_CLASS[w], "family": cfp.DESKTOP_NAMES[fam],
            "style": w, "ps": f"{fam}-{w}"}


def release_specs(dark_desktop=False):
    specs = {}
    for w in WEIGHT_CLASS:
        for fam in ("Halden",) + (("HaldenDark",) if dark_desktop else ()):
            specs[f"ttf/{fam}-{w}.ttf"] = desktop_spec(fam, w)
        for fam in cfp.LATIN_WEB:
            s = latin_spec(fam, w)
            specs[f"webfonts/{fam}-{w}.woff2"] = s
            for part, keep in (("latin", lambda cp: cp < 0x100 or 0x2000 <= cp <= 0x206F),
                               ("latin-ext", lambda cp: not (cp < 0x100 or 0x2000 <= cp <= 0x206F))):
                specs[f"webfonts/latin/{fam}-{w}.{part}.woff2"] = dict(s, chars={cp: v for cp, v in s["chars"].items() if keep(cp)})
        for fam in cfp.SC_WEB:
            specs[f"webfonts/sc/{fam}-{w}.0.woff2"] = sc_spec(fam, w, {0x4E00, 0x3001, 0x201C})
            specs[f"webfonts/sc/{fam}-{w}.1.woff2"] = sc_spec(fam, w, {0x4E01})
    return specs


def build(path, spec):
    """Write a small valid TrueType font (WOFF2 when the name says so and brotli is present)."""
    chars = spec["chars"]
    glyph_adv = {".notdef": spec["upem"] // 2}
    for cp, (g, adv) in sorted(chars.items()):
        glyph_adv.setdefault(g, adv)
    for g in spec.get("extra_glyphs", ()):
        glyph_adv.setdefault(g, 100)
    order = [".notdef"] + sorted(g for g in glyph_adv if g != ".notdef")
    fb = FontBuilder(spec["upem"], isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({cp: g for cp, (g, _) in chars.items()})
    pen = TTGlyphPen(None)
    pen.moveTo((50, 0)); pen.lineTo((50, 500)); pen.lineTo((250, 500)); pen.closePath()
    box = pen.glyph()
    fb.setupGlyf({g: copy.deepcopy(box) for g in order})
    fb.setupHorizontalMetrics({g: (glyph_adv[g], 50) for g in order})
    fb.setupHorizontalHeader(ascent=int(spec["upem"] * 0.8), descent=-int(spec["upem"] * 0.2))
    names = {"familyName": spec["family"], "styleName": "Regular", "typographicFamily": spec["family"],
             "typographicSubfamily": spec["style"], "fullName": f"{spec['family']} {spec['style']}",
             "psName": spec["ps"], "uniqueFontIdentifier": spec["ps"]}
    names.update(spec.get("names", {}))
    fb.setupNameTable({k: v for k, v in names.items() if v is not None})
    fb.setupOS2(usWeightClass=spec["weight"])
    fb.setupPost()
    if WOFF2 and path.endswith(".woff2"):
        fb.font.flavor = "woff2"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fb.save(path)


class ReleaseCase(unittest.TestCase):
    """Each test gets a fresh copy of a complete, consistent release."""

    @classmethod
    def setUpClass(cls):
        cls.template = tempfile.mkdtemp(prefix="halden-release-")
        cls.specs = release_specs()
        for rel, spec in cls.specs.items():
            build(os.path.join(cls.template, rel), spec)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.template)

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="halden-case-")
        shutil.copytree(self.template, self.root, dirs_exist_ok=True)
        self.current = copy.deepcopy(self.specs)  # specs as written in this test, so faults can stack

    def tearDown(self):
        shutil.rmtree(self.root)

    # helpers
    def rewrite(self, rel, **changes):
        base = changes.pop("base", None)
        spec = copy.deepcopy(self.current.get(rel) or base)
        spec.update(changes)
        self.current[rel] = spec
        build(os.path.join(self.root, rel), spec)

    def set_chars(self, rel, add=None, drop=()):
        chars = dict(copy.deepcopy(self.current[rel])["chars"])
        for cp in drop:
            chars.pop(cp)
        chars.update(add or {})
        self.rewrite(rel, chars=chars)

    def remove(self, rel):
        os.remove(os.path.join(self.root, rel))

    def audit(self):
        return cfp.audit(self.root)

    def groups(self, result, category):
        return [p for p in result["problems"] if p["category"] == category]

    def find(self, result, category, subject, relation_part=""):
        hits = [p for p in self.groups(result, category) if p["subject"] == subject and relation_part in p["relation"]]
        self.assertTrue(hits, f"no {category} for {subject} ({relation_part}) in {json.dumps(result['problems'], indent=1)}")
        return hits[0]

    def assertOnly(self, result, *categories):
        self.assertEqual(sorted({p["category"] for p in result["problems"]}), sorted(categories),
                         json.dumps(result["problems"], indent=1))


class CleanReleaseTests(ReleaseCase):
    def test_clean_release_passes(self):
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))
        self.assertEqual(result["fonts"], len(self.specs))
        self.assertTrue(any("HaldenSC characters per weight: Regular 4" in n for n in result["notes"]))
        self.assertTrue(any("ttf/HaldenDark-*.ttf not in this tree" in n for n in result["notes"]))

    def test_intended_differences_are_not_errors(self):
        # Text and Display differ in coverage (same glyph count): not compared
        for fam in ("HaldenDisplay", "HaldenDisplayDark"):
            for w in WEIGHT_CLASS:
                for rel in (f"webfonts/{fam}-{w}.woff2", f"webfonts/latin/{fam}-{w}.latin-ext.woff2"):
                    self.set_chars(rel, add={0x417: (gname(0x416), 1300)})
        # desktop has more Han than the web fonts, and lacks web-only Cyrillic / Latin Extended (already)
        for w in WEIGHT_CLASS:
            self.set_chars(f"ttf/Halden-{w}.ttf", add={0x4E03: ("uni4E03", 1000)})
        # Latin web day/night advance difference on the same glyph is check_fonts.py's job (check_pairs)
        self.set_chars("webfonts/HaldenDark-Regular.woff2", add={0x41: (gname(0x41), 1210)})
        self.set_chars("webfonts/latin/HaldenDark-Regular.latin.woff2", add={0x41: (gname(0x41), 1210)})
        # the · … — advances are compared by check_typography already
        self.set_chars("ttf/Halden-Regular.ttf", add={0x2026: (gname(0x2026), 1000)})
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))


class MissingFileTests(ReleaseCase):
    def test_empty_directory_is_not_green(self):
        empty = tempfile.mkdtemp()
        try:
            result = cfp.audit(empty)
        finally:
            os.rmdir(empty)
        self.assertEqual(result["fonts"], 0)
        missing = self.groups(result, "missing-partner")
        self.assertEqual(sum(p["count"] for p in missing), 3 + 12 + 12 + 6)

    def test_one_missing_unsliced_font(self):
        self.remove("webfonts/HaldenDark-Medium.woff2")
        result = self.audit()
        self.assertOnly(result, "missing-partner")
        p = self.find(result, "missing-partner", "HaldenDark unsliced web")
        self.assertEqual(p["examples"], ["webfonts/HaldenDark-Medium.woff2"])

    def test_missing_slices(self):
        for part in ("latin", "latin-ext"):
            self.remove(f"webfonts/latin/HaldenDisplay-SemiBold.{part}.woff2")
        self.remove("webfonts/sc/HaldenSCDark-Regular.0.woff2")
        self.remove("webfonts/sc/HaldenSCDark-Regular.1.woff2")
        result = self.audit()
        self.assertOnly(result, "missing-partner")
        self.find(result, "missing-partner", "HaldenDisplay Latin slices")
        self.find(result, "missing-partner", "HaldenSCDark Chinese slices")

    def test_partial_optional_groups(self):
        self.rewrite("ttf/HaldenDark-Regular.ttf", base=desktop_spec("HaldenDark", "Regular"))
        self.rewrite("webfonts/HaldenSC-Medium.woff2", base=sc_spec("HaldenSC", "Medium"))
        result = self.audit()
        p = self.find(result, "missing-partner", "HaldenDark desktop")
        self.assertEqual(p["examples"], ["ttf/HaldenDark-Medium.ttf", "ttf/HaldenDark-SemiBold.ttf"])
        self.assertEqual(self.find(result, "missing-partner", "HaldenSCDark unsliced web")["count"], 3)
        self.assertEqual(self.find(result, "missing-partner", "HaldenSC unsliced web")["count"], 2)

    def test_complete_optional_groups_pass(self):
        for w in WEIGHT_CLASS:
            self.rewrite(f"ttf/HaldenDark-{w}.ttf", base=desktop_spec("HaldenDark", w))
            for fam in cfp.SC_WEB:
                self.rewrite(f"webfonts/{fam}-{w}.woff2", base=sc_spec(fam, w))
        result = self.audit()
        self.assertEqual(result["problems"], [], json.dumps(result["problems"], indent=1))
        self.assertFalse(any("not in this tree" in n or "union of its slices" in n for n in result["notes"]))

    def test_unreadable_file(self):
        with open(os.path.join(self.root, "webfonts/HaldenSC-Regular.woff2"), "wb") as fh:
            fh.write(b"wOF2 definitely not a font")
        with open(os.path.join(self.root, "ttf/Halden-Medium.ttf"), "wb") as fh:
            fh.write(b"")
        result = self.audit()
        self.find(result, "unreadable", "webfonts/HaldenSC-Regular.woff2")
        self.find(result, "unreadable", "ttf/Halden-Medium.ttf")
        # the broken unsliced SC file also makes its group incomplete
        self.find(result, "missing-partner", "HaldenSC unsliced web")

    def test_unrecognized_file_is_a_note(self):
        build(os.path.join(self.root, "webfonts/Specimen.woff2"), sc_spec("HaldenSC", "Regular"))
        result = self.audit()
        self.assertEqual(result["problems"], [])
        self.assertIn("not checked (name not in the release layout): webfonts/Specimen.woff2", result["notes"])


class CoverageTests(ReleaseCase):
    def test_weight_lacks_a_character(self):
        rel = "webfonts/Halden-Medium.woff2"
        self.set_chars(rel, drop=[0xE9])
        self.set_chars("webfonts/latin/Halden-Medium.latin.woff2", drop=[0xE9])
        result = self.audit()
        self.assertOnly(result, "missing-chars", "glyph-count")  # its glyph went with it
        p = self.find(result, "missing-chars", rel, "(weights)")
        self.assertEqual(p["examples"], ["U+00E9 é"])
        self.find(result, "missing-chars", rel, "(day/night)")  # HaldenDark-Medium still has it

    def test_night_lacks_and_gains_characters(self):
        self.set_chars("webfonts/sc/HaldenSCDark-SemiBold.1.woff2", drop=[0x4E01], add={0x4E09: ("uni4E09", 1000)})
        result = self.audit()
        lab = "webfonts/sc/HaldenSCDark-SemiBold.*.woff2"
        self.assertEqual(self.find(result, "missing-chars", lab, "HaldenSC-SemiBold.*.woff2 (day/night)")["examples"], ["U+4E01 丁"])
        self.assertEqual(self.find(result, "missing-chars", "webfonts/sc/HaldenSC-SemiBold.*.woff2", "(day/night)")["examples"],
                         ["U+4E09 三"])

    def test_desktop_lacks_required_characters(self):
        self.set_chars("ttf/Halden-SemiBold.ttf", drop=[0x4E00, 0x42])
        result = self.audit()
        self.assertOnly(result, "missing-chars")
        self.assertEqual(self.find(result, "missing-chars", "ttf/Halden-SemiBold.ttf", "HaldenSC")["examples"], ["U+4E00 一"])
        self.assertEqual(self.find(result, "missing-chars", "ttf/Halden-SemiBold.ttf", "webfonts/Halden-SemiBold.woff2")["examples"], ["U+0042 B"])

    def test_slices_and_unsliced_disagree(self):
        self.rewrite("webfonts/HaldenSC-Regular.woff2", base=sc_spec("HaldenSC", "Regular"))
        for fam, w in (("HaldenSC", "Medium"), ("HaldenSC", "SemiBold")) + tuple(("HaldenSCDark", x) for x in WEIGHT_CLASS):
            self.rewrite(f"webfonts/{fam}-{w}.woff2", base=sc_spec(fam, w))
        self.set_chars("webfonts/latin/Halden-Regular.latin-ext.woff2", drop=[0x416])  # no slice has Ж
        self.set_chars("webfonts/sc/HaldenSC-Regular.1.woff2", add={0x4E09: ("uni4E09", 1000)})  # slice-only
        result = self.audit()
        self.assertEqual(self.find(result, "missing-chars", "webfonts/latin/Halden-Regular.*.woff2", "(slices)")["examples"], ["U+0416 Ж"])
        self.assertEqual(self.find(result, "missing-chars", "webfonts/HaldenSC-Regular.woff2", "(slices)")["examples"], ["U+4E09 三"])

    def test_legacy_hmi_subset_is_not_the_full_sc_release(self):
        folder = os.path.join(self.root, "tools", "build")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "hmi_charset.txt"), "w", encoding="utf-8") as fh:
            fh.write("0020 4E00 4E01")
        for fam in cfp.SC_WEB:
            for w in WEIGHT_CLASS:
                self.rewrite(f"webfonts/{fam}-{w}.woff2", base=sc_spec(fam, w, {0x4E00, 0x4E01}))
        self.assertEqual(self.audit()["problems"], [])
        rel = "webfonts/HaldenSC-Regular.woff2"
        self.set_chars(rel, drop=[0x4E01])
        self.find(self.audit(), "missing-chars", rel, "(slices)")
        self.set_chars("webfonts/sc/HaldenSC-Medium.1.woff2", add={0x4E09: ("uni4E09", 1000)})
        self.find(self.audit(), "missing-chars", "webfonts/sc/HaldenSC-Regular.*.woff2", "(weights)")

    def test_examples_are_capped_and_counted(self):
        extra = {cp: (gname(cp), 1000) for cp in range(0x4E10, 0x4E10 + 30)}
        self.set_chars("webfonts/sc/HaldenSC-Regular.1.woff2", add=extra)
        result = self.audit()
        p = self.find(result, "missing-chars", "webfonts/sc/HaldenSC-Medium.*.woff2", "(weights)")
        self.assertEqual(p["count"], 30)
        self.assertEqual(len(p["examples"]), 5)
        self.assertIn("(+25 more)", cfp.format_text(result))


class AdvanceTests(ReleaseCase):
    def test_desktop_latin_advance(self):
        self.set_chars("ttf/Halden-Regular.ttf", add={0x41: (gname(0x41), 610)})
        result = self.audit()
        self.assertOnly(result, "advance")
        p = self.find(result, "advance", "ttf/Halden-Regular.ttf", "webfonts/Halden-Regular.woff2 (desktop)")
        self.assertEqual(p["examples"], ["U+0041 A 610/1000 vs 1200/2000"])

    def test_desktop_sc_advance_and_latin_precedence(self):
        # “ follows the Latin web font on desktop (400), not Halden SC (1000): no problem for it
        self.set_chars("ttf/Halden-Medium.ttf", add={0x4E01: ("uni4E01", 980)})
        result = self.audit()
        self.assertOnly(result, "advance")
        p = self.find(result, "advance", "ttf/Halden-Medium.ttf", "HaldenSC-Medium")
        self.assertEqual(p["count"], 1)

    def test_scaled_advance_within_one_unit(self):
        self.set_chars("ttf/Halden-Regular.ttf", add={0x42: (gname(0x42), 620)})  # 1240/2000 exactly
        self.set_chars("webfonts/Halden-Regular.woff2", add={0x42: (gname(0x42), 1241)})
        self.set_chars("webfonts/latin/Halden-Regular.latin.woff2", add={0x42: (gname(0x42), 1241)})
        self.assertEqual(self.audit()["problems"], [])
        self.set_chars("webfonts/Halden-Regular.woff2", add={0x42: (gname(0x42), 1244)})
        self.set_chars("webfonts/latin/Halden-Regular.latin.woff2", add={0x42: (gname(0x42), 1244)})
        self.find(self.audit(), "advance", "ttf/Halden-Regular.ttf")

    def test_sc_day_night_advance(self):
        self.set_chars("webfonts/sc/HaldenSCDark-Regular.0.woff2", add={0x3001: (gname(0x3001), 950)})
        result = self.audit()
        self.assertOnly(result, "advance")
        self.find(result, "advance", "webfonts/sc/HaldenSCDark-Regular.*.woff2", "(day/night)")

    def test_latin_day_night_through_a_different_glyph(self):
        rel = "webfonts/HaldenDisplayDark-Medium.woff2"
        spec = self.specs[rel]
        self.set_chars(rel, add={0x61: ("a.alt", 1100)})
        self.set_chars("webfonts/latin/HaldenDisplayDark-Medium.latin.woff2", add={0x61: ("a.alt", 1100)})
        result = self.audit()
        self.assertEqual(spec["chars"][0x61][1], 1020)
        self.find(result, "advance", rel, "(day/night)")
        self.assertOnly(result, "advance")

    def test_stale_slice_advance(self):
        self.set_chars("webfonts/latin/HaldenDark-SemiBold.latin.woff2", add={0x30: (gname(0x30), 1250)})
        result = self.audit()
        self.assertOnly(result, "advance")
        self.find(result, "advance", "webfonts/latin/HaldenDark-SemiBold.*.woff2", "(slices)")

    def test_desktop_day_night(self):
        for w in WEIGHT_CLASS:
            self.rewrite(f"ttf/HaldenDark-{w}.ttf", base=desktop_spec("HaldenDark", w))
        spec = desktop_spec("HaldenDark", "Medium")
        spec["chars"][0x4E02] = ("uni4E02", 990)
        del spec["chars"][0x4E01]
        build(os.path.join(self.root, "ttf/HaldenDark-Medium.ttf"), spec)
        result = self.audit()
        self.find(result, "advance", "ttf/HaldenDark-Medium.ttf", "ttf/Halden-Medium.ttf (day/night)")
        self.find(result, "missing-chars", "ttf/HaldenDark-Medium.ttf", "(day/night)")
        self.find(result, "missing-chars", "ttf/HaldenDark-Medium.ttf", "(desktop)")


class MetadataTests(ReleaseCase):
    def test_weight_class(self):
        self.rewrite("webfonts/HaldenDisplay-SemiBold.woff2", weight=700)
        self.rewrite("webfonts/sc/HaldenSC-Medium.0.woff2", weight=400)
        result = self.audit()
        self.assertOnly(result, "metadata")
        self.find(result, "metadata", "webfonts/HaldenDisplay-SemiBold.woff2", "600")
        self.find(result, "metadata", "webfonts/sc/HaldenSC-Medium.*.woff2", "500")

    def test_desktop_names(self):
        self.rewrite("ttf/Halden-Medium.ttf", names={"typographicFamily": None, "typographicSubfamily": None,
                                                    "familyName": "Halden Medium"})
        self.rewrite("ttf/Halden-SemiBold.ttf", ps="Halden-Regular", names={"typographicSubfamily": "Bold"})
        result = self.audit()
        self.assertOnly(result, "metadata")
        self.find(result, "metadata", "ttf/Halden-Medium.ttf", "family")
        self.find(result, "metadata", "ttf/Halden-SemiBold.ttf", "style name")
        self.find(result, "metadata", "ttf/Halden-SemiBold.ttf", "PostScript name")
        self.find(result, "metadata", "ttf/Halden-Regular.ttf", "PostScript name")

    def test_web_family_consistency(self):
        self.rewrite("webfonts/HaldenDark-Regular.woff2", family="Halden Night")
        result = self.audit()
        self.assertOnly(result, "metadata")
        self.find(result, "metadata", "webfonts/HaldenDark-*.woff2", "family name")

    def test_glyph_count(self):
        self.rewrite("webfonts/HaldenDisplay-Regular.woff2", extra_glyphs=["orphan"])
        result = self.audit()
        self.assertOnly(result, "glyph-count")
        p = self.find(result, "glyph-count", "webfonts/HaldenDisplay-Regular.woff2")
        self.assertEqual(p["examples"], [f"{len(LATIN) + 2} glyphs"])


class CliTests(ReleaseCase):
    SCRIPT = os.path.join(HERE, "check_font_pairs.py")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", self.SCRIPT, *args], capture_output=True, text=True, timeout=120)

    def test_exit_codes_and_determinism(self):
        clean = self.run_cli("--root", self.root)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertIn("0 problem group(s)", clean.stdout)

        self.remove("webfonts/Halden-Regular.woff2")
        self.set_chars("ttf/Halden-SemiBold.ttf", drop=[0x4E00])
        first, second = self.run_cli("--root", self.root), self.run_cli("--root", self.root)
        self.assertEqual(first.returncode, 1)
        self.assertEqual(first.stdout, second.stdout)
        j1, j2 = self.run_cli("--root", self.root, "--json"), self.run_cli("--root", self.root, "--json")
        self.assertEqual(j1.returncode, 1)
        self.assertEqual(j1.stdout, j2.stdout)
        data = json.loads(j1.stdout)
        self.assertEqual({p["category"] for p in data["problems"]}, {"missing-partner", "missing-chars"})

    def test_bad_arguments(self):
        self.assertEqual(self.run_cli("--root", os.path.join(self.root, "nope")).returncode, 2)
        self.assertEqual(self.run_cli("--root", self.root, "--examples", "0").returncode, 2)
        self.assertEqual(self.run_cli("--bogus").returncode, 2)

    def test_examples_option(self):
        self.set_chars("ttf/Halden-SemiBold.ttf", drop=[0x4E00, 0x4E01, 0x3001])
        out = json.loads(self.run_cli("--root", self.root, "--json", "--examples", "1").stdout)
        p = [p for p in out["problems"] if p["category"] == "missing-chars"][0]
        self.assertEqual((p["count"], len(p["examples"])), (3, 1))


if __name__ == "__main__":
    unittest.main()
