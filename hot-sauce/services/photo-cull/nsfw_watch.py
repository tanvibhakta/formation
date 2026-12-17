"""Run the NSFW pass on each Takeout chunk as it finishes downloading.

Usage (on the machine with the photos, from this folder):
  nohup caffeinate -is .venv/bin/python nsfw_watch.py --extract >> ~/Pictures/_photo-cull/watch.log 2>&1 &

Every --interval seconds:
1. With --extract: for each finished ~/Downloads/takeout-*.zip (Chrome names
   partial downloads "*.crdownload", so a .zip is complete) that holds Google
   Photos, one at a time, run extract_chunk.py --delete. It waits while free
   space is below the zip's unpacked size plus --min-free-gb, skips zips with
   no "Google Photos/" folder (e.g. a Timeline export), and leaves a zip that
   fails verification alone until it changes.
2. Run scan_nsfw.py (a no-op when nothing is new), then move_flagged.py with the
   saved thresholds whenever something was scored or extracted.
It does nothing while another extract_chunk.py is running, so it can share the
Downloads folder with a person or session extracting by hand. caffeinate keeps
the Mac awake on power while it runs. Stop it with: pkill -f nsfw_watch.py
"""

import argparse
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PICTURES = Path.home() / "Pictures"


def log(msg):
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}", flush=True)


def busy():
    """Someone else is extracting: never scan or move half a chunk."""
    out = subprocess.run(["pgrep", "-f", r"extract_chunk\.py|unzip .*Takeout"], capture_output=True, text=True)
    return bool(out.stdout.strip())


def photos_zip(z: Path):
    with zipfile.ZipFile(z) as zf:
        infos = zf.infolist()
    if not any(i.filename.startswith("Takeout/Google Photos/") for i in infos):
        return None
    return sum(i.file_size for i in infos)


def run(cmd):
    out = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    for line in (out.stdout + out.stderr).splitlines():
        if line.strip() and "Warning" not in line and "Loading weights" not in line and "torchvision" not in line:
            log(f"  {line}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extract", action="store_true", help="also extract finished Takeout zips")
    ap.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    ap.add_argument("--interval", type=int, default=120, help="seconds between checks")
    ap.add_argument("--min-free-gb", type=float, default=20)
    ap.add_argument("--once", action="store_true", help="one pass, then exit (for testing)")
    ap.add_argument("--skip-known-paths", action="store_true",
                    help="pass to scan_nsfw.py: don't re-score files whose only change is written metadata")
    args = ap.parse_args()
    py = sys.executable
    # One watcher at a time: two once ran side by side, one extracting a chunk
    # while the other scanned, and stopping one stopped both.
    import fcntl

    lock_path = PICTURES / "_photo-cull" / "watch.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = open(lock_path, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(f"another nsfw_watch.py is running (lock: {lock_path})")
    log(f"watching {args.downloads} (extract={args.extract}) every {args.interval}s")

    ignored = {}  # zip path -> (size, mtime) when it was skipped or failed
    waiting_logged = set()
    while True:
        extracted = False
        if busy():
            time.sleep(args.interval)
            continue
        if args.extract:
            for z in sorted(args.downloads.glob("takeout-*.zip")):
                st = z.stat()
                if ignored.get(z) == (st.st_size, st.st_mtime):
                    continue
                try:
                    need = photos_zip(z)
                except zipfile.BadZipFile as e:
                    log(f"unreadable zip, leaving it: {z.name} ({e})")
                    ignored[z] = (st.st_size, st.st_mtime)
                    continue
                if need is None:
                    log(f"no Google Photos in {z.name}, leaving it")
                    ignored[z] = (st.st_size, st.st_mtime)
                    continue
                free = shutil.disk_usage(PICTURES).free
                if free < need + args.min_free_gb * 1e9:
                    if z not in waiting_logged:
                        log(f"waiting for space for {z.name}: need {need / 1e9:.0f} GB + "
                            f"{args.min_free_gb:.0f} GB, have {free / 1e9:.0f} GB")
                        waiting_logged.add(z)
                    break
                log(f"extracting {z.name} ({need / 1e9:.1f} GB)")
                out = run([py, "-I", "extract_chunk.py", str(z), str(PICTURES), "--delete"])
                if out.returncode != 0:
                    log(f"extraction failed, zip kept: {z.name}")
                    if z.exists():
                        st = z.stat()
                        ignored[z] = (st.st_size, st.st_mtime)
                    continue
                extracted = True
                break  # scan and move this chunk before starting the next

        scan = run([py, "scan_nsfw.py", *(["--skip-known-paths"] if args.skip_known_paths else [])])
        m = re.search(r"; (\d+) to score", scan.stdout)
        scored = int(m.group(1)) if m else 0
        if scan.returncode != 0:
            log("scan_nsfw.py failed; will retry next round")
        elif scored or extracted:
            run([py, "move_flagged.py"])
        if args.once:
            return
        if not extracted:  # straight on to the next zip after a chunk
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
