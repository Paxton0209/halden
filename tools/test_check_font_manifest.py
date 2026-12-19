import tempfile
import unittest
from pathlib import Path
from check_font_manifest import audit


def face(path, family="Halden SC", weight=400):
    return (f'@font-face {{font-family:"{family}";font-weight:{weight};'
            f'src:url("./webfonts/{path}?v=3#test") format("woff2");}}\n')


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.main = self.root / "fonts.css"
        self.extra = self.root / "fonts-sc.css"
        latin = "latin/HaldenDisplayDark-Medium.latin-ext.woff2"
        sc = [f"sc/HaldenSC-Regular.{i}.woff2" for i in range(3)]
        for name in [latin, *sc, "HaldenSC-Regular.woff2"]:
            path = self.root / "webfonts" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.core = face(latin, "Halden Display Dark", 500) + face(sc[0]) + face(sc[1])
        self.tail = face(sc[2])
        self.main.write_text(self.core)
        self.extra.write_text(self.tail)

    def test_valid_and_unsliced_download_ignored(self):
        self.assertEqual(audit(self.root), (4, []))

    def test_deleted_block(self):
        self.extra.write_text("/* " + self.tail + " */")
        self.assertEqual(audit(self.root)[1], ["unreferenced: webfonts/sc/HaldenSC-Regular.2.woff2"])

    def test_moved(self):
        self.main.write_text(self.core + self.tail)
        self.extra.write_text("")
        self.assertIn("expected fonts-sc.css", audit(self.root)[1][0])

    def test_duplicates_different_cache_query(self):
        self.extra.write_text(self.tail + self.tail.replace("?v=3", "?v=4"))
        self.assertIn("duplicate", audit(self.root)[1][0])

    def test_metadata_and_path(self):
        for a, b, problem in [("400", "600", "expected"), ("Halden SC", "Halden SC Dark", "expected"),
                              (".2.", ".8.", "unknown slice"), ("font-weight", "xx", "invalid descriptor"),
                              ("src:", "src:url(x);src:", "duplicate src"), ("}", "", "fonts-sc.css")]:
            with self.subTest(b=b):
                self.extra.write_text(self.tail.replace(a, b))
                self.assertIn(problem, audit(self.root)[1][0])

    def test_missing_sheet(self):
        self.main.unlink()
        self.assertIn("fonts.css", audit(self.root)[1][0])

    def test_invalid_filename(self):
        (self.root / "webfonts/sc/HaldenSC-Regular.alpha.woff2").touch()
        self.assertIn("unexpected sc", audit(self.root)[1][0])
