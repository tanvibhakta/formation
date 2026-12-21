"""Load both NSFW classifiers and score the given images.

Usage: uv run smoke_models.py IMAGE [IMAGE...]
Prints one line per image: Freepik's NSFW probability (low+medium+high),
Falconsai's "nsfw" probability, then the path.

The first run downloads both models into the Hugging Face cache
(~/.cache/huggingface): Freepik/nsfw_image_detector (EVA-02, graded
neutral/low/medium/high) and Falconsai/nsfw_image_detection (ViT, binary).
"""

import sys

import torch
from PIL import Image
from pillow_heif import register_heif_opener
from transformers import pipeline

MODELS = ["Freepik/nsfw_image_detector", "Falconsai/nsfw_image_detection"]

register_heif_opener()  # lets PIL open the iPhone/Pixel .heic files in a Takeout

paths = sys.argv[1:]
if not paths:
    sys.exit("usage: smoke_models.py IMAGE [IMAGE...]")

device = "mps" if torch.backends.mps.is_available() else "cpu"
freepik, falconsai = (pipeline("image-classification", model=m, device=device) for m in MODELS)

for path in paths:
    with Image.open(path) as img:
        rgb = img.convert("RGB")
    fp = {r["label"]: r["score"] for r in freepik(rgb, top_k=None)}
    fa = {r["label"]: r["score"] for r in falconsai(rgb, top_k=None)}
    fp_nsfw = fp.get("low", 0) + fp.get("medium", 0) + fp.get("high", 0)
    print(f"{fp_nsfw:.4f}\t{fa.get('nsfw', 0.0):.4f}\t{path}")

print(f"ok: {', '.join(MODELS)} on {device}", file=sys.stderr)
