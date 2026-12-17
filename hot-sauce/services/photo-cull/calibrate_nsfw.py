"""Show how the NSFW scores are spread, to pick thresholds from data.

Usage: uv run calibrate_nsfw.py [--samples N]

Prints, for each model, how many files fall in each score band and how many
would be flagged at a range of thresholds, plus the either-model total for a
few threshold pairs ("unique" counts the same photo in several albums once).
Writes ~/Pictures/_photo-cull/calibration.html: up to N random photos from
each score band, shown in place, so you can see where real NSFW stops and
false positives start. Moves nothing.
"""

import argparse
import html
import random
from collections import Counter

from nsfw_lib import PAGE_CSS, STATE_DIR, TAKEOUT, file_url, latest_scores, media_tag

BANDS = [0, 0.01, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001]
THRESHOLDS = [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.7, 0.9]
PAIRS = [(0.1, 0.5), (0.2, 0.5), (0.2, 0.7), (0.3, 0.7), (0.3, 0.9), (0.5, 0.9)]
MODELS = ("freepik", "falconsai")


def band_of(x):
    for lo, hi in zip(BANDS, BANDS[1:]):
        if lo <= x < hi:
            return lo, hi
    return BANDS[-2], BANDS[-1]


def label(lo, hi):
    return f"{lo:.2f}–{min(hi, 1):.2f}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", type=int, default=12, help="photos per band on the page")
    args = ap.parse_args()

    rows = latest_scores()
    errors = [r for r in rows if r["error"]]
    ok = [r for r in rows if not r["error"] and r["freepik"]]
    for r in ok:
        r["freepik"], r["falconsai"] = float(r["freepik"]), float(r["falconsai"])
    kinds = Counter(r["kind"] for r in ok)
    print(f"{len(ok)} scored ({kinds['image']} images, {kinds['video']} videos), "
          f"{len(set(r['sha1'] for r in ok))} unique; {len(errors)} unreadable\n")

    for m in MODELS:
        print(f"{m}: files per score band")
        c = Counter(band_of(r[m]) for r in ok)
        for lo, hi in zip(BANDS, BANDS[1:]):
            print(f"  {label(lo, hi):>11}  {c[(lo, hi)]:6}")
        print()

    print("files flagged at threshold (unique photos in brackets)")
    print(f"  {'threshold':>9}  " + "  ".join(f"{m:>16}" for m in MODELS))
    for t in THRESHOLDS:
        cells = []
        for m in MODELS:
            hit = [r for r in ok if r[m] >= t]
            cells.append(f"{len(hit):>7} ({len(set(r['sha1'] for r in hit)):>6})")
        print(f"  {t:>9}  " + "  ".join(f"{c:>16}" for c in cells))
    print("\nflagged by either model (freepik >= a OR falconsai >= b)")
    for a, b in PAIRS:
        hit = [r for r in ok if r["freepik"] >= a or r["falconsai"] >= b]
        vids = sum(1 for r in hit if r["kind"] == "video")
        print(f"  a={a:<4} b={b:<4} {len(hit):6} files ({len(set(r['sha1'] for r in hit))} unique, {vids} videos)")

    # Page: random samples from each band, one section per model.
    random.seed(0)
    seen = {}
    for r in ok:
        seen.setdefault(r["sha1"], r)
    uniq = list(seen.values())
    parts = [f"<!doctype html><meta charset=utf-8><title>NSFW calibration</title><style>{PAGE_CSS}</style>",
             "<header><b>NSFW calibration</b><p>Up to "
             f"{args.samples} random photos per score band, for each model. Nothing has been moved. "
             "Look for the band where real NSFW stops appearing: a threshold at or below it keeps recall.</p></header>"]
    for m in MODELS:
        by_band = {}
        for r in uniq:
            by_band.setdefault(band_of(r[m]), []).append(r)
        for lo, hi in reversed(list(zip(BANDS, BANDS[1:]))):
            group = by_band.get((lo, hi), [])
            if not group:
                continue
            pick = random.sample(group, min(args.samples, len(group)))
            parts.append(f"<h2>{m} {label(lo, hi)} <small>({len(group)} unique)</small></h2><div class=grid>")
            for r in sorted(pick, key=lambda r: -r[m]):
                p = TAKEOUT / r["path"]
                t = r["fp_t"] if m == "freepik" else r["fa_t"]
                parts.append(
                    f"<div class=card>{media_tag(file_url(p), r['kind'], r['path'], t)}"
                    f"<div class=meta>freepik <b>{r['freepik']:.3f}</b> · falconsai <b>{r['falconsai']:.3f}</b>"
                    f"<br>{html.escape(r['path'])}</div></div>"
                )
            parts.append("</div>")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    page = STATE_DIR / "calibration.html"
    page.write_text("\n".join(parts))
    print(f"\nsample page: {page}")
    if errors:
        print(f"\nunreadable ({len(errors)}), first 10:")
        for r in errors[:10]:
            print(f"  {r['path']}: {r['error'][:120]}")


if __name__ == "__main__":
    main()
