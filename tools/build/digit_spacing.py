"""Optical spacing audit for figures.
For every pair, the white area between the two glyphs is measured row by row across the figure
height (depth capped, so the open side of 7 or 4 counts as some air but not unlimited air) and
divided by the height: an "optical gap" in font units. Pairs are shaped with HarfBuzz, so kerning
and calt are included.
Usage: digit_spacing.py FONT.ttf [features] -> prints matrix + outliers; importable."""
import sys, statistics
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen
import uharfbuzz as hb

DIG = "0123456789"
STEP = 8


class Flat(BasePen):
    def __init__(self, gs):
        super().__init__(gs); self.segs = []; self.cur = None; self.start = None
    def _moveTo(self, p): self.cur = self.start = p
    def _lineTo(self, p): self.segs.append((self.cur, p)); self.cur = p
    def _qCurveToOne(self, p1, p2):
        p0 = self.cur; n = 8
        prev = p0
        for i in range(1, n + 1):
            t = i / n
            x = (1-t)**2*p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0]
            y = (1-t)**2*p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1]
            self.segs.append((prev, (x, y))); prev = (x, y)
        self.cur = p2
    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur; n = 10; prev = p0
        for i in range(1, n + 1):
            t = i / n; mt = 1 - t
            x = mt**3*p0[0] + 3*mt*mt*t*p1[0] + 3*mt*t*t*p2[0] + t**3*p3[0]
            y = mt**3*p0[1] + 3*mt*mt*t*p1[1] + 3*mt*t*t*p2[1] + t**3*p3[1]
            self.segs.append((prev, (x, y))); prev = (x, y)
        self.cur = p3
    def _closePath(self):
        if self.cur != self.start: self.segs.append((self.cur, self.start))
        self.cur = None


class Font:
    def __init__(self, path, height=None):
        self.f = TTFont(path); self.gs = self.f.getGlyphSet()
        self.hb = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
        self.cache = {}
        bounds = self.profile("zero")
        self.top = height or max(y for y in bounds) + STEP
    def profile(self, name):
        if name in self.cache: return self.cache[name]
        p = Flat(self.gs); self.gs[name].draw(p)
        rows = {}
        if p.segs:
            ys = [y for s in p.segs for _, y in s]
            for y in range(int(min(ys)) // STEP * STEP, int(max(ys)) + STEP, STEP):
                yy = y + 0.5
                xs = [a[0] + (yy - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in p.segs
                      if (a[1] <= yy < b[1]) or (b[1] <= yy < a[1])]
                if xs: rows[y] = (min(xs), max(xs))
        self.cache[name] = rows
        return rows
    def shape(self, text, feats):
        b = hb.Buffer(); b.add_str(text); b.guess_segment_properties(); hb.shape(self.hb, b, feats)
        out, x = [], 0
        for i, q in zip(b.glyph_infos, b.glyph_positions):
            out.append((self.f.getGlyphName(i.codepoint), x + q.x_offset)); x += q.x_advance
        return out
    def gap(self, a, xa, b, xb, cap):
        pa, pb = self.profile(a), self.profile(b)
        tot = n = 0
        for y in range(0, self.top, STEP):
            ra, rb = pa.get(y), pb.get(y)
            right = xa + ra[1] if ra else None
            left = xb + rb[0] if rb else None
            if right is None and left is None: continue
            if right is None or left is None:
                d = cap
            else:
                d = min(left - right, cap)
            tot += d; n += 1
        return tot / n if n else None
    def pair(self, s, feats, cap):
        g = self.shape(s, feats)
        return self.gap(g[0][0], g[0][1], g[1][0], g[1][1], cap)


def matrix(path, feats, cap=None):
    F = Font(path)
    if cap is None:
        cap = 1.6 * F.pair("00", feats, 10**6)
    M = {(a, b): F.pair(a + b, feats, cap) for a in DIG for b in DIG}
    return F, M, cap


if __name__ == "__main__":
    path = sys.argv[1]
    feats = {t: True for t in sys.argv[2:]}
    F, M, cap = matrix(path, feats)
    ref = statistics.median(M.values())
    print("cap", round(cap), "median", round(ref))
    print("   " + "".join(f"{b:>5}" for b in DIG))
    for a in DIG:
        print(f"{a}: " + "".join(f"{round(M[a, b] - ref):>5}" for b in DIG))
