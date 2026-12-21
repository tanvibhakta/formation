"""Extract one Google Takeout zip, verify every file, then optionally delete the zip.

Usage: python3 -I extract_chunk.py TAKEOUT.zip [DEST] [--delete]
DEST defaults to ~/Pictures; the zip's own Takeout/ folder lands inside it, so
every chunk merges into one ~/Pictures/Takeout tree.

Why not /usr/bin/unzip: macOS unzip fails on non-ASCII album names over a
non-login shell ("Pepper 🌶️": "Illegal byte sequence") and reports success for
the rest. zipfile handles UTF-8 names and Zip64 (chunks are ~53 GB).

Re-runnable: files already present at the right size are skipped, so it also
finishes a partial extraction. --delete removes the zip only after every entry
is on disk at its recorded size; Google Photos keeps the originals, so the zip
can be re-downloaded from Takeout if needed.
"""

import sys
import zipfile
from pathlib import Path


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--delete"]
    delete = "--delete" in sys.argv[1:]
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    zip_path = Path(args[0]).expanduser()
    dest = Path(args[1] if len(args) > 1 else "~/Pictures").expanduser()

    with zipfile.ZipFile(zip_path) as zf:
        entries = [i for i in zf.infolist() if not i.is_dir()]
        extracted = skipped = 0
        for info in entries:
            target = dest / info.filename
            if not target.resolve().is_relative_to(dest.resolve()):
                print(f"refusing path outside {dest}: {info.filename}", file=sys.stderr)
                return 1
            if target.is_file() and target.stat().st_size == info.file_size:
                skipped += 1
                continue
            zf.extract(info, dest)
            extracted += 1

        missing = [
            i.filename
            for i in entries
            if not ((dest / i.filename).is_file() and (dest / i.filename).stat().st_size == i.file_size)
        ]

    print(f"{zip_path.name}: {len(entries)} files; extracted {extracted}, already present {skipped}")
    if missing:
        print(f"NOT VERIFIED: {len(missing)} missing or wrong size, e.g. {missing[:3]}; zip kept")
        return 1
    print(f"VERIFIED {len(entries)}/{len(entries)} files under {dest / 'Takeout'}")
    if delete:
        zip_path.unlink()
        print(f"DELETED {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
