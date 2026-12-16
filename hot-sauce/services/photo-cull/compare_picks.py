"""Compare the culling tools' picks on the trial sample, burst group by group.

Usage: uv run compare_picks.py TRIAL_DIR [--sheets N]

TRIAL_DIR is build_trial_sample.py's OUT_DIR: manifest.csv plus one folder per
tool. Each tool writes its decisions as XMP, embedded or in a sidecar
(IMG.xmp or IMG.jpg.xmp). The tools disagree on fields: digiKam has
digiKam:PickLabel (1 rejected, 2 pending, 3 accepted) and digiKam:ColorLabel;
Lightroom-style tools use xmp:Rating (-1 = reject) and xmp:Label (colour name).
So this script reads every XMP field, keeps only those that differ from the
original photo, and maps them to keep / reject / unsure.

Writes TRIAL_DIR/compare/decisions.csv (one row per file x tool, with the raw
changed fields) and, for the N largest burst groups, a contact sheet
TRIAL_DIR/compare/group-<id>.jpg: each frame with every tool's verdict under it.
"""

import argparse
import csv
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

TOOLS = ["excire", "aftershoot", "digikam"]
THUMB = 360
COLOURS = {"keep": (46, 160, 67), "reject": (207, 34, 46), "unsure": (130, 130, 130)}


def xmp_fields(folder: Path) -> dict[str, dict]:
    """{image name: {XMP field: value}} for every image in folder, sidecars merged in."""
    out = subprocess.run(
        ["exiftool", "-j", "-n", "-G1", "-XMP:all", "-ext", "jpg", "-ext", "jpeg",
         "-ext", "heic", "-ext", "xmp", str(folder)],
        capture_output=True, text=True, check=False,
    ).stdout
    fields = defaultdict(dict)
    for rec in json.loads(out or "[]"):
        src = Path(rec.pop("SourceFile"))
        if src.suffix.lower() == ".xmp":
            # IMG_1.jpg.xmp (digiKam, Excire) or IMG_1.xmp (Lightroom style)
            stem = src.name[: -len(".xmp")]
            matches = [p.name for p in folder.iterdir() if p.name == stem or p.stem == stem]
            if not matches:
                continue
            name = next((m for m in matches if m == stem), matches[0])
        else:
            name = src.name
        fields[name].update(rec)
    return fields


# Sidecars mirror the camera's EXIF into XMP and stamp their own dates and
# toolkit; none of that is a culling decision.
NOISE_GROUPS = {"XMP-exif", "XMP-exifEX", "XMP-tiff", "XMP-x", "XMP-aux", "XMP-xmpMM"}
NOISE_FIELDS = {"CreateDate", "ModifyDate", "MetadataDate", "CreatorTool", "DateCreated"}


def noise(key: str) -> bool:
    group, _, name = key.partition(":")
    return group in NOISE_GROUPS or name in NOISE_FIELDS


def verdict(changed: dict) -> str:
    """Map whatever a tool wrote to keep / reject / unsure."""
    get = lambda suffix: next((v for k, v in changed.items() if k.split(":")[-1] == suffix), None)
    pick, rating, label = get("PickLabel"), get("Rating"), get("Label")
    if pick == 1 or rating == -1 or (isinstance(label, str) and label.lower() in {"reject", "rejected"}):
        return "reject"
    if pick == 3 or (isinstance(rating, (int, float)) and rating >= 1):
        return "keep"
    return "unsure"


def short(changed: dict) -> str:
    """Compact text of the fields a tool changed, for the contact sheet."""
    parts = []
    for k, v in changed.items():
        name = k.split(":")[-1]
        if name in {"Rating", "PickLabel", "ColorLabel", "Label", "Pick", "Urgency"}:
            parts.append(f"{name[:4]}={v}")
    return " ".join(parts)


def contact_sheet(group: str, frames: list[str], trial: Path, rows: dict, out: Path) -> None:
    font = ImageFont.load_default(size=18)
    line_h, pad = 24, 10
    w = len(frames) * (THUMB + pad) + pad
    h = THUMB + pad * 2 + line_h * (len(TOOLS) + 1)
    sheet = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(sheet)
    for i, name in enumerate(frames):
        x = pad + i * (THUMB + pad)
        with Image.open(trial / TOOLS[0] / name) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((THUMB, THUMB))
            sheet.paste(img, (x + (THUMB - img.width) // 2, pad + (THUMB - img.height) // 2))
        y = THUMB + pad * 2
        draw.text((x, y), f"{i + 1}. {name[-22:]}", fill="black", font=font)
        for j, tool in enumerate(TOOLS):
            v, detail = rows[(name, tool)]
            draw.text((x, y + line_h * (j + 1)), f"{tool[:2].upper()} {v} {detail}"[:34],
                      fill=COLOURS[v], font=font)
    sheet.save(out / f"group-{group}.jpg", quality=85)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("trial", type=Path)
    ap.add_argument("--sheets", type=int, default=10)
    args = ap.parse_args()

    with open(args.trial / "manifest.csv") as f:
        manifest = list(csv.DictReader(f))
    original = {}
    for m in manifest:
        src = Path(m["source"])
        original.setdefault(src.parent, set()).add(m["file"])
    base_fields = {}
    for folder in original:
        for name, rec in xmp_fields(folder).items():
            base_fields[name] = rec

    out = args.trial / "compare"
    out.mkdir(exist_ok=True)
    rows = {}
    with open(out / "decisions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "category", "group", "tool", "verdict", "changed_fields"])
        for tool in TOOLS:
            fields = xmp_fields(args.trial / tool)
            for m in manifest:
                src_name = Path(m["source"]).name
                before = base_fields.get(src_name, {})
                after = fields.get(m["file"], {})
                changed = {k: v for k, v in after.items() if before.get(k) != v and not noise(k)}
                v = verdict(changed)
                rows[(m["file"], tool)] = (v, short(changed))
                w.writerow([m["file"], m["category"], m["group"], tool, v, json.dumps(changed)])

    groups = defaultdict(list)
    for m in manifest:
        if m["group"]:
            groups[m["group"]].append(m["file"])
    biggest = sorted(groups, key=lambda g: -len(groups[g]))[: args.sheets]
    for g in sorted(biggest):
        contact_sheet(g, groups[g], args.trial, rows, out)

    tally = defaultdict(lambda: defaultdict(int))
    for (name, tool), (v, _) in rows.items():
        tally[tool][v] += 1
    for tool in TOOLS:
        print(f"{tool:11s} " + " ".join(f"{k}={tally[tool][k]}" for k in COLOURS))
    print(f"contact sheets for {len(biggest)} groups -> {out}")


if __name__ == "__main__":
    main()
