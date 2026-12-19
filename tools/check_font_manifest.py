#!/usr/bin/env python3
"""Cross-check published slices against both CSS manifests, without reading outlines.

Run python3 tools/check_font_manifest.py from the checkout. The unsliced
webfonts/*.woff2 downloads are deliberately outside this inventory.
"""
from pathlib import Path
import re
import sys

from check_fonts import (ROOT, CssError, local_font_path, parse_family,
                         parse_font_faces, parse_src, parse_weight)

FAMILIES = {
    "latin": ("Halden", "Halden Dark", "Halden Display", "Halden Display Dark"),
    "sc": ("Halden SC", "Halden SC Dark"),
}
WEIGHTS = {"Regular": 400, "Medium": 500, "SemiBold": 600}


def expected(path):
    group = path.parent.name
    match = re.fullmatch(r"([A-Za-z]+)-([A-Za-z]+)\.([a-z0-9-]+)\.woff2", path.name)
    if not match:
        raise ValueError(f"unexpected {group} slice name: {path.name}")
    family, weight, part = match.groups()
    names = {name.replace(" ", ""): name for name in FAMILIES[group]}
    valid_part = re.fullmatch(r"0|[1-9][0-9]*" if group == "sc" else r"[a-z][a-z0-9-]*", part)
    if family not in names or weight not in WEIGHTS or not valid_part:
        raise ValueError(f"unexpected {group} slice name: {path.name}")
    sheet = "fonts-sc.css" if group == "sc" and part not in ("0", "1") else "fonts.css"
    return sheet, names[family], WEIGHTS[weight]


def audit(root):
    root = Path(root).resolve()
    errors, inventory, seen = [], {}, {}
    for group in FAMILIES:
        directory = root / "webfonts" / group
        paths = sorted(p for p in directory.glob("*.woff2") if p.is_file())
        if not paths:
            errors.append(f"{group}: no slices found")
        for path in paths:
            try:
                inventory[path] = expected(path)
            except ValueError as exc:
                errors.append(str(exc))

    for sheet in ("fonts.css", "fonts-sc.css"):
        try:
            faces, problems = parse_font_faces((root / sheet).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, CssError) as exc:
            errors.append(f"{sheet}: {exc}")
            continue
        errors.extend(f"{sheet}:{line}: {msg}" for line, msg in problems)
        for line, declarations in faces:
            if declarations is None:
                continue
            where = f"{sheet}:{line}"
            values = {}
            for name, value, _ in declarations:
                if name in values and name in ("src", "font-family", "font-weight"):
                    errors.append(f"{where}: duplicate {name}")
                values[name] = value
            try:
                family = parse_family(values["font-family"])
                weight = parse_weight(values["font-weight"])
                urls = parse_src(values["src"])
            except (KeyError, ValueError) as exc:
                errors.append(f"{where}: invalid descriptor {exc}")
                continue
            for url in urls:
                try:
                    path = Path(local_font_path(url, str(root)))
                except ValueError as exc:
                    errors.append(f"{where}: {exc}")
                    continue
                if path not in inventory:
                    errors.append(f"{where}: unknown slice {url}")
                    continue
                if path in seen:
                    errors.append(f"{where}: duplicate {path.name}, first at {seen[path]}")
                else:
                    seen[path] = where
                want = inventory[path]
                if (sheet, family, weight) != want:
                    errors.append(f"{where}: {path.name} has {family} {weight}, expected {want[0]} {want[1]} {want[2]}")
    for path in inventory:
        if path not in seen:
            errors.append(f"unreferenced: {path.relative_to(root)}")
    return len(inventory), errors


if __name__ == "__main__":
    count, findings = audit(ROOT)
    for finding in findings:
        print(finding, file=sys.stderr)
    print(f"Checked {count} slices, {len(findings)} problem(s)")
    sys.exit(int(bool(findings)))
