"""Build a ~400-photo sample for trialling culling tools side by side.

Usage: uv run build_trial_sample.py TAKEOUT_DIR OUT_DIR [--seed N]

Reads only the "Photos from YYYY" folders (album folders repeat the same files)
and picks:
  - burst groups: runs of 3+ photos taken <=10 s apart, from the most
    burst-heavy days first (~260 frames);
  - the blurriest and darkest singles (~50 each), by edge variance and mean
    brightness on a downscaled greyscale copy;
  - random singles as a control (~40).

It copies them as APFS clones (`cp -c`, no extra disk space) into
OUT_DIR/{excire,aftershoot,digikam}/, because each tool writes its own XMP picks
and would overwrite the others'. OUT_DIR/manifest.csv records every file's
category, burst group, timestamp and scores; compare_picks.py reads it.
"""

import argparse
import csv
import json
import random
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat
from pillow_heif import register_heif_opener

register_heif_opener()

TOOLS = ["excire", "aftershoot", "digikam"]
NSFW_MANIFEST = Path.home() / "Pictures" / "_review-nsfw" / "manifest.csv"
# In chunk 1's first sample, 28 of 401 photos scored >= 25% of a threshold (none
# over). Leaving them out costs the trial nothing.
NSFW_MARGIN = 0.25
IMAGE_EXT = {".jpg", ".jpeg", ".heic"}
# Chunk 1 (8,306 photos) has only 27 runs <=2 s apart (true bursts), but 241
# runs (852 frames) <=10 s apart: phone shots of one scene, re-framed or waiting
# for a smile. Those series are what culling is mostly about here.
BURST_GAP_S = 10.0
BURST_MIN, BURST_MAX = 3, 15
TARGET_BURST, TARGET_BLUR, TARGET_DARK, TARGET_RANDOM = 260, 50, 50, 40

# PXL_20201019_090518994.jpg, IMG_20200903_115435.jpg, ..._BURST20200301023010026_COVER.jpg
NAME_TS = re.compile(r"(?:BURST|_)(20\d{6})_?(\d{6})(\d{3})?")
EXIF_DTO, EXIF_SUBSEC, EXIF_IFD = 0x9003, 0x9291, 0x8769


def taken_at(path: Path, img: Image.Image) -> datetime | None:
    """EXIF DateTimeOriginal (+SubSec) first, then the timestamp in the name."""
    try:
        ifd = img.getexif().get_ifd(EXIF_IFD)
        dto = ifd.get(EXIF_DTO)
        if dto:
            sub = str(ifd.get(EXIF_SUBSEC, "0")).strip() or "0"
            return datetime.strptime(f"{dto}.{sub[:6]}", "%Y:%m:%d %H:%M:%S.%f")
    except (ValueError, TypeError, KeyError):
        pass
    m = NAME_TS.search(path.name)
    if m:
        ms = m.group(3) or "000"
        try:
            return datetime.strptime(f"{m.group(1)}{m.group(2)}{ms}", "%Y%m%d%H%M%S%f")
        except ValueError:
            return None
    return None


def scores(img: Image.Image) -> tuple[float, float]:
    """(sharpness, brightness). Sharpness: variance of a Laplacian on a ~512 px greyscale copy."""
    if img.format == "JPEG":
        img.draft("L", (512, 512))  # decode at 1/2..1/8 scale: much faster
    grey = img.convert("L")
    grey.thumbnail((512, 512))
    lap = grey.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128))
    return ImageStat.Stat(lap).var[0], ImageStat.Stat(grey).mean[0]


def scan(takeout: Path) -> list[dict]:
    seen, rows = set(), []
    files = [
        p for p in sorted(takeout.rglob("*"))
        if p.suffix.lower() in IMAGE_EXT and p.parent.name.startswith("Photos from ")
    ]
    for i, path in enumerate(files, 1):
        key = (path.name, path.stat().st_size)
        if key in seen:
            continue
        seen.add(key)
        try:
            with Image.open(path) as img:
                ts = taken_at(path, img)
                sharp, bright = scores(img)
        except Exception as e:  # corrupt or odd files: skip, don't abort the scan
            print(f"skip {path}: {e}", file=sys.stderr)
            continue
        rows.append({"path": path, "ts": ts, "sharp": sharp, "bright": bright})
        if i % 500 == 0:
            print(f"scanned {i}/{len(files)}", file=sys.stderr)
    return rows


def nsfw_near_misses(takeout: Path) -> set[str]:
    """Absolute paths of photos that scored >= NSFW_MARGIN of either NSFW threshold.

    The NSFW pass moves only files over the thresholds; this keeps the ones that
    came close out of a sample that gets shown side by side.
    """
    state = Path.home() / "Pictures" / "_photo-cull"
    th = json.loads((state / "nsfw-thresholds.json").read_text())
    root = takeout.resolve()
    while root.name != "Takeout" and root != root.parent:
        root = root.parent  # scores are keyed relative to the Takeout folder
    near = set()
    with open(state / "nsfw-scores.csv") as f:
        for r in csv.DictReader(f):
            ratio = max(float(r["freepik"] or 0) / th["freepik"], float(r["falconsai"] or 0) / th["falconsai"])
            if ratio >= NSFW_MARGIN:
                near.add(str(root / r["path"]))
    return near


def burst_groups(rows: list[dict]) -> list[list[dict]]:
    timed = sorted((r for r in rows if r["ts"]), key=lambda r: r["ts"])
    groups, cur = [], []
    for r in timed:
        if cur and (r["ts"] - cur[-1]["ts"]).total_seconds() > BURST_GAP_S:
            groups.append(cur)
            cur = []
        cur.append(r)
    groups.append(cur)
    return [g[:BURST_MAX] for g in groups if len(g) >= BURST_MIN]


def pick(rows: list[dict], rng: random.Random) -> list[dict]:
    groups = burst_groups(rows)
    per_day = defaultdict(int)
    for g in groups:
        per_day[g[0]["ts"].date()] += len(g)
    # Long series (6+ frames) first: they test a culler hardest and are rare
    # (chunk 1 had 8, all removed by the NSFW pass, leaving 3-5 frame series).
    # Then the most burst-heavy days, groups in time order.
    groups.sort(key=lambda g: (len(g) < 6, -per_day[g[0]["ts"].date()], g[0]["ts"]))

    chosen, n = [], 0
    for gid, g in enumerate(groups):
        if n >= TARGET_BURST:
            break
        for r in g:
            r.update(category="burst", group=f"b{gid:03d}")
        chosen.extend(g)
        n += len(g)

    used = {id(r) for r in chosen}
    singles = [r for r in rows if id(r) not in used]
    for category, key, count in (("blurry", "sharp", TARGET_BLUR), ("dark", "bright", TARGET_DARK)):
        singles.sort(key=lambda r: r[key])
        for r in singles[:count]:
            r.update(category=category, group="")
            chosen.append(r)
        singles = singles[count:]
    for r in rng.sample(singles, min(TARGET_RANDOM, len(singles))):
        r.update(category="random", group="")
        chosen.append(r)
    return chosen


def copy_out(chosen: list[dict], out: Path) -> None:
    for tool in TOOLS:
        (out / tool).mkdir(parents=True, exist_ok=False)
    names = set()
    with open(out / "manifest.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "category", "group", "taken_at", "sharpness", "brightness", "source"])
        for r in sorted(chosen, key=lambda r: (r["ts"] or datetime.min, r["path"].name)):
            name = r["path"].name
            stem, ext, k = r["path"].stem, r["path"].suffix, 1
            while name in names:
                name = f"{stem}_{k}{ext}"
                k += 1
            names.add(name)
            for tool in TOOLS:
                # -c: APFS clone, so three copies cost no disk until a tool rewrites a file.
                subprocess.run(["cp", "-c", "-p", str(r["path"]), str(out / tool / name)], check=True)
            w.writerow([
                name, r["category"], r["group"], r["ts"].isoformat() if r["ts"] else "",
                f"{r['sharp']:.1f}", f"{r['bright']:.1f}", str(r["path"]),
            ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("takeout", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip-nsfw-check", action="store_true",
                    help="run before the NSFW pass (only for testing; never show the output)")
    args = ap.parse_args()

    # The sample gets copied into three apps and shown side by side, so private
    # photos must already be out. move_flagged.py writes this manifest.
    if not NSFW_MANIFEST.exists() and not args.skip_nsfw_check:
        sys.exit(f"No {NSFW_MANIFEST}: run the NSFW pass (move_flagged.py) on this chunk first.")

    rows = scan(args.takeout)
    near = nsfw_near_misses(args.takeout)
    before = len(rows)
    rows = [r for r in rows if str(r["path"].resolve()) not in near]
    print(f"left out {before - len(rows)} photos within {NSFW_MARGIN:.0%} of an NSFW threshold", file=sys.stderr)
    chosen = pick(rows, random.Random(args.seed))
    copy_out(chosen, args.out)
    counts = defaultdict(int)
    for r in chosen:
        counts[r["category"]] += 1
    groups = len({r["group"] for r in chosen if r["group"]})
    print(f"{len(chosen)} photos from {len(rows)} scanned: {dict(counts)}, {groups} burst groups -> {args.out}")


if __name__ == "__main__":
    main()
