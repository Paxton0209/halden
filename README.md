# Halden

![Halden, set in Halden Display, with the hooked l selected](docs/images/halden-cover.png)

**An open-source HMI and interface sans-serif with OLED dark-mode optical compensation.** Built for automotive cockpits, design tools, and quiet editorial clarity. Used in [DriveScene Studio](https://www.drivescenestudio.com/), [Dashline](https://paxton0209.github.io/Dashline/), and [Dashnote](https://paxton0209.github.io/dashnote/).

[Open live specimen](https://paxton0209.github.io/halden/) · [Download Halden.zip](https://github.com/Paxton0209/halden/releases/latest/download/Halden.zip) · [Fontlog](FONTLOG.txt) · [中文说明](#中文说明) · [License](OFL.txt)

## Why this typeface exists

Halden started with three small problems. A password a seller sent me had a capital `I` and a lowercase `l` that looked like the same bar, so I guessed and guessed wrong. In car HMI, a number and its unit (`120 km/h`) usually end up as two text layers, because a normal space looks far too wide at large sizes. And on my Tesla the speed hops sideways once it passes 100, because a `1` is narrow and a `0` or an `8` is wide. No single font fixed all three, so I built one with Claude and put the fixes into the font file itself.

In a vehicle cockpit, text is read at arm's length in brief glances while the driver's attention stays on the road. Standard editorial fonts often close up at small cluster sizes, leave `I`, `l`, and `1` too close in shape, or bloom optically when rendered white-on-black on dark OLED displays at night.

Halden starts from the open Inter base and fits its proportions, widths, and spacing for interface legibility (`x-height / cap ≈ 0.746 for Text, 0.718 for Display`). It stays calm at `letter-spacing: 0em` across light editorial pages and dark cockpit panels without manual tracking fixes.

![Halden living cockpit specimen and three calibrated weights in light mode](docs/images/specimen-overview.png)

Halden uses a double-storey `a` for small labels. Halden Display retains a single-storey `a` for large headlines. In words such as *Battery* and *Settings*, the two `t`s share a continuous crossbar. Turning off standard ligatures (`liga`) separates them without changing the width of the word.

## Three things it fixes

**`I`, `l` and `1` look different.** The lowercase `l` has a small hook at the foot, the `1` has a curved flag and no foot, and the capital `I` stays a plain bar, so codes and passwords read correctly at a glance.

![Inter's default I, l and 1 next to Halden's](docs/images/il1.png)

**The space before a unit narrows on its own.** Type `120 km/h` in one text layer. When a unit follows a number, the space becomes narrow, and the unit moves with the number when it changes. A normal word (`2 days`) keeps a normal space.

![A normal space next to Halden's narrow space before km/h](docs/images/unit-space.png)

**Speed readouts stay still.** `Halden Display` uses tabular figures by default, so equal-length speeds have equal advances. Inside its fixed cell a `1` leans toward its neighbouring digit, so `21.5` no longer reads like `2 1.5`.

![Tabular figures before and after the 1 leans toward its neighbour](docs/images/tabular-one.png)

## Web optical variants

| Family | Weights | Optical tuning | Intended use |
| --- | --- | --- | --- |
| `Halden` | Regular 400, Medium 500, SemiBold 600 | Text (`opsz = 16`) | UI labels, navigation prompts, settings, light-mode interfaces |
| `Halden Display` | Regular 400, Medium 500, SemiBold 600 | Display (`opsz = 28`) | Speed readouts, large telemetry numerals, mastheads, headings |
| `Halden Dark` | Regular 400, Medium 500, SemiBold 600 | OLED Dark Grade (uniform ~5% stroke reduction, identical widths and kerning) | Dark-mode cockpits and OLED screens without layout shift |
| `Halden Display Dark` | Regular 400, Medium 500, SemiBold 600 | Display + OLED Dark Grade | Night speed readouts, large numerals and headings on OLED |
| `Halden SC` / `Halden SC Dark` | Regular 400, Medium 500, SemiBold 600 | Simplified Chinese, day and OLED night | 27,887 code points per weight, loaded on demand |

## Day and OLED night

White type on dark OLED panels appears optically heavier than the same glyphs set dark-on-light. `Halden Dark` and `Halden Display Dark` thin every stroke by the same physical amount (about 5% of the stem: capitals, lowercase and figures alike) while keeping advance widths and kerning identical to the day cut, so switching between day and night themes produces zero reflow or horizontal jitter.

![Halden dark OLED cockpit specimen and Day versus OLED Night optical comparison](docs/images/day-oled-dark.png)

## Anatomy and OpenType details

- **Open apertures and disambiguated defaults:** double-storey `a` in Text, single-storey `a` in Display, single-story `g`, a restrained bottom hook on `l` and a curved-flag `1` to separate `I / l / 1` in rapid glances, a round-top `3` drawn like its lower bowl, straight-tailed `6` and `9` that stay apart from `8` under OLED bloom, and a closed `4` in every form (tabular, fractions, super- and subscripts).
- **Superellipse dots:** continuous-curvature squircle terminals on `i`, `j`, `.`, and `:` that match automotive cockpit icon geometry.
- **Contextual alignment (`calt`):** colons (`08:45`, `12:54`) and hyphens/en-dashes (`2026-0417`, `08:45–17:30`) automatically center vertically between digits.
- **Tabular figures (`tnum`):** `Halden Display` and `Halden Display Dark` use tabular figures by default, so fixed-length speeds and times retain their widths; use `font-variant-numeric: proportional-nums` for numbers in headings. In `Halden` and `Halden Dark` figures are proportional for text; turn on `font-variant-numeric: tabular-nums` for live values. Every tabular digit shares one advance width; the tabular `1` has the same curved flag as the proportional one, without a foot (the footed straight `1` is in `cv01`).
- **Numbers with units:** Spacing recognizes case-sensitive unit tokens such as `km/h`, `kWh`, `rpm`, `psi` and `bar` in the same shaping run. Short words and AM/PM keep normal spaces. Use the same font and size for automatic unit matching. In `Halden Display` a space after a digit becomes a 0.12 em unit space (`120 km/h`, `21.5 °C`) only when a unit or nothing follows (`14:41 34` and `21.5 · 14:51` keep their spaces); in `Halden` the space narrows to U+202F width when a unit follows (`km`, `m`, `h`, `kW`, `%`, `°` …).
- **Chinese punctuation:** inside Han text the shared characters `“ ” ‘ ’ … · —` switch to their full-width Chinese forms (`locl`), while English text keeps the Latin forms. `、。，：；` sit on the 1 em grid, and the fonts carry `halt` and `chws`, so browsers can compress adjacent punctuation with `text-spacing-trim`.
- **Capital spacing:** capitals next to capitals or figures get 3% more room (2% in Display), so codes, plates and acronyms (`K7XQ2P`, `USB-C`) open up without CSS; mixed-case words are untouched.
- **Text or Display:** use `Halden` up to 39px and `Halden Display` from 40px. SF and Google Sans switch earlier (20 pt and 18 pt), but Halden Display keeps Inter Display's tighter spacing, which reads crowded below 40px.
- **Tabular 1 by context:** a foot-less 1 leaves more air in its tabular cell than other digits, so in tabular figures it leans toward its neighbouring digits inside its own cell (`21.5`, `14:51`, `11:11`). Readouts keep a steady rhythm and every cell keeps its width.
- **Character variants:** `ss01` rounded 6 and 9 · `cv01` straight-flag 1 · `cv02` open 4 · `cv03` curved 6 · `cv04` curved 9 · `cv05` plain l · `cv09` flat-top 3 · `ss09` single-storey a in Text, `cv11` double-storey a, plus Inter's `cv06`–`cv08`, `cv10`, `cv12`–`cv14`. Each shows its name in Figma and other apps.
- **Verified GPOS kerning:** 2,943 glyphs per weight across all 12 static Latin cuts, with restored collision-free kerning shared by each day and night pair.

![Halden glyph anatomy showing open apertures, superellipse dots, contextual colon alignment, and character set](docs/images/anatomy-characters.png)

## Film

[![Halden 1.2.6 film, 22 seconds: a common sans turns into Halden anchor by anchor](media/Halden-1.2.6-Poster.jpg)](media/Halden-1.2.6-Film-22s.mp4)

A 22-second film: a common sans `I l 1` turns into Halden anchor by anchor, the space before `km/h` narrows, and a tabular speed readout holds still while a proportional one jumps.

## Use it

### Web

Load `fonts.css` directly, or copy `webfonts/`, `fonts.css` and `fonts-sc.css` into your project. Every family is split by script (and Chinese by character frequency) with `unicode-range`, so a page downloads only the slices it renders: a Latin-only page needs about 31 KB per weight.

```html
<link rel="stylesheet" href="https://paxton0209.github.io/halden/fonts.css">
<!-- Optional: all 27,887 code points in Halden SC. fonts.css already covers 1,216 Han characters, including the cockpit test phrases. -->
<link rel="stylesheet" href="https://paxton0209.github.io/halden/fonts-sc.css">
```

```css
:root {
  font-family: "Halden", "Halden SC", -apple-system, BlinkMacSystemFont, sans-serif;
  font-feature-settings: "calt" 1, "kern" 1;
  letter-spacing: 0;
  text-autospace: normal;     /* space between Chinese and Latin; Safari needs it set explicitly */
  text-spacing-trim: normal;  /* compress adjacent Chinese punctuation (uses halt / chws) */
}

/* Chinese pages: put Halden SC first so “” … · — take their Chinese forms */
:root:lang(zh) {
  font-family: "Halden SC", "Halden", -apple-system, BlinkMacSystemFont, sans-serif;
}

:root[data-theme="dark"] {
  font-family: "Halden Dark", "Halden SC Dark", -apple-system, sans-serif;
}

.speed-readout,
h1 {
  font-family: "Halden Display", "Halden SC", -apple-system, sans-serif;
  font-variant-numeric: tabular-nums;
}

:root[data-theme="dark"] .speed-readout,
:root[data-theme="dark"] h1 {
  font-family: "Halden Display Dark", "Halden SC Dark", -apple-system, sans-serif;
}
```

### Optional cockpit roles

Load `cockpit.css` after the two font stylesheets. Set `class="halden-cockpit"` and a language on the parent. Use `data-theme="dark"` for the night grade. Apply `hd-speed` to a speed number alone, `hd-clock` or `hd-value` to a live reading, and `hd-id` to alphanumeric IDs. Wrap the number and its unit in `hd-speed-stack` to centre both across digit counts. Add `hd-speed-inline` to the number when its unit follows on the same line. Test each line in its final container.

### Desktop and Figma

Download [Halden.zip](https://github.com/Paxton0209/halden/releases/latest/download/Halden.zip), unzip it, and install the three `Halden-*.ttf` files on macOS or Windows. In Figma, select **Halden** and choose Regular 400, Medium 500, or SemiBold 600. Each weight supports Simplified Chinese, English, and numerals in the same text layer. For Latin headlines and large numerals, install the three additional [Halden Display files](desktop-display/). Use Halden for Chinese. Replace previous weights and reopen Figma.

Turn on tabular figures (Type details › Numbers › Tabular) for clocks and speed readouts.

## Repository contents

| Path | Description |
| --- | --- |
| `ttf/` | Halden desktop font in Regular, Medium, and SemiBold |
| `webfonts/latin/` | WOFF2 slices (by script) for Halden, Display, Dark and Display Dark |
| `webfonts/sc/` | WOFF2 slices (by character frequency) for Halden SC and Halden SC Dark |
| `webfonts/*.woff2` | Unsliced WOFF2 files, kept for projects that reference them directly |
| `fonts.css` | `@font-face` stylesheet: all Latin families plus the most used Chinese slices |
| `fonts-sc.css` | Remaining Chinese slices for full Simplified Chinese coverage |
| `tools/` | Font QA checks run by GitHub Actions on every push |
| `index.html` | Interactive live specimen (cockpit cluster, linked 3-weight tester, OLED split comparator, glyph map) |
| `docs/images/` | Rendered specimen plates used in this README |
| `media/` | Halden 1.2.6 film (`Halden-1.2.6-Film-22s.mp4`) and poster; the v1.1 launch film is kept for reference |
| `FONTLOG.txt` | Parametric optical fitting metrics, build provenance, and changelog |
| `OFL.txt`, `OFL-Source-Han-Sans.txt` | SIL Open Font License 1.1 notices |

## Local preview

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000`. Press `D` on the live specimen to switch between Day (`Halden`) and OLED Night (`Halden Dark`).

## Provenance and license

Licensed under the [SIL Open Font License 1.1](OFL.txt). Free for personal, commercial, web, desktop, and automotive HMI embedding.

Halden is built as an OFL derivative of [Inter](https://github.com/rsms/inter) (original design by Rasmus Andersson), modified by [Paxton Yao](https://github.com/Paxton0209) with parametric optical fitting, default alternate baking, restrained `l`-hook geometry, superellipse dots, OLED dark-grade compensation, and contextual `calt` alignment. Full build details are recorded in [FONTLOG.txt](FONTLOG.txt).

The desktop family preserves the Halden SC outlines used in the specimen and extends its Han coverage with glyphs from [Adobe Source Han Sans CN 2.005](https://github.com/adobe-fonts/source-han-sans/releases/tag/2.005R), fitted to the Halden SC proportions and baseline. [Source Han Sans license](OFL-Source-Han-Sans.txt)

---

## 中文说明

**Halden 是一套面向汽车座舱 HMI 与界面设计的开源无衬线字体，内置深色 OLED 光学补偿版本。** 起因是三件小事：商家发来的密码里分不清大写 I 和小写 l；车机里数字和单位（120 km/h）之间的普通空格太宽，只好拆成两个文本框；开特斯拉时车速一上三位数，因为数字宽窄不一，整串数字会左右跳。找不到一款字体能同时解决，于是和 Claude 一起做了 Halden，把这些处理直接写进字体文件。 目前已用于 [DriveScene Studio](https://www.drivescenestudio.com/)、[Dashline](https://paxton0209.github.io/Dashline/) 与 [Dashnote](https://paxton0209.github.io/dashnote/)。

桌面版将简体中文、英文和数字合在 **Halden** 一个字族里。下载并解压 ZIP 后安装三个 `Halden-*.ttf`，在 Figma 里选 **Halden**，再选 Regular、Medium 或 SemiBold。已装旧版的用户可以替换同名的三个字重，再重开 Figma。 [下载 Halden.zip](https://github.com/Paxton0209/halden/releases/latest/download/Halden.zip)

网站可以按场景选用下列 WOFF2 光学版本。

- **Halden（正文，400 / 500 / 600）** 面向常规界面标签、导航提示与浅色页面，默认 `letter-spacing: 0` 即可保持清晰节奏。
- **Halden Display（展示，400 / 500 / 600）** 面向车速表、大号遥测数字与标题。
- **Halden Dark（深色 OLED 补偿，400 / 500 / 600）** 针对深色屏白字发虚问题，大写、小写、数字统一减薄约 5% 笔画，字宽和字偶距与日间版完全一致，日夜切换时页面零抖动。
- **Halden Display Dark（展示 + 深色补偿，400 / 500 / 600）** 夜间车速表、大号数字与标题。
- **Halden SC / Halden SC Dark（简体中文，400 / 500 / 600）** 每个字重 27,887 个字符（含标点），按字频切片按需加载。`fonts.css` 已含 1,216 个汉字，覆盖仓库中 25 条座舱文案，需要全部汉字时再加 `fonts-sc.css`。

Halden Display 与 Display Dark 默认就是等宽数字，位数相同时车速读数的总宽度保持一致。1 会在自己的格子里向相邻的数字靠拢，21.5、14:51 不会再像“2 1.5”“14:5 1”那样断开，格子宽度不变。从两位变为三位时，可预留三位并右对齐。数字和单位可以写在同一个文字图层里：Display 中数字后的空格自动变成约 0.12 个字宽的窄空格（大字号数字配小字号单位也适用），Halden 中数字后紧跟单位时空格自动变窄。标题里的数字可用 `font-variant-numeric: proportional-nums` 改回比例宽度。正文用的 Halden / Halden Dark 默认比例数字，跳动的数值请开启 `tabular-nums`。数字默认闭口 4、弯旗 1，平顶 3 与直尾 6、9 用于在 OLED 光晕下与 8 区分。

数字和单位之间的窄空格按单位匹配，AM、PM 和普通英文单词保留正常空格。中文排版：在汉字之间，“” ‘’ …… · —— 会自动换成全角中文字形，英文里仍是西文字形；、。，：；回到 1 个字宽的网格；字体带有 `halt` 与 `chws`，浏览器可用 `text-spacing-trim` 压缩相邻标点。中文页面建议把 `Halden SC` 放在字体栈最前（`:root:lang(zh)`），并加上 `text-autospace: normal` 让中英文之间自动留出间距。

正文使用双层 `a`，Display 使用单层 `a`。两者均有单层 `g`、克制底钩 `l`（降低驾驶扫视下 `I / l / 1` 混淆）、超椭圆圆点，以及 `calt` 上下文冒号居中与等宽数字。采用 [SIL Open Font License 1.1](OFL.txt) 协议，可免费用于个人、商业、网页、桌面与车载 HMI 嵌入。
