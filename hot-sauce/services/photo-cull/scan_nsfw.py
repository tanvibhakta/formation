"""Score every photo and video under the Takeout folder with both NSFW models.

Usage: uv run scan_nsfw.py [--root DIR] [--limit N] [--sample N]

Appends one row per file to ~/Pictures/_photo-cull/nsfw-scores.csv (see
nsfw_lib.SCORE_FIELDS) and moves nothing. Re-running skips every file already
in the CSV (same relative path and size), so it picks up new Takeout chunks as
they are extracted into the same tree, and resumes after an interruption. A
file whose bytes match one already scored (Takeout puts the same photo in a
year folder and in each album) reuses that score instead of running the
models again.

Images: decoded at ~512 px (JPEG draft mode), EXIF-rotated, scored in batches
on MPS. Videos: ffmpeg pulls one frame every 2 s, at most 60 frames spread over
the whole video; the video's score is its worst frame, and that frame's time
is recorded so the review page opens the video there.
"""

import argparse
import csv
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from nsfw_lib import SCORE_FIELDS, SCORES_CSV, STATE_DIR, TAKEOUT, latest_scores

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".avif"}
RAW_EXTS = {".cr3", ".cr2", ".nef", ".arw", ".dng", ".raf", ".orf", ".rw2"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".3gp", ".avi", ".mkv", ".webm", ".mts", ".m2ts", ".mpg", ".mpeg", ".mp"}
SKIP_EXTS = {".json", ".html", ".txt", ".csv"}
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif"}

MODELS = {"freepik": "Freepik/nsfw_image_detector", "falconsai": "Falconsai/nsfw_image_detection"}
DECODE_PX = 512  # both models resize to <=448, so decoding bigger is wasted work
FRAME_EVERY_S = 2.0
MAX_FRAMES = 60
BATCH = 32


def classify(path: Path):
    ext = path.suffix.lower()
    if ext in SKIP_EXTS:
        return None
    if ext in IMAGE_EXTS:
        return "image"
    if ext in RAW_EXTS:
        return "raw"
    if ext in VIDEO_EXTS:
        return "video"
    # Extensionless or unknown (e.g. Takeout's MVIMG_* motion photos): sniff.
    try:
        head = path.open("rb").read(16)
    except OSError:
        return None
    if head[4:8] == b"ftyp":
        return "image" if head[8:12] in HEIF_BRANDS else "video"
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or head[:4] == b"GIF8":
        return "image"
    if head[:4] == b"RIFF" or head[:4] == b"\x1aE\xdf\xa3":
        return "video"
    return None


def sha1_of(path: Path):
    h = hashlib.sha1()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def open_image(path: Path, kind: str):
    import io

    from PIL import Image, ImageOps

    if kind == "raw":
        # PIL can't read raw files; score the JPEG preview the camera embedded.
        for tag in ("-PreviewImage", "-JpgFromRaw", "-ThumbnailImage"):
            data = subprocess.run(["exiftool", "-b", tag, str(path)], capture_output=True).stdout
            if data:
                break
        else:
            raise ValueError("raw file has no embedded preview")
        src = io.BytesIO(data)
    else:
        src = path
    with Image.open(src) as im:
        im.draft("RGB", (DECODE_PX, DECODE_PX))  # JPEG only: decode at 1/2..1/8 scale
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
        im.thumbnail((DECODE_PX, DECODE_PX))
        return im


def video_frames(path: Path, tmp: Path):
    """Return ([PIL images], [timestamps], duration)."""
    from PIL import Image

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=index,codec_type,nb_frames,duration:format=duration", "-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    try:
        info = json.loads(probe.stdout)
    except json.JSONDecodeError:
        info = {}
    try:
        duration = float(info["format"]["duration"])
    except (KeyError, ValueError):
        duration = 0.0
    # Pixel motion photos (.MP) carry two video streams: the clip and a 1-frame
    # full-res still. ffmpeg defaults to the larger one, which yields no frames
    # through the fps filter, so pick the stream with the most frames.
    def frames_in(s):
        try:
            return int(s.get("nb_frames") or 0), float(s.get("duration") or 0)
        except ValueError:
            return 0, 0.0

    videos = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    stream = ["-map", f"0:{max(videos, key=frames_in)['index']}"] if videos else []
    fps = 1 / FRAME_EVERY_S
    if duration > FRAME_EVERY_S * MAX_FRAMES:
        fps = MAX_FRAMES / duration  # spread the cap over the whole video
    scale = f"scale={DECODE_PX}:{DECODE_PX}:force_original_aspect_ratio=decrease"
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), *stream, "-vf", f"fps={fps},{scale}",
           "-frames:v", str(MAX_FRAMES), "-q:v", "3", str(tmp / "f%04d.jpg")]
    run = subprocess.run(cmd, capture_output=True, text=True)
    files = sorted(tmp.glob("f*.jpg"))
    if not files:  # very short clip: take the first frame
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), *stream, "-vf", scale,
                        "-frames:v", "1", str(tmp / "f0001.jpg")], capture_output=True)
        files = sorted(tmp.glob("f*.jpg"))
    if not files:
        raise ValueError(f"ffmpeg extracted no frames: {run.stderr.strip()[:200]}")
    frames = []
    for f in files:
        with Image.open(f) as im:
            frames.append(im.convert("RGB"))
        f.unlink()
    return frames, [i / fps for i in range(len(frames))], duration


def load(item, known_hashes, tmp_root):
    """Runs in a worker thread: hash, then decode unless the bytes were already scored."""
    path, rel, kind = item
    row = {"path": rel, "kind": "video" if kind == "video" else "image", "frames": 0}
    try:
        row["size"] = path.stat().st_size
        row["sha1"] = sha1_of(path)
        if row["sha1"] in known_hashes:
            return row, None, None
        if kind == "video":
            with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
                frames, times, duration = video_frames(path, Path(tmp))
            row["duration"] = f"{duration:.1f}"
            return row, frames, times
        return row, [open_image(path, kind)], [None]
    except Exception as e:  # unreadable file: record it, keep going
        row["error"] = f"{type(e).__name__}: {e}"[:300]
        return row, None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=TAKEOUT)
    ap.add_argument("--scores", type=Path, default=SCORES_CSV)
    ap.add_argument("--limit", type=int, help="score at most N new files, then stop")
    ap.add_argument("--sample", type=int, help="score N new files picked at random (for calibration)")
    ap.add_argument("--workers", type=int, default=6, help="decode/ffmpeg threads")
    ap.add_argument("--skip-known-paths", action="store_true",
                    help="treat a path already scored as done even if its size changed "
                         "(after XMP ratings/keywords are written into the files: same pixels, new size)")
    args = ap.parse_args()

    # One scan at a time: two scans appending to the same CSV interleave rows
    # and score the same files twice. (Two watchers once ran side by side.)
    import fcntl

    args.scores.parent.mkdir(parents=True, exist_ok=True)
    lock = open(args.scores.with_suffix(".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(f"another scan_nsfw.py is running (lock: {lock.name})")

    # Shells started from SSH or nohup often lack Homebrew on PATH; ffmpeg lives there.
    os.environ["PATH"] += os.pathsep + os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin"])
    # A Homebrew upgrade of one of ffmpeg's libraries (x265) once left ffmpeg
    # unable to start, which turned every video into an "error" row.
    try:
        ffmpeg_ok = subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0
    except FileNotFoundError:
        ffmpeg_ok = False
    if not ffmpeg_ok:
        sys.exit("ffmpeg does not run or isn't installed (try: brew upgrade ffmpeg || brew install ffmpeg)")

    import torch
    from pillow_heif import register_heif_opener
    from transformers import pipeline

    register_heif_opener()
    root = args.root.resolve()
    done_rows = latest_scores(args.scores)
    # A file that errored last time is tried again; its new row supersedes the old.
    done = {(r["path"], r["size"]) for r in done_rows if not r["error"]}
    done_paths = {p for p, _ in done}
    known = {r["sha1"]: r for r in done_rows if r["sha1"] and not r["error"] and r["freepik"]}

    todo = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        kind = classify(path)
        if kind is None:
            continue
        rel = str(path.relative_to(root))
        if (rel, str(path.stat().st_size)) in done or (args.skip_known_paths and rel in done_paths):
            continue
        todo.append((path, rel, kind))
    if args.sample:
        random.seed(0)
        todo = random.sample(todo, min(args.sample, len(todo)))
    if args.limit:
        todo = todo[: args.limit]
    # Images first so the bulk of the scores land early; videos are slower.
    todo.sort(key=lambda t: t[2] == "video")
    n_vid = sum(1 for t in todo if t[2] == "video")
    print(f"{len(done)} already scored; {len(todo)} to score ({len(todo) - n_vid} images, {n_vid} videos)", flush=True)
    if not todo:
        return

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    models = {k: pipeline("image-classification", model=m, device=device) for k, m in MODELS.items()}

    args.scores.parent.mkdir(parents=True, exist_ok=True)
    new_file = not args.scores.exists()
    out = open(args.scores, "a", newline="")
    writer = csv.DictWriter(out, fieldnames=SCORE_FIELDS)
    if new_file:
        writer.writeheader()
    tmp_root = STATE_DIR / "frames-tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    n_done = n_err = n_dupe = 0
    pool = ThreadPoolExecutor(args.workers)
    # Windows keep memory bounded: 64 images, or 6 videos (up to 360 frames).
    i = 0
    while i < len(todo):
        win = 6 if todo[i][2] == "video" else 64
        window = todo[i : i + win]
        i += len(window)
        results = list(pool.map(lambda it: load(it, known, tmp_root), window))

        frames, owners = [], []
        for idx, (_, imgs, _) in enumerate(results):
            for im in imgs or []:
                frames.append(im)
                owners.append(idx)
        scores = {}
        if frames:
            for key, pipe in models.items():
                scores[key] = pipe(frames, batch_size=BATCH, top_k=None)

        per_file = {}
        for j, idx in enumerate(owners):
            fp = {r["label"]: r["score"] for r in scores["freepik"][j]}
            fa = {r["label"]: r["score"] for r in scores["falconsai"][j]}
            per_file.setdefault(idx, []).append((fp, fa.get("nsfw", 0.0)))

        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        for idx, (row, imgs, times) in enumerate(results):
            row["scored_at"] = now
            if row.get("error"):
                n_err += 1
            elif imgs is None:  # same bytes as a file already scored
                src = known[row["sha1"]]
                for k in ("freepik", "falconsai", "fp_low", "fp_medium", "fp_high", "frames", "fp_t", "fa_t", "duration"):
                    row[k] = src.get(k, "")
                n_dupe += 1
            else:
                fr = per_file[idx]
                fp_nsfw = [1 - f.get("neutral", 0.0) for f, _ in fr]
                fa_nsfw = [a for _, a in fr]
                wf = max(range(len(fr)), key=fp_nsfw.__getitem__)
                wa = max(range(len(fr)), key=fa_nsfw.__getitem__)
                row.update(
                    freepik=f"{fp_nsfw[wf]:.4f}",
                    falconsai=f"{fa_nsfw[wa]:.4f}",
                    fp_low=f"{fr[wf][0].get('low', 0):.4f}",
                    fp_medium=f"{fr[wf][0].get('medium', 0):.4f}",
                    fp_high=f"{fr[wf][0].get('high', 0):.4f}",
                    frames=len(fr),
                )
                if row["kind"] == "video":
                    row["fp_t"] = f"{times[wf]:.1f}"
                    row["fa_t"] = f"{times[wa]:.1f}"
                known[row["sha1"]] = row
            writer.writerow(row)
            n_done += 1
        out.flush()
        rate = n_done / (time.time() - t0)
        eta = (len(todo) - n_done) / rate if rate else 0
        print(f"{n_done}/{len(todo)}  {rate:.1f} files/s  eta {eta / 60:.0f} min  "
              f"(dupes reused {n_dupe}, errors {n_err})", flush=True)

    out.close()
    print(f"done: {n_done} scored in {(time.time() - t0) / 60:.1f} min, {n_err} unreadable -> {args.scores}")


if __name__ == "__main__":
    sys.exit(main())
