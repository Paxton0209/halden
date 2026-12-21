"""Build 1.211 using an unchanged 1.210 checkout as the source."""

from array import array
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import copy
import itertools
import sys
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from thin import thin_glyph

# Reviewed inventory in the Halden SC cmap, including nested components.
# Component discovery used CJKVI IDS (https://github.com/cjkvi/cjkvi-ids).
# Different top strokes or dots attached to the upper roof are excluded.
FAMILY = "㑫㓧㕂㖗㜝㟏㟔㡵㤷㥤㩕㪁㬡㮗㯪㱃㱓㲆㲐㵅㸳㼨㾉䂼䄒䉁䉖䌢䍅䎆䎏䑤䔷䕘䙥䠲䣻䤫䧔䨄䨧䩂䪩䫈䭃䯍䰼䳥䳺䴇䴫䶃䶖今令仱伶侌侺僋冷刢吟含呤唅唥唸嗿噖囹坅坽埁埝妗姈娢岑岒岭岺嶺庈廕彾忴念怜惗扲拎捻搇敜旍昑昤晗朎枔柃梒梣棯棽欦汵泠浛涔淰澪炩焓焾燯狑玪玲琀琌琴瓴癊皊盦矜矝砛砱硶秢稔竛笒笭筨紟紷羚翎耹聆肣腍舲艌芩苓荶莟菍蔭蕶蚙蛉蛿衑衾衿袊訡詅誝諗谂谽貪贪赺趝趻跉踗軡軨邻酓鈐鈴鋡錜钤铃閝阾陰雂零霒霗霠靲韽領頷领颔馠駖騐魿鯰鲶鳹鴒鸰鹶鹷黅黔齡齢龄鿅"
OTHER = "䨄侌廕癊盦蔭衑齢鿅"


def paths(g):
    start = 0
    for idx in g.endPtsOfContours:
        yield list(range(start, idx + 1))
        start = idx + 1


def check(g):
    dots = []
    for inds in paths(g):
        pts = [g.coordinates[i] for i in inds]
        x, y = zip(*pts)
        if (
            115 < max(x) - min(x) < 280
            and 90 < max(y) - min(y) < 260
            and min(y) > 100
            and max(y) < 720
        ):
            lines = []
            for j in paths(g):
                for a, b in zip(j, j[1:] + j[:1]):
                    u, v = g.coordinates[a]
                    s, t = g.coordinates[b]
                    if (
                        abs(u - s) > 180
                        and abs(v - t) < 3
                        and min(u, s) < sum(x) / len(x) < max(u, s)
                        and min(y) - 90 < v < min(y) + 4
                    ):
                        lines.append(v)
            if lines:
                dots.append((min(y) - max(lines), inds, max(lines)))
    return dots


def locate(g):
    a = g.coordinates
    out = []
    for contour in paths(g):
        x, y = zip(*(a[i] for i in contour))
        if (
            85 <= max(x) - min(x) <= 285
            and 75 <= max(y) - min(y) < 266
            and 110 < min(y)
            and max(y) < 735
            and sum((u - sum(x) / len(x)) * (v - sum(y) / len(y)) for u, v in zip(x, y))
            < 0
        ):
            for j in paths(g):
                if j == contour:
                    continue
                for i, k in zip(j, j[1:] + j[:1]):
                    u, v = a[i]
                    s, t = a[k]
                    if (
                        s - u >= 145
                        and t == v
                        and u + 30 < sum(x) / len(x) < s - 30
                        and -2 <= min(y) - v < 65
                    ):
                        out.append((contour, None, u, s, v, min(y) - v))
        doubled = contour * 2
        for idx, i in enumerate(contour):
            u, v = a[i]
            s, t = a[doubled[idx + 1]]
            if s - u < 110 or t != v or not 85 < v < 610:
                continue
            for k in range(idx + 6, min(idx + len(contour) - 1, idx + 23)):
                x1, y1 = a[doubled[k]]
                x2, y2 = a[doubled[k + 1]]
                if (
                    y1 != v
                    or y2 != v
                    or x2 - x1 < 38
                    or not 0 <= x1 - s <= 140
                    or x2 - u < 204
                ):
                    continue
                part = doubled[idx + 2 : k]
                px, py = zip(*(a[j] for j in part))
                if (
                    min(py) < v
                    or not 80 < max(py) - v < 255
                    or not 82 < max(px) - min(px) < 290
                ):
                    continue
                if px[py.index(max(py))] > min(px) + 0.65 * (max(px) - min(px)):
                    continue
                out.append((part, doubled[idx + 1 : k + 1], u, x2, v, 0))
    return out


def select(c, g):
    o = locate(g)
    if c in "䑤䨧䪩䭃舲艌钤铃霠鹶鹷":
        o = [t for t in o if t[2] >= 340]
    if c in "衾搇":
        o = [t for t in o if t[4] > 450]
    if c in "韽":
        o = [t for t in o if t[2] < 400]
    return o


def shift(g, c, weight, night):
    # Open the three fused outlines at the bar, retaining the original top and tail.
    if weight == 600 and c != "令":
        cut = {
            "今": (list(range(7, 23)), list(range(24, 30)) + list(range(6)), 344),
            "含": (list(range(14, 37)), list(range(1, 13)), 451),
            "念": (list(range(32, 49)), list(range(50, 60)), 482),
        }
        bar, dot, y = cut[c]
        ix = next(q for q in paths(g) if bar[0] in q)
        groups = [q for q in paths(g) if q != ix] + [bar, dot]
        idx = sum(groups, [])
        g.coordinates = GlyphCoordinates([g.coordinates[i] for i in idx])
        g.flags = array("B", [g.flags[i] for i in idx])
        g.numberOfContours = len(groups)
        g.endPtsOfContours = list(itertools.accumulate(len(q) for q in groups))
        g.endPtsOfContours = [i - 1 for i in g.endPtsOfContours]
        dot = list(paths(g))[-1]
        y -= 3 * night
        # Continue each angled edge towards its corner to avoid a clipped tip.
        u, v = g.coordinates[dot[0]]
        a, b = g.coordinates[dot[-1]]
        g.coordinates[dot[0]] = (u + round((a - u) * 0.47), v - round((a - u) * 0.4))
        g.coordinates[dot[-1]] = (a - round((a - u) * 0.42), b - round((a - u) * 0.34))
    else:
        _, dot, y = check(g)[0]
    coords = [g.coordinates[i] for i in dot]
    target = (
        {"今": 50, "令": 45, "含": 39, "念": 39}[c] + (500 - weight) // 20 + 7 * night
    )
    dy = target + y - min(v for u, v in coords)
    # Shorten along the diagonal. Shift the top only slightly, preserving its gap to the roof.
    scores = [u - v for u, v in coords]
    for i, (u, v), s in zip(dot, coords, scores):
        t = (s - min(scores)) / (max(scores) - min(scores))
        g.coordinates[i] = (
            round(u + dy * (0.32 - 0.88 * t)),
            round(v + dy * (0.16 + 0.84 * t)),
        )
    err = target + y - min(g.coordinates[i][1] for i in dot)
    for i in dot:
        u, v = g.coordinates[i]
        g.coordinates[i] = (u, v + err)
    assert any(d[0] == target and d[2] == y for d in check(g)), (
        c,
        weight,
        night,
        check(g),
    )


def separate(g, c, weight):
    if c in "今令含念":
        shift(g, c, weight, 0)
        return
    ((dot, cut, left, right, bar, gap),) = select(c, g)
    a = g.coordinates
    px, py = zip(*(a[i] for i in dot))
    h = max(py) - bar
    # Narrow and vertically compressed components have less spare space.
    target = min(43 + (500 - weight) // 20, round(h * 0.225))
    if gap >= target:
        return
    if cut is None:
        score = [x - y for x, y in zip(px, py)]
        dy = target - gap
        for i, x, y, s in zip(dot, px, py, score):
            t = (s - min(score)) / (max(score) - min(score))
            a[i] = (
                round(x + dy * (0.32 - 0.88 * t)),
                round(y + dy * (0.16 + 0.84 * t)),
            )
        error = bar + target - min(a[i][1] for i in dot)
        for i in dot:
            a[i] = (a[i][0], a[i][1] + error)
        return
    # Close the interrupted top of the bar. Reconstruct a short, curved
    # diagonal from its original shoulder, keeping its upper clearance.
    top = max(py)
    xl = min(px)
    xr = max(px)
    w = xr - xl
    bottom = bar + target
    height = top - bottom
    dx = min(round(0.46 * w), round((weight - 400) * 0.135 + 50))
    dy = min(round(0.46 * height), round((weight - 400) * 0.11 + 38))
    x0 = xl + round(0.1 * target)
    x1 = xr - round(0.28 * target)
    assert x1 - x0 > dx and height > dy
    pts = [
        (x0 + dx, top),
        (round((x0 + dx + x1) / 2) + 4, round((top + bottom + dy) / 2) + 6),
        (x1, bottom + dy),
        (x1 - dx, bottom),
        (round((x1 - dx + x0) / 2) + 4, round((bottom + top - dy) / 2) + 6),
        (x0, top - dy),
    ]
    groups = [[i for i in group if i not in cut] for group in paths(g)]
    keep = sum(groups, [])
    g.coordinates = GlyphCoordinates([a[i] for i in keep] + pts)
    g.flags = array("B", [g.flags[i] for i in keep] + [1, 0, 1, 1, 0, 1])
    g.numberOfContours += 1
    g.endPtsOfContours = [
        k - 1 for k in itertools.accumulate([len(x) for x in groups] + [len(pts)])
    ]


def english(f, display):
    table = f["GSUB"].table
    features = {r.FeatureTag: r.Feature for r in table.FeatureList.FeatureRecord}
    # The unshifted tabular 1 is geometrically centered. Ignore the
    # optical substitution only in the two rules adjacent to a colon.
    hits = 0
    for i in features["calt"].LookupListIndex:
        for st in table.LookupList.Lookup[i].SubTable:
            if (
                getattr(st, "InputCoverage", None)
                and st.InputCoverage[0].glyphs == ["one.tf"]
                and any(
                    "colon" in cov.glyphs
                    for cov in st.BacktrackCoverage + st.LookAheadCoverage
                )
            ):
                st.SubstCount = 0
                st.SubstLookupRecord = []
                hits += 1
    assert hits == 2
    if display:
        return
    # Use the existing alternate's original kerning, marks and components.
    mapping = (
        table.LookupList.Lookup[features["cv11"].LookupListIndex[0]]
        .SubTable[0]
        .mapping.copy()
    )
    mapping.pop("uni0430", None)
    for sub in f["cmap"].tables:
        if sub.isUnicode():
            for cp, n in list(sub.cmap.items()):
                if n in mapping:
                    sub.cmap[cp] = mapping[n]
    # Preserve token recognition (kPa, bar) and word boundaries in
    # both forms of a. Format 3 coverages have no parallel value array.
    gids = f.getReverseGlyphMap()
    for i in features["calt"].LookupListIndex:
        for st in table.LookupList.Lookup[i].SubTable:
            if getattr(st, "InputCoverage", None) and set(
                st.InputCoverage[0].glyphs
            ) == {"space", "space.tf"}:
                for coverage in st.LookAheadCoverage:
                    extra = {mapping[n] for n in coverage.glyphs if n in mapping}
                    coverage.glyphs = sorted(set(coverage.glyphs) | extra, key=gids.get)
    # Keep cv11 (explicit double-storey) compatible with existing CSS.
    # Single-storey is now an opt-in stylistic set for Text.
    from fontTools.otlLib.builder import buildLookup, buildSingleSubstSubtable

    rec = copy.deepcopy(
        next(x for x in table.FeatureList.FeatureRecord if x.FeatureTag == "ss08")
    )
    rec.FeatureTag = "ss09"
    rec.Feature.FeatureParams.UINameID = f["name"].addName("Single-storey a")
    rec.Feature.LookupListIndex = [len(table.LookupList.Lookup)]
    rec.Feature.LookupCount = 1
    table.LookupList.Lookup.append(
        buildLookup([buildSingleSubstSubtable({v: k for k, v in mapping.items()})])
    )
    table.LookupList.LookupCount = len(table.LookupList.Lookup)
    records = table.FeatureList.FeatureRecord
    idx = next(i for i, x in enumerate(records) if x.FeatureTag > "ss09")
    records.insert(idx, rec)
    table.FeatureList.FeatureCount = len(records)
    for sr in table.ScriptList.ScriptRecord:
        script = sr.Script
        for lang in [script.DefaultLangSys] + [x.LangSys for x in script.LangSysRecord]:
            if not lang:
                continue
            tags = [records[i + (i >= idx)].FeatureTag for i in lang.FeatureIndex]
            lang.FeatureIndex = [i + (i >= idx) for i in lang.FeatureIndex]
            if "cv11" in tags:
                lang.FeatureIndex.append(idx)
                lang.FeatureIndex.sort()
            lang.FeatureCount = len(lang.FeatureIndex)
            if idx <= lang.ReqFeatureIndex < 65535:
                lang.ReqFeatureIndex += 1


def stamp(f):
    if f["name"].getDebugName(5) != "Version 1.210":
        raise ValueError("Expected 1.210")
    f["head"].fontRevision = 1.211
    for r in f["name"].names:
        if r.nameID in (3, 5):
            r.string = r.toUnicode().replace("1.210", "1.211").encode(r.getEncoding())


def run(job):
    source, dest, w, weight, mode = job
    if mode == "latin":
        for kind in ("Halden", "HaldenDark", "HaldenDisplay", "HaldenDisplayDark"):
            rel = Path("webfonts") / f"{kind}-{w}.woff2"
            f = TTFont(source / rel, recalcTimestamp=False)
            english(f, "Display" in kind)
            stamp(f)
            f.save(dest / rel)
            if kind == "HaldenDisplay":
                f.flavor = None
                (dest / "desktop-display").mkdir(exist_ok=True)
                f.save(dest / "desktop-display" / f"{kind}-{w}.ttf")
        return
    rel = Path("ttf") / f"Halden-{w}.ttf"
    desktop = TTFont(source / rel, recalcTimestamp=False)
    cmap = desktop.getBestCmap()
    changed = {}
    for c in FAMILY:
        if c in OTHER:
            continue
        g = desktop["glyf"][cmap[ord(c)]]
        before = list(g.coordinates)
        separate(g, c, weight)
        if before != list(g.coordinates):
            g.recalcBounds(desktop["glyf"])
            changed[ord(c)] = g
    if mode == "desktop":
        english(desktop, False)
        stamp(desktop)
        desktop.save(dest / rel)
        print(w, len(changed), "".join(map(chr, changed)), flush=True)
        return
    dark = mode == "Dark"
    base = f"HaldenSC{mode}-{w}"
    files = [
        source / "webfonts" / f"{base}.woff2",
        *sorted((source / "webfonts/sc").glob(base + ".*.woff2")),
    ]
    covered = set()
    for path in files:
        f = TTFont(path, recalcTimestamp=False)
        stamp(f)
        m = f.getBestCmap()
        for cp in changed.keys() & m.keys():
            name = m[cp]
            if dark and chr(cp) in "今令含念":
                g = f["glyf"][name]
                shift(g, chr(cp), weight, 1)
            else:
                g = copy.deepcopy(changed[cp])
                if dark:
                    strength = 6 if weight == 600 else 8
                    thin_glyph(g, strength, strength)
                f["glyf"][name] = g
            g.recalcBounds(f["glyf"])
            f["hmtx"][name] = (1000, g.xMin)
            if path.parent.name == "sc":
                covered.add(cp)
        f.save(dest / path.relative_to(source))
    assert covered == set(changed)


if __name__ == "__main__":
    source, dest = (Path(p).resolve() for p in sys.argv[1:])
    if source == dest:
        raise ValueError("Separate source required")
    with ProcessPoolExecutor(6) as pool:
        list(
            pool.map(
                run,
                [
                    (source, dest, w, weight, mode)
                    for mode in ("latin", "desktop", "", "Dark")
                    for w, weight in [
                        ("Regular", 400),
                        ("Medium", 500),
                        ("SemiBold", 600),
                    ]
                ],
            )
        )
