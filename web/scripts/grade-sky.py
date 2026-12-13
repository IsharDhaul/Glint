# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "pillow>=11,<12", "scipy>=1.14,<2"]
# ///
"""Grade the sky photographs, and Nebula's mark, to the Dune palette (docs/design/DUNE.md §6).

Run once, by hand, and commit the output; the app never runs it:

    uv run --script web/scripts/grade-sky.py --raw DIR [--out web/public/sky] [--only mark,cliffs]

DIR holds the originals from images.nasa.gov. Download each NASA id's ~orig file (right column)
and save it under the name on the left, which is what the script opens:

    save as                              download (images.nasa.gov)
    carina_orig.png                      carina_nebula~orig.png                  (Webb NIRCam, Cosmic Cliffs)
    PIA01322.jpg                         PIA01322~orig.jpg                       (Spitzer and Hubble, Orion)
    GSFC_20171208_Archive_e000671.jpg    GSFC_20171208_Archive_e000671~orig.jpg  (Hubble, Lagoon)
    GSFC_20171208_Archive_e000191.jpg    GSFC_20171208_Archive_e000191~orig.jpg  (Hubble, NGC 362)
    southern_ring_nebula~orig.png        southern_ring_nebula~orig.png           (Webb, Southern Ring; the mark, WT-75)

The grade maps luminance onto a copper and sand ramp, keeps bright stars white, sinks the
shadows to a deep brown and gives every image but the Cliffs a soft, irregular edge to black, so
it can sit on the ground with `mix-blend-mode: screen`. Credits and terms: web/public/sky/CREDITS.md.
This is the mocks' script (docs/design/dune/grade-sky.py) with paths as arguments; the edge noise
is seeded, so the output is the same every run.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

COOL = np.array([0.78, 0.62, 0.44])
WARM = np.array([0.96, 0.58, 0.28])
DEEP = np.array([0.42, 0.25, 0.13])
WHITE = np.array([1.0, 0.96, 0.90])


def grade(im: Image.Image, black: float = 0.05, gamma: float = 1.0, gain: float = 1.3, warm_bias: float = 0.5, white: float = 1.0) -> np.ndarray:
    a = np.asarray(im.convert("RGB"), dtype=np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = a.max(-1) - a.min(-1)
    warm = np.clip((r - b) * 1.6 + warm_bias, 0, 1)[..., None]
    lc = (np.clip((lum - black) / (1 - black), 0, 1) ** gamma)[..., None]
    tint = COOL * (1 - warm) + WARM * warm
    tint = DEEP * (1 - lc) + tint * lc  # shadows sit in deep brown, not grey
    col = tint * lc * gain
    hi = np.clip((lc - 0.62) / 0.38, 0, 1) ** 1.4  # cores and stars burn to white
    star = (np.clip(1 - sat * 2.2, 0, 1) * np.clip((lum - 0.55) * 3, 0, 1))[..., None]
    w = np.maximum(hi * white, star)
    col = col * (1 - w) + w * WHITE
    return np.clip(col, 0, 1)


def blob(h: int, w: int, seed: int, inner: float = 0.5, outer: float = 1.0, rough: float = 0.28) -> np.ndarray:
    """A soft, irregular mask: 1 in the middle, falling to 0 at a noisy edge."""
    rng = np.random.default_rng(seed)
    n = gaussian_filter(rng.standard_normal((h, w)).astype(np.float32), min(h, w) / 14)
    n = n / np.abs(n).max()
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) + n * rough
    t = np.clip((outer - r) / (outer - inner), 0, 1)
    return (t * t * (3 - 2 * t))[..., None]


def save(a: np.ndarray, path: Path, quality: int) -> None:
    Image.fromarray((a * 255 + 0.5).astype(np.uint8)).save(path, quality=quality, optimize=True, progressive=True)
    print(f"{path.name}: {Image.open(path).size}, {path.stat().st_size // 1024} KB")


def main() -> None:
    ap = argparse.ArgumentParser(description="Grade the sky photographs and the mark to the Dune palette.")
    ap.add_argument("--raw", type=Path, required=True, help="folder with the originals")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "public" / "sky")
    ap.add_argument("--only", default=",".join(ALL), help=f"comma-separated, from {', '.join(ALL)} (default: all)")
    args = ap.parse_args()
    raw: Path = args.raw
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    unknown = only - set(ALL)
    if unknown:
        ap.error(f"unknown: {', '.join(sorted(unknown))}")
    for name in ALL:
        if name in only:
            STEPS[name](raw, out)


def cliffs(raw: Path, out: Path) -> None:
    # Cliffs (Webb): stars above for the headline, cliffs below; the bottom falls away to black.
    a = grade(Image.open(raw / "carina_orig.png"), black=0.04, gamma=1.05, gain=1.35, warm_bias=0.45)
    y = np.linspace(0, 1, a.shape[0])[:, None, None]
    a *= np.clip((1 - y) / 0.2, 0, 1) ** 1.2
    save(a, out / "cliffs.jpg", 86)


def orion(raw: Path, out: Path) -> None:
    # Orion (Spitzer and Hubble). The original is 6000 px square; 1500 is plenty at 16%.
    im = Image.open(raw / "PIA01322.jpg").resize((1500, 1500), Image.Resampling.LANCZOS)
    a = grade(im, black=0.10, gamma=1.3, gain=1.05, warm_bias=0.35, white=0.45) * blob(1500, 1500, 3, 0.45, 1.0)
    save(a, out / "orion.jpg", 82)


def lagoon(raw: Path, out: Path) -> None:
    # Lagoon (Hubble).
    a = grade(Image.open(raw / "GSFC_20171208_Archive_e000671.jpg"), black=0.06, gamma=1.2, gain=1.1, warm_bias=0.4, white=0.45)
    a = a * blob(a.shape[0], a.shape[1], 8, 0.5, 1.0, 0.22)
    save(a, out / "lagoon.jpg", 82)


def cluster(raw: Path, out: Path) -> None:
    # Globular cluster NGC 362 (Hubble). Mostly stars.
    a = grade(Image.open(raw / "GSFC_20171208_Archive_e000191.jpg"), black=0.10, gamma=1.3, gain=1.2, warm_bias=0.3)
    a = a * blob(a.shape[0], a.shape[1], 21, 0.35, 1.0, 0.15)
    save(a, out / "cluster.jpg", 80)


# The Southern Ring's near-infrared half (the original is NIRCam and MIRI side by side, 2000 x 928):
# the ring's square, from the left half only, at 256 px (a 40 to 128 px mark at 2x), round and soft
# to black so it can be screened onto the ground. Nebula's mark beside "Let's invest" (WT-75).
MARK_BOX = (134, 119, 834, 819)


def mark(raw: Path, out: Path) -> None:
    im = Image.open(raw / "southern_ring_nebula~orig.png").crop(MARK_BOX).resize((256, 256), Image.Resampling.LANCZOS)
    a = grade(im, black=0.04, gamma=0.9, gain=1.5, warm_bias=0.5, white=0.8)
    a = a * blob(256, 256, 11, 0.55, 1.0, 0.08)
    save(a, out / "mark.jpg", 88)


STEPS = {"cliffs": cliffs, "orion": orion, "lagoon": lagoon, "cluster": cluster, "mark": mark}
ALL = tuple(STEPS)


if __name__ == "__main__":
    main()
