"""List a Takeout chunk's videos biggest first, to triage where the space goes.

Usage: uv run video_triage.py TAKEOUT_DIR [OUT_CSV] [--top N]

Reads only the "Photos from YYYY" folders (album folders repeat the same
files). Writes OUT_CSV (default: video-triage.csv beside TAKEOUT_DIR) with
size, duration, resolution, date and path for every video, biggest first, and
prints how much of the chunk the videos take and the top N.

Pixel "motion photos" (MVIMG_/PXL_...MP.jpg) embed a short clip inside the JPG;
Takeout also exports some as a separate .MP file. Those .MP files are listed
too: they are usually the cheapest space to reclaim.
"""

import argparse
import csv
import json
import subprocess
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".3gp", ".mkv", ".avi", ".mp"}


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("takeout", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()
    out = args.out or args.takeout.parent / "video-triage.csv"

    year_dirs = [d for d in args.takeout.rglob("Photos from *") if d.is_dir()]
    all_files = [p for d in year_dirs for p in d.iterdir() if p.is_file() and p.suffix.lower() != ".json"]
    videos = [p for p in all_files if p.suffix.lower() in VIDEO_EXT]
    total = sum(p.stat().st_size for p in all_files)

    meta = {}
    if videos:
        res = subprocess.run(
            ["exiftool", "-j", "-n", "-Duration", "-ImageWidth", "-ImageHeight", "-CreateDate", "-@", "-"],
            input="\n".join(map(str, videos)), capture_output=True, text=True, check=False,
        )
        meta = {r["SourceFile"]: r for r in json.loads(res.stdout or "[]")}

    rows = []
    for p in videos:
        m = meta.get(str(p), {})
        rows.append({
            "size_mb": round(p.stat().st_size / 2**20, 1),
            "duration_s": round(float(m.get("Duration") or 0), 1),
            "resolution": f"{m.get('ImageWidth', '?')}x{m.get('ImageHeight', '?')}",
            "created": str(m.get("CreateDate", "")),
            "path": str(p),
        })
    rows.sort(key=lambda r: -r["size_mb"])
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["path"])
        w.writeheader()
        w.writerows(rows)

    vbytes = sum(p.stat().st_size for p in videos)
    print(f"{len(videos)} videos, {human(vbytes)} of {human(total)} ({100 * vbytes / max(total, 1):.0f}%) in this chunk")
    for n in (10, 50, 100):
        top = sum(r["size_mb"] for r in rows[:n]) * 2**20
        print(f"  biggest {n:>3}: {human(top)} ({100 * top / max(vbytes, 1):.0f}% of video space)")
    mp = [r for r in rows if r["path"].lower().endswith(".mp")]
    print(f"  motion-photo .MP clips: {len(mp)}, {human(sum(r['size_mb'] for r in mp) * 2**20)}")
    print(f"top {args.top}:")
    for r in rows[: args.top]:
        print(f"  {r['size_mb']:>8} MB {r['duration_s']:>7} s {r['resolution']:>10} {r['created'][:10]} {Path(r['path']).name}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
