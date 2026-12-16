"""End-to-end test of nsfw_watch.py: extract a zip, scan it, move flagged files.

Usage: .venv/bin/python test_watch.py

Builds a throwaway HOME whose ~/Downloads holds a small Takeout zip (macOS
wallpapers, a generated test video, a .json), a Timeline-only zip that must be
left alone, and a .crdownload that must be ignored. Uses the real model cache.
Thresholds are 0/0, so every scored file counts as flagged and moves.
"""

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HF_HOME = Path.home() / ".cache" / "huggingface"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        dl = home / "Downloads"
        dl.mkdir()
        walls = sorted(Path("/System/Library/Desktop Pictures").glob("*.heic"))[:2]
        assert walls, "no macOS wallpapers to test with"
        video = home / "clip.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=5:size=320x240:rate=10",
                        str(video)], check=True)
        album = "Takeout/Google Photos/Photos from 2030/"
        with zipfile.ZipFile(dl / "takeout-20300101T000000Z-2-001.zip", "w") as z:
            for i, w in enumerate(walls):
                z.write(w, f"{album}IMG_{i}.heic")
            z.writestr(f"{album}IMG_0.heic.supplemental-metadata.json", "{}")
            z.write(video, f"{album}VID_1.mp4")
        with zipfile.ZipFile(dl / "takeout-20300101T000000Z-1-001.zip", "w") as z:
            z.writestr("Takeout/Timeline/Settings.json", "{}")
        (dl / "Unconfirmed 1.crdownload").write_bytes(b"partial")
        state = home / "Pictures/_photo-cull"
        state.mkdir(parents=True)
        (state / "nsfw-thresholds.json").write_text(json.dumps({"freepik": 0.0, "falconsai": 0.0}))

        env = {**os.environ, "HOME": str(home), "HF_HOME": str(HF_HOME)}
        out = subprocess.run([sys.executable, "nsfw_watch.py", "--extract", "--once", "--min-free-gb", "1"],
                             cwd=HERE, env=env, capture_output=True, text=True)
        log = out.stdout + out.stderr
        assert out.returncode == 0, log
        assert "VERIFIED 4/4" in log, log
        assert not (dl / "takeout-20300101T000000Z-2-001.zip").exists(), "photos zip deleted after verify"
        assert (dl / "takeout-20300101T000000Z-1-001.zip").exists(), "Timeline zip left alone"
        assert (dl / "Unconfirmed 1.crdownload").exists()
        assert "3 to score" in log, log
        review = home / "Pictures/_review-nsfw" / album.removeprefix("Takeout/")
        for name in ["IMG_0.heic", "IMG_1.heic", "VID_1.mp4", "IMG_0.heic.supplemental-metadata.json"]:
            assert (review / name).exists(), f"{name} not moved\n{log}"

        # A second pass finds nothing new and moves nothing.
        out = subprocess.run([sys.executable, "nsfw_watch.py", "--extract", "--once"],
                             cwd=HERE, env=env, capture_output=True, text=True)
        assert "0 to score" in out.stdout and "moved" not in out.stdout, out.stdout
    print("ok: nsfw_watch extracts, scans and moves one chunk, and ignores the rest")


if __name__ == "__main__":
    main()
