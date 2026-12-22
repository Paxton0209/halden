# Halden build scripts (v1.2.6)

Run every script from the repository root. Requirements: `pip install "fonttools[woff]" uharfbuzz skia-pathops jieba`.

| Step | Script | What it does |
| --- | --- | --- |
| 1 | `fix_tnum.py .` | Gives every tabular digit (`*.tf`) the advance of `plus.tf` and re-centres it, in `ttf/` and `webfonts/` |
| 2 | `build_dark.py` | Builds `HaldenDark-*` and `HaldenDisplayDark-*` from the day cuts: uniform 5%-of-stem thinning (`thin.py`), widths, kerning and features copied unchanged |
| 3 | `diff_versions.py V123_DIR V124_DIR changed.json` | Lists the Han glyphs that the v1.2.4 top-dot seating changed |
| 4 | `run_dots.py WEIGHT …` | Restores those glyphs to v1.2.3, then rebuilds each seated top-dot junction from the Source Han Sans CN geometry of the same character (`fix_dots.py`; set `NOTO_CJK_DIR` to a folder with `NotoSansCJK-{Regular,Medium}.ttc`) |
| 4b | `fix_digits.py FONT…`, then `fix_one_tf.py FONT ORIGINAL` | Closed 4, curved 1 (also tabular, via `one_tf_nofoot.py`), named ss/cv features, Display tabular by default (Text, Display and desktop; rebuild Dark after) |
| 4d | `fix_ones_units.py FONT…`, then `display_unit_space.py` and `display_unit_space_keep.py` on Display | Optical spacing of adjacent tabular 1s, unit space after digits (but not between two numbers) |
| 4f | `fix_tab_ones.py FONT…` (Text, Display, desktop), then `display_unit_space_keep.py` on Display; `digit_spacing.py FONT [features]` prints the optical-gap matrix | Tabular 1 shifts inside its cell by context |
| 4h | `fix_one_point.py FONT…` (Text, Display, desktop; rebuild Dark after) | Tabular 1 before a decimal point or comma: 1 and point nudged toward each other, advances unchanged |
| 4g | `unit_word_guard.py FONT…` (Text, Display, desktop) | A word after a number keeps a normal space |
| 4e | `fix_figures2.py FONT…` (Text, Display, desktop; rebuild Dark after) | Round-top 3 default, repairs 4/1 composites, drops the 1+1 kern, re-centres tabular 3/4, capital spacing |
| 4c | `fix_punct.py WEIGHT ttf/Halden-W.ttf webfonts/Halden-W.woff2`, then `fix_emdash_cjk.py` | Desktop punctuation: Latin · … —, Chinese forms via locl in Han text, full-width quotes, 1 em grid, halt and chws |
| 5 | `build_sc.py WEIGHT day|dark webfonts/sc build` | Builds the sliced Halden SC / Halden SC Dark web fonts from the desktop TTFs; `hmi_charset.txt` (the original 622-character cockpit set) goes into the first slice |
| 6 | `build_latin.py webfonts/X.woff2 webfonts/latin` | Splits each Latin web font by script |
| 7 | `write_css.py` | Writes `fonts.css`, `fonts-sc.css` and the legacy unsliced `HaldenSC*.woff2` files |
| 8 | `../check_fonts.py` | QA; the same check runs in GitHub Actions |

## Rebuild 1.2.8 from 1.2.7

Start in a separate checkout with the complete 1.2.7 ttf and webfonts trees available under `$BASE`. The following incremental build reuses the existing Dark grade and SC slices. It needs no external font masters. The two stylesheets use the same Unicode ranges as 1.2.7 with the updated cache key and version.

```sh
python3 tools/build/space_display.py "$BASE" .
for font in webfonts/Halden-*.woff2 webfonts/HaldenDark-*.woff2 webfonts/HaldenDisplay-*.woff2 webfonts/HaldenDisplayDark-*.woff2
do
  python3 tools/build/build_latin.py "$font" webfonts/latin
done
python3 scripts/embed_specimen_fonts.py
python3 tools/check_fonts.py
```

`embed_specimen_fonts.py` also cuts the Halden SC characters the specimen page shows into `assets/specimen/` and declares them in `index.html`. Run it again whenever the page's text changes: the page loads `fonts-sc.css` only when an editable sample takes focus, so a new character outside the page subsets and the `fonts.css` slices would show in a system font. `tools/test_specimen_subsets.py` checks this.

The scanner in `digit_spacing.py` measures all 100 proportional pairs. It caps white space at 0.32 em per scanline so that open contours have a bounded effect. For Medium previews, use `--preview 0.5`, `--preview 1` or `--preview 1.5` with separate output directories. The standard build uses the middle setting.

## Rebuild 1.2.9 from 1.2.8

Run the 1.2.8 command block above with a clean 1.2.8 source tree in
`$BASE` and replace the first command with
`python3 tools/build/stable_one.py "$BASE" .`. This removes the old
exception in compiled fonts. Fresh builds use the updated rule in
`fix_tab_ones.py`. Both CSS files retain the previous ranges with cache key
3.2.10. The shaping check compares ink positions as well as advances.

## Rebuild 1.2.10 from 1.2.9

Start with this checkout and a separate clean 1.2.9 checkout in `$BASE`.
The new incremental step reads previously built desktop, Latin and SC
fonts. It updates the unit lookup, aligns the Chinese dash, promotes
the missing Han characters from `cockpit_zh.txt` into slice 1, updates
the version and recalculates CSS ranges. It leaves the legacy SC
standalone vocabulary intact. No SC masters are needed.

```sh
python3 tools/build/bilingual.py "$BASE" .
for font in webfonts/Halden-*.woff2 webfonts/HaldenDark-*.woff2 webfonts/HaldenDisplay-*.woff2 webfonts/HaldenDisplayDark-*.woff2
do
  python3 tools/build/build_latin.py "$font" webfonts/latin
done
python3 scripts/embed_specimen_fonts.py
python3 -m unittest discover -s tools
for check in check_fonts check_font_manifest check_font_pairs check_shaping
do
  python3 tools/$check.py
done
```

## Rebuild 1.2.11 from 1.2.10

Use a separate 1.2.10 checkout for BASE. Run
`python3 tools/build/reading.py "$BASE" .` in the new tree, then repeat
the Latin slice loop, specimen embedding and checks above. The SC
inventory and CSS ranges have not changed. The desktop Display files
come from the full Display web fonts before slicing.

## Rebuild 1.2.12 from 1.2.11

Use an unmodified v1.2.11 checkout for BASE and a separate v1.2.12 working tree.
Run `python3 tools/build/nonnegative.py "$BASE" .` after the previous build.
The final pass removes negative pair advances, including contextual punctuation
trims, from all desktop and web fonts. It checks each positive value after saving.
The opt-in halt feature, combining marks, glyph advances and unit substitutions
are independent. Rebuild the embedded specimen with
`python3 scripts/embed_specimen_fonts.py` and run the checks above.
