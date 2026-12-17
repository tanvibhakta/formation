"""End-to-end test of move_flagged.py and restore_flagged.py on a fake Takeout.

Usage: .venv/bin/python test_move_restore.py

Builds a throwaway HOME with dummy files named like a real Takeout and a
hand-written scores CSV, so it never touches real photos or needs the models.
"""

import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nsfw_lib import SCORE_FIELDS  # noqa: E402

HIGH, LOW = "0.9500", "0.0010"
FILES = {
    # rel path: (freepik, falconsai, sha1)
    "Google Photos/Photos from 2020/IMG_1.jpg": (HIGH, LOW, "a"),
    "Google Photos/Album X/IMG_1.jpg": (HIGH, LOW, "a"),  # same photo in an album
    "Google Photos/Photos from 2020/IMG_2(1).jpg": (LOW, HIGH, "b"),  # Falconsai alone flags it
    "Google Photos/Photos from 2020/IMG_2.jpg": (LOW, LOW, "c"),
    "Google Photos/Photos from 2020/IMG_3-edited.jpg": (HIGH, LOW, "d"),  # shares IMG_3's json
    "Google Photos/Photos from 2020/IMG_3.jpg": (LOW, LOW, "e"),
    "Google Photos/Photos from 2020/MVIMG_4": (HIGH, LOW, "f"),  # extensionless motion photo
    "Google Photos/Photos from 2020/IMG_5.jpg": (HIGH, LOW, "g"),  # its json comes in a later chunk
    "Google Photos/Photos from 2020/IMG_6.jpg": (LOW, LOW, "h"),
}
JSONS = [
    "Google Photos/Photos from 2020/IMG_1.jpg.supplemental-metadata.json",
    "Google Photos/Album X/IMG_1.jpg.supplemental-metadata.json",
    "Google Photos/Photos from 2020/IMG_2.jpg.supplemental-metadata(1).json",
    "Google Photos/Photos from 2020/IMG_2.jpg.supplemental-metadata.json",
    "Google Photos/Photos from 2020/IMG_3.jpg.supplemental-metadata.json",
    "Google Photos/Photos from 2020/MVIMG_4.jpg.supplemental-metadata.json",
    "Google Photos/Photos from 2020/IMG_6.jpg.supplemental-meta.json",  # truncated name
]


def run(home, *args):
    env = {**os.environ, "HOME": str(home)}
    out = subprocess.run([sys.executable, *args], cwd=HERE, env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        takeout, review = home / "Pictures/Takeout", home / "Pictures/_review-nsfw"
        for rel in list(FILES) + JSONS:
            (takeout / rel).parent.mkdir(parents=True, exist_ok=True)
            (takeout / rel).write_text(rel)
        state = home / "Pictures/_photo-cull"
        state.mkdir(parents=True)
        with open(state / "nsfw-scores.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SCORE_FIELDS)
            w.writeheader()
            for rel, (fp, fa, sha) in FILES.items():
                w.writerow({"path": rel, "size": len(rel), "sha1": sha, "kind": "image",
                            "freepik": fp, "falconsai": fa, "frames": 1})

        from nsfw_lib import find_json

        p20 = "Google Photos/Photos from 2020/"
        assert find_json(takeout / p20 / "IMG_6.jpg") == takeout / p20 / "IMG_6.jpg.supplemental-meta.json"
        assert find_json(takeout / p20 / "IMG_2.jpg") == takeout / p20 / "IMG_2.jpg.supplemental-metadata.json"

        out = run(home, "move_flagged.py", "--freepik", "0.5", "--falconsai", "0.5", "--dry-run")
        assert "6 files to move" in out, out
        assert not review.exists(), "dry run must not move anything"

        run(home, "move_flagged.py", "--freepik", "0.5", "--falconsai", "0.5")
        moved = {str(p.relative_to(review)) for p in review.rglob("*") if p.is_file()}
        p20 = "Google Photos/Photos from 2020/"
        for rel in ["Google Photos/Album X/IMG_1.jpg", "Google Photos/Album X/IMG_1.jpg.supplemental-metadata.json",
                    p20 + "IMG_1.jpg", p20 + "IMG_1.jpg.supplemental-metadata.json",
                    p20 + "IMG_2(1).jpg", p20 + "IMG_2.jpg.supplemental-metadata(1).json",
                    p20 + "IMG_3-edited.jpg", p20 + "IMG_3.jpg.supplemental-metadata.json",
                    p20 + "MVIMG_4", p20 + "MVIMG_4.jpg.supplemental-metadata.json", p20 + "IMG_5.jpg"]:
            assert rel in moved, f"expected in review: {rel}"
        assert (takeout / p20 / "IMG_2.jpg.supplemental-metadata.json").exists(), "IMG_2's own json stays"
        assert (takeout / p20 / "IMG_3.jpg.supplemental-metadata.json").exists(), "shared json is copied, not moved"
        assert (takeout / p20 / "IMG_6.jpg").exists() and (takeout / p20 / "IMG_3.jpg").exists()
        assert (review / "review.html").exists()
        assert (state / "nsfw-thresholds.json").exists()

        # A later chunk brings IMG_5's json; the next run (no flags: saved thresholds) collects it.
        (takeout / p20 / "IMG_5.jpg.supplemental-metadata.json").write_text("late")
        out = run(home, "move_flagged.py")
        assert "late json picked up: 1" in out, out
        assert (review / p20 / "IMG_5.jpg.supplemental-metadata.json").exists()

        # Re-extracting a chunk brings a moved file back; it still leaves Takeout.
        (takeout / p20 / "IMG_2(1).jpg").write_text(p20 + "IMG_2(1).jpg")
        out = run(home, "move_flagged.py")
        assert "1 files to move" in out, out
        assert not (takeout / p20 / "IMG_2(1).jpg").exists()
        assert (review / p20 / "IMG_2(1) (2).jpg").exists() and (review / p20 / "IMG_2(1).jpg").exists()

        # Restore the year-folder copy of IMG_1 (as review.html's list would name it) and IMG_5.
        lst = home / "restore-list.txt"
        lst.write_text(f"{p20}IMG_1.jpg\n{p20}IMG_5.jpg\n")
        run(home, "restore_flagged.py", "--list", str(lst))
        assert (takeout / p20 / "IMG_1.jpg").exists() and (takeout / p20 / "IMG_1.jpg.supplemental-metadata.json").exists()
        assert (takeout / p20 / "IMG_5.jpg.supplemental-metadata.json").exists()
        assert not (review / p20 / "IMG_1.jpg").exists()

        # Restored files, and copies of them, are not flagged again.
        out = run(home, "move_flagged.py")
        assert "0 files to move" in out, out
        assert (takeout / p20 / "IMG_1.jpg").exists()

        out = run(home, "restore_flagged.py", "--all")
        left = [p for p in review.rglob("*") if p.is_file() and p.suffix not in (".html", ".csv")
                and not p.name.endswith(".json")]
        # The re-extracted duplicate can't go back: its original path is taken.
        assert [p.name for p in left] == ["IMG_2(1) (2).jpg"], left
        # Nothing was ever deleted: every original name is back in Takeout.
        for rel in FILES:
            assert (takeout / rel).exists(), rel
    print("ok: move_flagged / restore_flagged behave on a fake Takeout")


if __name__ == "__main__":
    main()
