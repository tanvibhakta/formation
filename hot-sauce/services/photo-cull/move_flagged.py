"""Move every file over the NSFW thresholds, with its Takeout .json, to the review folder.

Usage: uv run move_flagged.py [--freepik A --falconsai B] [--dry-run]

A file is flagged if Freepik >= A OR Falconsai >= B. The thresholds are saved
to ~/Pictures/_photo-cull/nsfw-thresholds.json the first time, so later runs
(chunks 2-6) need no flags. Run scan_nsfw.py first.

Each flagged file moves from ~/Pictures/Takeout/<rel> to
~/Pictures/_review-nsfw/<rel>, keeping its folder. Its .json moves with it, or
is copied when another file that stays (e.g. the unedited original of an
"-edited" photo) uses the same .json. Takeout often splits a photo and its
.json across zips, so each run also collects .json files that arrived after
their photo was moved. Every move is recorded in
~/Pictures/_review-nsfw/manifest.csv, and review.html is regenerated.

Skipped: files already put back with restore_flagged.py, and any copy of one
(same bytes), so a photo you marked fine isn't flagged again from another album.
Nothing is deleted.
"""

import argparse
import os
import shutil
import time
from pathlib import Path

from nsfw_lib import (
    MANIFEST_CSV,
    MANIFEST_FIELDS,
    REVIEW_DIR,
    TAKEOUT,
    find_json,
    flagged,
    latest_scores,
    load_thresholds,
    read_csv,
    save_thresholds,
    write_csv_atomic,
    write_review_page,
)


def json_owners(directory: Path, cache: dict):
    """Map each .json in a folder to the media files there that use it."""
    if directory not in cache:
        owners = {}
        for entry in os.scandir(directory):
            if entry.is_file() and not entry.name.endswith(".json") and not entry.name.startswith("."):
                j = find_json(Path(entry.path))
                if j:
                    owners.setdefault(j, set()).add(Path(entry.path))
        cache[directory] = owners
    return cache[directory]


def place_json(media_src: Path, json_src: Path, json_dst: Path, moving: set, cache: dict, dry: bool):
    """Move the json unless a file that stays behind also uses it; then copy."""
    others = json_owners(json_src.parent, cache).get(json_src, set()) - {media_src}
    staying = [o for o in others if o not in moving and o.exists()]
    if json_dst.exists():
        return "moved"  # an earlier copy of this photo already brought it
    if not dry:
        json_dst.parent.mkdir(parents=True, exist_ok=True)
        if staying:
            shutil.copy2(json_src, json_dst)
        else:
            shutil.move(json_src, json_dst)
    return "copied" if staying else "moved"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--freepik", type=float, help="flag if Freepik's NSFW score >= this")
    ap.add_argument("--falconsai", type=float, help="flag if Falconsai's NSFW score >= this")
    ap.add_argument("--dry-run", action="store_true", help="list what would move, change nothing")
    args = ap.parse_args()

    fp_t, fa_t = load_thresholds(args.freepik, args.falconsai)
    if not args.dry_run and (args.freepik is not None or args.falconsai is not None):
        save_thresholds(fp_t, fa_t)
    root, review = TAKEOUT, REVIEW_DIR
    manifest = read_csv(MANIFEST_CSV, MANIFEST_FIELDS)
    restored_sha1 = {m["sha1"] for m in manifest if m["status"] == "restored" and m["sha1"]}
    restored_paths = {m["original"] for m in manifest if m["status"] == "restored"}

    todo = []
    for r in latest_scores():
        src = root / r["path"]
        if not flagged(r, fp_t, fa_t) or not src.exists():
            continue
        if r["sha1"] in restored_sha1 or str(src) in restored_paths:
            continue
        if str(src.stat().st_size) != r["size"]:
            # Usually XMP ratings/keywords written into the file after scoring:
            # same pixels, so the score still holds and the file still moves.
            print(f"note: size changed since scored, moving anyway: {r['path']}")
        todo.append(r)
    moving = {root / r["path"] for r in todo}
    print(f"thresholds: freepik >= {fp_t}, falconsai >= {fa_t}; {len(todo)} files to move")

    cache, now = {}, time.strftime("%Y-%m-%dT%H:%M:%S")
    n_json = {"moved": 0, "copied": 0, "none": 0}
    # Look up every json before moving anything: two flagged files can share one
    # (IMG.jpg and IMG-edited.jpg), and the first move would hide it from the second.
    jsons = {r["path"]: find_json(root / r["path"]) for r in todo}
    for r in todo:
        src, dst = root / r["path"], review / r["path"]
        # Re-extracting a chunk brings back files already moved; the copy still
        # goes to review (as "name (2).jpg") so nothing flagged stays in Takeout.
        n = 2
        while dst.exists():
            dst = (review / r["path"]).with_stem(f"{Path(r['path']).stem} ({n})")
            n += 1
        j = jsons[r["path"]]
        jdst = review / j.relative_to(root) if j else None
        action = place_json(src, j, jdst, moving, cache, args.dry_run) if j else "none"
        n_json[action] += 1
        if args.dry_run:
            print(f"  {float(r['freepik']):.3f} {float(r['falconsai']):.3f}  {r['path']}  (json: {action})")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, dst)
        manifest.append({
            "status": "moved", "original": str(src), "review": str(dst), "kind": r["kind"],
            "freepik": r["freepik"], "falconsai": r["falconsai"], "fp_t": r["fp_t"], "fa_t": r["fa_t"],
            "sha1": r["sha1"], "json_original": str(j) if j else "", "json_review": str(jdst) if j else "",
            "json_action": action, "moved_at": now, "restored_at": "",
        })

    # .json files that arrived (in a later chunk) after their photo moved.
    late = 0
    for m in manifest:
        if m["status"] != "moved" or m["json_original"]:
            continue
        j = find_json(Path(m["original"]))
        if not j:
            continue
        jdst = review / j.relative_to(root)
        action = place_json(Path(m["original"]), j, jdst, set(), cache, args.dry_run)
        late += 1
        if args.dry_run:
            print(f"  late json ({action}): {j.relative_to(root)}")
            continue
        m.update(json_original=str(j), json_review=str(jdst), json_action=action)

    if args.dry_run:
        print(f"dry run: json moved {n_json['moved']}, copied {n_json['copied']}, none {n_json['none']}; "
              f"late json {late}. Nothing changed.")
        return
    write_csv_atomic(MANIFEST_CSV, MANIFEST_FIELDS, manifest)
    page = write_review_page(manifest, Path(__file__).resolve().parent)
    still = sum(1 for m in manifest if m["status"] == "moved")
    print(f"moved {len(todo)} files (json moved {n_json['moved']}, copied {n_json['copied']}, "
          f"none in this chunk {n_json['none']}); late json picked up: {late}")
    print(f"{still} files now awaiting review: {page}")


if __name__ == "__main__":
    main()
