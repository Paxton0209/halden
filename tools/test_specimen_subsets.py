"""The specimen page loads fonts-sc.css only when an editable sample takes focus, so every Halden SC
character the page itself shows must be in its page subsets (assets/specimen/, written by
scripts/embed_specimen_fonts.py). Run that script again when this fails."""
import importlib.util
import re
import unittest
from pathlib import Path
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('embed', root / 'scripts' / 'embed_specimen_fonts.py')
embed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(embed)


def faces(css):
    for block in re.findall(r'@font-face\s*{(.*?)}', css, re.S):
        family = re.search(r'font-family:\s*"([^"]+)"', block).group(1)
        if family.startswith('Halden SC'):
            yield (family, re.search(r'font-weight:\s*(\d+)', block).group(1),
                   re.search(r'url\("([^"?]+)', block).group(1),
                   embed.parse_ranges(re.search(r'unicode-range:\s*([^;]+);', block).group(1)))


class SpecimenSubsetTests(unittest.TestCase):
    def setUp(self):
        self.text = embed.page.read_text()
        block = self.text.split(embed.sc_start)[1].split(embed.sc_end)[0]
        self.page_faces = list(faces(block))

    def test_page_characters_are_in_page_subsets(self):
        chars = embed.page_characters(self.text)
        covered = {}
        for family, weight, _, cps in self.page_faces:
            covered.setdefault((family, weight), set()).update(cps)
        for css in ['fonts.css', 'fonts-sc.css']:
            for family, weight, src, cps in faces((root / css).read_text()):
                missing = (chars & cps) - covered.get((family, weight), set())
                self.assertFalse(missing, f'{src}: {"".join(map(chr, sorted(missing)))}')

    def test_page_subsets_hold_their_ranges(self):
        self.assertTrue(self.page_faces)
        for _, _, src, cps in self.page_faces:
            self.assertTrue(src.startswith('assets/specimen/'), src)
            cmap = set(TTFont(root / src).getBestCmap())
            self.assertFalse(cps - cmap, src)


if __name__ == '__main__':
    unittest.main()
