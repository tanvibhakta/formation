"""Put files from the NSFW review folder back where they came from.

Usage:
  uv run restore_flagged.py --list ~/Downloads/restore-list.txt   (from review.html)
  uv run restore_flagged.py "Google Photos/Photos from 2020/IMG_1.jpg" ...
  uv run restore_flagged.py --all
  add --dry-run to see what would happen

Paths can be relative to the review folder, or absolute (in the review folder
or in Takeout). Each file goes back to its original path with its .json, and
the manifest marks it "restored", so move_flagged.py won't flag it (or a copy
of it from another album) again. A .json that was copied, not moved, is left
in the review folder: the original never left Takeout.
"""

import argparse
import shutil
import time
from pathlib import Path

from nsfw_lib import MANIFEST_CSV, MANIFEST_FIELDS, REVIEW_DIR, TAKEOUT, read_csv, write_csv_atomic, write_review_page


def rel_of(p: str):
    path = Path(p).expanduser()
    for base in (REVIEW_DIR, TAKEOUT):
        try:
            return str(path.relative_to(base))
        except ValueError:
            pass
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--list", type=Path, help="file with one path per line")
    ap.add_argument("--all", action="store_true", help="restore everything still in the review folder")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    wanted = {rel_of(p) for p in args.paths}
    if args.list:
        wanted |= {rel_of(line.strip()) for line in args.list.read_text().splitlines() if line.strip()}
    if not wanted and not args.all:
        ap.error("give paths, --list or --all")

    manifest = read_csv(MANIFEST_CSV, MANIFEST_FIELDS)
    by_rel = {str(Path(m["review"]).relative_to(REVIEW_DIR)): m for m in manifest if m["status"] == "moved"}
    targets = list(by_rel.values()) if args.all else [by_rel[w] for w in wanted if w in by_rel]
    for w in sorted(wanted - set(by_rel)):
        print(f"not in the review folder (per manifest): {w}")

    now, done = time.strftime("%Y-%m-%dT%H:%M:%S"), 0
    for m in targets:
        src, dst = Path(m["review"]), Path(m["original"])
        if not src.exists():
            print(f"missing from review folder, skipped: {src}")
            continue
        if dst.exists():
            print(f"something already at the original path, skipped: {dst}")
            continue
        print(f"restore {dst.relative_to(TAKEOUT)}")
        if args.dry_run:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, dst)
        if m["json_action"] == "moved" and m["json_review"]:
            js, jd = Path(m["json_review"]), Path(m["json_original"])
            if js.exists() and not jd.exists():
                shutil.move(js, jd)
        m.update(status="restored", restored_at=now)
        done += 1

    if args.dry_run:
        print("dry run: nothing changed")
        return
    write_csv_atomic(MANIFEST_CSV, MANIFEST_FIELDS, manifest)
    page = write_review_page(manifest, Path(__file__).resolve().parent)
    left = sum(1 for m in manifest if m["status"] == "moved")
    print(f"restored {done}; {left} files still awaiting review: {page}")


if __name__ == "__main__":
    main()
