# Photo cull

Local-only toolchain for culling a Google Photos Takeout before re-uploading
the keepers. Nothing here sends a photo off the machine.

```sh
cd hot-sauce/services/photo-cull
./setup.sh
```

Run it on the machine that holds the photos (the Mac Mini, later the MacBook
Air), **never on the laptop**: the laptop has no space to spare, and the models
alone are ~1 GB in `~/.cache/huggingface`.

## What it sets up

| Piece | Why |
|---|---|
| `exiftool` | Reads and writes XMP: merges Takeout `.json` dates/captions back into files, embeds tags before re-upload, reads each culling tool's picks. |
| `ffmpeg` | Pulls frames from videos so the NSFW models can score them. |
| `uv` + `.venv` (Python 3.13) | torch, transformers, timm, pillow-heif, pinned by `uv.lock`. |
| `Freepik/nsfw_image_detector` | Main NSFW model. EVA-02 (2025), graded neutral/low/medium/high, MIT license. |
| `Falconsai/nsfw_image_detection` | Second opinion. ViT (2023), binary. A file is flagged if *either* model fires. |
| digiKam, Aftershoot installers | Two of the three culling-tool trials. Excire Foto's trial is a form (see below). |

`smoke_models.py` loads both models and scores whatever images you pass it;
`setup.sh` runs it on a macOS wallpaper to prove the env works.

## Extracting a Takeout chunk

```sh
python3 -I extract_chunk.py ~/Downloads/takeout-…-001.zip ~/Pictures --delete
```

Extracts into `~/Pictures/Takeout/` (every chunk merges into the same tree),
checks every entry is on disk at its recorded size, prints `VERIFIED n/n`, and
only then deletes the zip. Re-running finishes a partial extraction. Deleting
the zip is safe because Google Photos keeps the originals until the very end,
so a chunk can always be re-downloaded from Takeout.

**Don't use `/usr/bin/unzip`.** Over SSH (no `LANG`), it can't create folders
with non-ASCII names: an album called "Pepper 🌶️" failed with "Illegal byte
sequence" and its 50 files were skipped. Python's `zipfile` handles UTF-8 names
and Zip64.

## NSFW pass

The first filter on each Takeout chunk, before culling and tagging. Run from
this folder on the machine with the photos (the MacBook Air since 2026-12-16), after each chunk is extracted into `~/Pictures/Takeout/`:

```sh
.venv/bin/python scan_nsfw.py        # score new files (skips ones already scored)
.venv/bin/python calibrate_nsfw.py   # first chunk only: see the spread, pick thresholds
.venv/bin/python move_flagged.py --freepik A --falconsai B --dry-run
.venv/bin/python move_flagged.py --freepik A --falconsai B   # later chunks: no flags
open ~/Pictures/_review-nsfw/review.html
.venv/bin/python restore_flagged.py --list ~/Downloads/restore-list.txt
```

| Script | Does |
|---|---|
| `scan_nsfw.py` | Scores every photo and video with both models; appends to `~/Pictures/_photo-cull/nsfw-scores.csv`. Moves nothing. |
| `calibrate_nsfw.py` | Score bands and flagged counts per threshold; writes `~/Pictures/_photo-cull/calibration.html` with sample photos per band. |
| `move_flagged.py` | Moves files over either threshold, with their `.json`, to `~/Pictures/_review-nsfw/` (same folders). Writes `manifest.csv` and `review.html`. |
| `restore_flagged.py` | Puts false positives back, by path, by the list `review.html` downloads, or `--all`. |
| `nsfw_watch.py` | Unattended: as each Takeout zip finishes downloading, extracts it (`--extract`), scans it and moves what's flagged. |
| `test_move_restore.py` | Runs move and restore on a fake Takeout (dummy files, throwaway `HOME`). |
| `test_watch.py` | Runs the watcher on a fake `~/Downloads` (wallpapers, a test video, a Timeline zip). |

**Unattended, while chunks download** (after thresholds are saved):

```sh
nohup caffeinate -is .venv/bin/python nsfw_watch.py --extract --skip-known-paths >> ~/Pictures/_photo-cull/watch.log 2>&1 &
tail -f ~/Pictures/_photo-cull/watch.log
pkill -f 'nsfw_watch[.]py'   # when the last chunk is done ([.] stops pkill matching its own shell)
```

It handles one zip at a time, waits for disk space (unpacked size + 20 GB),
deletes a zip only after `extract_chunk.py` prints `VERIFIED`, ignores zips
without Google Photos, and pauses while anyone else runs `extract_chunk.py`.
Start it from an SSH session: macOS privacy rules let SSH read `~/Downloads`
and `~/Pictures`, while a LaunchAgent would wait on a permission prompt.
`caffeinate -is` keeps the Mac awake on power, so check the Air stays plugged in.

**After XMP has been written into Takeout files** (culling ratings, keywords),
add `--skip-known-paths` to `nsfw_watch.py` or `scan_nsfw.py`. A file is
normally re-scored when its size changes; metadata writes change the size but
not the pixels, so this skips any path already scored. `move_flagged.py`
still moves a flagged file whose size changed since scoring.

- **Flag if either model fires.** Freepik's score is P(low)+P(medium)+P(high);
  Falconsai's is P(nsfw). Recall beats precision: every flagged file gets a
  human look, a missed one gets re-uploaded.
- **Scores are kept, decisions aren't.** The CSV holds raw scores, so
  thresholds can change without re-scoring. They are saved to
  `~/Pictures/_photo-cull/nsfw-thresholds.json` on first use.
- **Re-runs are incremental.** A file is skipped when its relative path and
  size are already in the CSV; a file that errored is retried. Identical bytes
  (the same photo in a year folder and in albums) reuse the first score.
- **Videos:** one frame every 2 s, at most 60 spread over the whole video.
  The worst frame sets the score, and `review.html` opens the video there.
- **Takeout `.json` matching:** `IMG.jpg` → `IMG.jpg.supplemental-metadata.json`;
  `IMG(1).jpg` → `IMG.jpg.supplemental-metadata(1).json`; `IMG-edited.jpg`
  shares `IMG.jpg`'s (so it is copied, not moved, if the original stays);
  extensionless `MVIMG_*` motion photos (MP4s) use `MVIMG_*.jpg.…json`;
  truncated names are matched by prefix. Takeout splits photos and their json
  across zips, so each `move_flagged.py` run also collects json that arrived
  after its photo moved.
- **A restored photo stays restored.** `move_flagged.py` skips anything
  restored and any copy of it (same bytes) from another album.
- **Nothing here deletes.** Once the review is done, deleting the pile is a
  separate step: `trash ~/Pictures/_review-nsfw/"Google Photos"` (macOS's
  `trash` moves to the Trash). Google Photos keeps the originals until the
  final cleanup, so even that is recoverable.

## Decisions and traps

- **No NSFWJS.** It needs `@tensorflow/tfjs-node`, whose last release (4.22)
  is from 2024. On Node 23+ it crashes with `util.isNullOrUndefined is not a
  function` (Node removed that helper). A shim got it running, but its models
  date from ~2019, and Freepik's benchmark shows Falconsai, which is already
  newer, missing most "low" and many "medium" images. One Python env with two
  modern models replaced it.
- **Why not a vision-language model (ShieldGemma 2, Qwen-VL)?** They judge
  borderline images better but take seconds per image, not milliseconds, which
  means days across a whole library. Every flagged file gets a human look, so
  recall matters more than precision; a fast classifier with a low threshold
  gives that. If the flagged pile is too big to review, re-check only that pile
  with ShieldGemma 2.
- **Python 3.13, not Homebrew's python3.** torch wheels lag new CPython
  releases; `.python-version` pins 3.13 and `uv` downloads it.
- **`setup.sh` checks that ffmpeg runs, not just that it exists.** On
  2026-12-16 a Homebrew upgrade of `x265` left ffmpeg linking a removed
  `libx265.217.dylib`, so every video failed to decode; `brew upgrade ffmpeg`
  fixed it. `scan_nsfw.py` also refuses to start if ffmpeg is broken.
- **HEIC works directly.** `pillow-heif` registers a PIL opener, so phone
  `.heic` files need no conversion.
- **digiKam isn't a Homebrew cask any more.** Homebrew disabled it on
  2026-09-01 because the build isn't notarized, so the script downloads the
  `.pkg` from download.kde.org. KDE redirects to a mirror, sometimes over plain
  HTTP, so the script checks it against KDE's published SHA-256. Installing it
  needs System Settings > Privacy & Security > Open Anyway, which is yours to
  click.
- **Excire Foto's trial** goes through a FastSpring form that asks for an email,
  so it is manual: <https://excire.com/en/trial/>. Aftershoot's trial needs an
  account at first launch. Don't start trials before the sample set is ready:
  their clocks run from sign-up.
