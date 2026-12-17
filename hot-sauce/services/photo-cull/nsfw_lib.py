"""Shared paths, file formats and helpers for the NSFW pass.

The NSFW pass has four steps, one script each:
  scan_nsfw.py       score every photo and video, append to the scores CSV
  calibrate_nsfw.py  show score distributions and a sample page per score band
  move_flagged.py    move files over the thresholds (and their .json) to the review folder
  restore_flagged.py put false positives back

Nothing here deletes a file.
"""

import csv
import html
import json
import os
import re
from pathlib import Path

HOME = Path.home()
TAKEOUT = HOME / "Pictures" / "Takeout"
REVIEW_DIR = HOME / "Pictures" / "_review-nsfw"
STATE_DIR = HOME / "Pictures" / "_photo-cull"
SCORES_CSV = STATE_DIR / "nsfw-scores.csv"
THRESHOLDS_JSON = STATE_DIR / "nsfw-thresholds.json"
MANIFEST_CSV = REVIEW_DIR / "manifest.csv"

SCORE_FIELDS = [
    "path",  # relative to the Takeout root
    "size",
    "sha1",
    "kind",  # image | video
    "freepik",  # P(low)+P(medium)+P(high); for a video, its worst frame
    "falconsai",  # P(nsfw); for a video, its worst frame
    "fp_low",
    "fp_medium",
    "fp_high",
    "frames",  # frames scored (1 for an image)
    "fp_t",  # seconds into the video of Freepik's worst frame
    "fa_t",  # same for Falconsai
    "duration",
    "error",
    "scored_at",
]

MANIFEST_FIELDS = [
    "status",  # moved | restored
    "original",  # absolute path it came from
    "review",  # absolute path it sits at now (while moved)
    "kind",
    "freepik",
    "falconsai",
    "fp_t",
    "fa_t",
    "sha1",
    "json_original",
    "json_review",
    "json_action",  # moved | copied (another file still uses it) | none
    "moved_at",
    "restored_at",
]


def read_csv(path, fields):
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return [dict(zip(fields, (r.get(k, "") for k in fields))) for r in csv.DictReader(f)]


def latest_scores(path=None):
    """Scores CSV rows, one per file: a re-scored file (e.g. after an error) keeps its last row."""
    rows = {}
    for r in read_csv(path or SCORES_CSV, SCORE_FIELDS):
        rows[r["path"]] = r
    return list(rows.values())


def write_csv_atomic(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def load_thresholds(args_freepik=None, args_falconsai=None):
    saved = json.loads(THRESHOLDS_JSON.read_text()) if THRESHOLDS_JSON.exists() else {}
    fp = args_freepik if args_freepik is not None else saved.get("freepik")
    fa = args_falconsai if args_falconsai is not None else saved.get("falconsai")
    if fp is None or fa is None:
        raise SystemExit(
            "No thresholds yet: pass --freepik and --falconsai (calibrate_nsfw.py helps pick them); "
            f"they are then saved to {THRESHOLDS_JSON}"
        )
    return float(fp), float(fa)


def save_thresholds(fp, fa):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    THRESHOLDS_JSON.write_text(json.dumps({"freepik": fp, "falconsai": fa}, indent=2) + "\n")


def flagged(row, fp_threshold, fa_threshold):
    if row["error"] or not row["freepik"]:
        return False
    return float(row["freepik"]) >= fp_threshold or float(row["falconsai"]) >= fa_threshold


# --- Takeout .json details files --------------------------------------------
#
# Seen in this library's Takeout:
#   IMG_1.jpg       -> IMG_1.jpg.supplemental-metadata.json
#   IMG_1(1).jpg    -> IMG_1.jpg.supplemental-metadata(1).json   (second copy, same folder)
#   IMG_1-edited.jpg uses IMG_1.jpg's json (shared with the original)
#   MVIMG_1 (no extension, an MP4) -> MVIMG_1.jpg.supplemental-metadata.json
# Takeout truncates long json names (e.g. "...supplemental-metad.json"), so the
# fallback accepts any json in the folder that starts with "<media name>.".

_COPY = re.compile(r"^(?P<stem>.*?)(?P<n>\(\d+\))(?P<ext>\.[^.]*)?$")


def json_candidates(media: Path):
    """Return json paths that would describe this media file, best first."""
    name = media.name
    n = ""
    m = _COPY.match(name)
    if m:
        n = m.group("n")
        name = m.group("stem") + (m.group("ext") or "")
    names = [name]
    if "-edited" in name:
        names.append(name.replace("-edited", ""))
    if "." not in name:  # extensionless MVIMG motion-photo video
        names.append(name + ".jpg")
    out = [media.with_name(f"{nm}.supplemental-metadata{n}.json") for nm in names]
    out += [media.with_name(f"{nm}{n}.json") for nm in names]
    return out


def find_json(media: Path):
    for c in json_candidates(media):
        if c.exists():
            return c
    # Truncated names: "<name>.supplemental-me.json" and the like (no copy number).
    if not _COPY.match(media.name):
        prefix = media.name + "."
        try:
            for entry in os.scandir(media.parent):
                if entry.name.startswith(prefix) and entry.name.endswith(".json") and "(" not in entry.name:
                    return Path(entry.path)
        except FileNotFoundError:
            pass
    return None


# --- Review page --------------------------------------------------------------

PAGE_CSS = """
body{font:14px -apple-system,system-ui,sans-serif;margin:0;background:#111;color:#ddd}
header{position:sticky;top:0;background:#222;padding:10px 16px;z-index:2;border-bottom:1px solid #333}
header p{margin:4px 0;color:#aaa;max-width:70em}
code{background:#333;padding:1px 4px;border-radius:3px;color:#eee}
button{font:inherit;padding:4px 10px;margin-right:8px}
h2{padding:12px 16px 0;margin:0;font-weight:500}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px;padding:12px 16px}
.card{background:#1b1b1b;border:2px solid #1b1b1b;border-radius:6px;overflow:hidden}
.card.keep{border-color:#3a3}
.card img,.card video{width:100%;height:260px;object-fit:contain;background:#000;display:block}
.meta{padding:6px 8px;font-size:12px;word-break:break-all}
.meta b{color:#fff}
label{display:block;padding:6px 8px;background:#262626;cursor:pointer;font-size:13px}
.noprev{height:260px;display:flex;align-items:center;justify-content:center;color:#888}
"""


def media_tag(src_url, kind, path, t=None):
    ext = Path(path).suffix.lower()
    if kind == "video":
        frag = f"#t={float(t):.1f}" if t not in (None, "") else ""
        return f'<video src="{src_url}{frag}" controls preload="metadata" muted></video>'
    if ext in (".heic", ".heif", ".cr3", ".dng", ".tif", ".tiff"):
        return f'<a class="noprev" href="{src_url}" target="_blank">{html.escape(ext)}: no preview in Chrome, click to open</a>'
    return f'<img src="{src_url}" loading="lazy">'


def file_url(p: Path):
    from urllib.parse import quote

    return "file://" + quote(str(p))


REVIEW_JS = """
const KEY = 'nsfw-keep:' + location.pathname;
const keep = new Set(JSON.parse(localStorage.getItem(KEY) || '[]'));
function sync() {
  document.querySelectorAll('.card').forEach(c => {
    const on = keep.has(c.dataset.id);
    c.classList.toggle('keep', on);
    c.querySelector('input').checked = on;
  });
  document.getElementById('nkeep').textContent = keep.size;
  localStorage.setItem(KEY, JSON.stringify([...keep]));
}
document.addEventListener('change', e => {
  if (!e.target.matches('.card input')) return;
  const id = e.target.closest('.card').dataset.id;
  e.target.checked ? keep.add(id) : keep.delete(id);
  sync();
});
function download() {
  const lines = [];
  document.querySelectorAll('.card').forEach(c => {
    if (keep.has(c.dataset.id)) lines.push(...JSON.parse(c.dataset.paths));
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([lines.join('\\n') + '\\n'], {type: 'text/plain'}));
  a.download = 'restore-list.txt';
  a.click();
}
sync();
"""


def write_review_page(manifest_rows, scripts_dir: Path):
    """One card per unique photo (copies in several albums share a card), worst first."""
    moved = [r for r in manifest_rows if r["status"] == "moved"]
    groups = {}
    for r in moved:
        groups.setdefault(r["sha1"] or r["review"], []).append(r)

    def worst(g):
        return max(max(float(r["freepik"] or 0), float(r["falconsai"] or 0)) for r in g)

    restore_cmd = f"cd {scripts_dir} && .venv/bin/python restore_flagged.py --list ~/Downloads/restore-list.txt"
    parts = [
        f"<!doctype html><meta charset=utf-8><title>NSFW review ({len(groups)})</title><style>{PAGE_CSS}</style>",
        f"<header><b>NSFW review</b>: {len(groups)} photos and videos ({len(moved)} files counting album copies), "
        "most likely NSFW first.<p>Tick <b>Keep</b> on anything that is fine; ticks are saved in this browser. "
        "When done, <button onclick=download()>Download restore list (<span id=nkeep>0</span>)</button>"
        f"then run <code>{html.escape(restore_cmd)}</code> to put those back. "
        "Everything left here is what gets deleted later, a separate step that goes to the Trash.</p></header>",
        "<div class=grid>",
    ]
    for g in sorted(groups.values(), key=worst, reverse=True):
        r = g[0]
        rels = [str(Path(x["review"]).relative_to(REVIEW_DIR)) for x in g]
        t = r["fp_t"] if float(r["freepik"] or 0) >= float(r["falconsai"] or 0) else r["fa_t"]
        where = "<br>".join(html.escape(x) for x in rels)
        when = f" · worst frame {float(t):.0f}s" if t else ""
        parts.append(
            f"<div class=card data-id=\"{html.escape(rels[0])}\" data-paths=\"{html.escape(json.dumps(rels))}\">"
            f"{media_tag(file_url(Path(r['review'])), r['kind'], r['review'], t)}"
            f"<label><input type=checkbox> Keep (put back)</label>"
            f"<div class=meta>freepik <b>{float(r['freepik'] or 0):.3f}</b> · falconsai "
            f"<b>{float(r['falconsai'] or 0):.3f}</b>{when}<br>{where}</div></div>"
        )
    parts.append(f"</div><script>{REVIEW_JS}</script>")
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    page = REVIEW_DIR / "review.html"
    page.write_text("\n".join(parts))
    return page
