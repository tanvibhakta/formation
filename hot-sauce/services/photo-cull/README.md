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
