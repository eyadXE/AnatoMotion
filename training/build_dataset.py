#!/usr/bin/env python3
"""Build the organ-card training set by simulating photographs of the cards.

    python build_dataset.py            # writes data/train.npz and data/val.npz

## Real frames, and why they were not optional

The first version of this set was synthetic all the way through, and the model
trained on it called an **empty room "heart" on 81 % of frames**. Not a
threshold problem: the model had never seen a real camera image, so a real one
fell outside everything it knew and answered with whatever class carried the
most generic features.

`--negatives` fixes that with real frames from the webcam (see
`capture_frames.py`). They are used two ways:

* as **background samples** - this is what "no card" actually looks like;
* as **backgrounds behind a card** - this is what a card actually looks like
  when it is in a room rather than on a gradient.

Without them nothing else in this file matters much.

## Why the rest of the data is synthesised

There is no public dataset of "photographs of an AnatoMotion organ card", and
there never could be - the cards were designed for this project three hours
ago. The alternative to synthesising is photographing a few hundred by hand,
which gives a smaller, less varied set and no ground-truth box better than a
hand-drawn one.

So each sample is a card put through what a webcam does to it: shown at an
angle, at some distance, somewhere in the frame, in whatever light the room
has, slightly out of focus, on a phone screen that reflects the window.

**This is the honest limitation of the whole approach and the notebook says so
in those words.** The model learns to recognise simulated photographs. How well
that transfers to a real webcam is a question the held-out set cannot answer -
only pointing a camera at a real card can, which is why `check_live.py` exists.

## What each sample gets

================  =======================================================
perspective       a random 3D-ish tilt: the card is rarely held flat on
scale             the card covers 12 % to 60 % of the frame width
rotation          +/- 25 degrees, because nobody holds a phone straight
position          anywhere the whole card still fits
background        a real camera frame when one is available, else a
                  synthetic room: gradients, blobs, rectangles, noise
light             brightness and contrast jitter, plus a soft vignette
glare             a bright streak, the way a phone screen catches a window
blur + noise      defocus and sensor noise at webcam levels
================  =======================================================

## Labels

For each image: the class (one of the six organs, or `background`), and the
bounding box of the card as `(cx, cy, w, h)` in fractions of the image. The
box is computed from the warped corners, so it is exact rather than estimated -
that is the one clear advantage synthesis has over hand labelling.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
CARDS = ROOT / "cards"
OUT = ROOT / "data"

#: Model input. Big enough that a card at 12 % of the frame is still ~13 px
#: across - small, but the colour band survives at that size, which is why the
#: cards were designed around a colour band.
SIZE = 112

ORGANS = ["heart", "brain", "lungs", "liver", "kidney", "arm"]
BACKGROUND = len(ORGANS)  # the 7th class: no card in view
CLASSES = [*ORGANS, "background"]


# ---- the synthetic room ---------------------------------------------------------


def load_real(folder: Path | None) -> list[np.ndarray]:
    """Real camera frames, if any were captured. These do the heavy lifting."""
    if folder is None or not folder.exists():
        return []
    frames = []
    for path in sorted(folder.glob("*.jpg")) + sorted(folder.glob("*.png")):
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is not None:
            frames.append(image)
    return frames


def real_background(frames: list[np.ndarray], rng: np.random.Generator, size: int) -> np.ndarray:
    """A random square crop of a real frame, at a random scale.

    Cropping rather than squashing keeps the aspect ratio of everything in the
    room, and a different crop each time turns a few hundred frames into a much
    larger set of distinct backgrounds.
    """
    frame = frames[int(rng.integers(len(frames)))]
    h, w = frame.shape[:2]
    side = int(rng.integers(min(h, w) // 2, min(h, w) + 1))
    x = int(rng.integers(0, w - side + 1))
    y = int(rng.integers(0, h - side + 1))
    crop = frame[y : y + side, x : x + side]
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32)


def background(rng: np.random.Generator, size: int) -> np.ndarray:
    """A plausible room behind the card: gradient, blobs, grain.

    Not a photograph of a room. The point is only that the model must not learn
    "card = the thing on the plain background", so the background has to carry
    structure, edges and colour of its own.
    """
    base = rng.integers(25, 205, size=3).astype(np.float32)
    img = np.ones((size, size, 3), np.float32) * base

    # a soft directional gradient: one wall is always lit more than the other
    gx, gy = rng.normal(size=2)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    img += ((xx * gx + yy * gy) * rng.uniform(10, 70))[..., None]

    # a few blurred blobs: furniture, a door, a poster
    for _ in range(rng.integers(1, 5)):
        blob = np.zeros((size, size), np.float32)
        cx, cy = rng.integers(0, size, size=2)
        r = int(rng.integers(size // 8, size // 2))
        cv2.circle(blob, (int(cx), int(cy)), r, 1.0, -1)
        blob = cv2.GaussianBlur(blob, (0, 0), rng.uniform(4, 16))
        img += blob[..., None] * rng.normal(0, 28, size=3)

    # Rectangles: a door frame, a book, a laptop, a sheet of paper. Without
    # these the only straight edges in the whole set belong to a card, and the
    # model learns "bright rectangle" instead of "this organ's colour band" -
    # which works perfectly on the held-out set and fires at a passing
    # notebook in the room.
    for _ in range(rng.integers(0, 4)):
        x0, y0 = rng.integers(0, size, size=2)
        w = int(rng.integers(size // 10, size // 2))
        h = int(rng.integers(size // 10, size // 2))
        colour = rng.integers(0, 256, size=3).astype(np.float32)
        patch = np.zeros((size, size), np.float32)
        cv2.rectangle(patch, (int(x0), int(y0)), (int(x0) + w, int(y0) + h), 1.0, -1)
        if rng.random() < 0.4:  # some are outlines, like a door frame
            patch[:] = 0
            cv2.rectangle(
                patch, (int(x0), int(y0)), (int(x0) + w, int(y0) + h), 1.0, int(rng.integers(1, 5))
            )
        patch = cv2.GaussianBlur(patch, (0, 0), rng.uniform(0.4, 2.0))
        img = img * (1 - patch[..., None]) + colour * patch[..., None]

    img += rng.normal(0, 4, img.shape)
    return np.clip(img, 0, 255)


def glare(img: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A bright streak across the card, as a phone screen catches a window."""
    h, w = img.shape[:2]
    layer = np.zeros((h, w), np.float32)
    x0, y0 = rng.integers(0, w), rng.integers(0, h)
    x1, y1 = rng.integers(0, w), rng.integers(0, h)
    cv2.line(layer, (int(x0), int(y0)), (int(x1), int(y1)), 1.0, int(rng.integers(3, max(4, w // 6))))
    layer = cv2.GaussianBlur(layer, (0, 0), rng.uniform(3, 12))
    return np.clip(img + layer[..., None] * rng.uniform(40, 150), 0, 255)


# ---- placing a card -------------------------------------------------------------


def warp_card(card: np.ndarray, rng: np.random.Generator, size: int):
    """Put one card into the frame. Returns (rgb, alpha, box) or None if it did not fit.

    The box comes straight from the warped corners, so it is exact.
    """
    ch, cw = card.shape[:2]
    # How wide the card should end up, as a fraction of the frame.
    frac = rng.uniform(0.12, 0.60)
    target_w = frac * size
    target_h = target_w * ch / cw
    if target_h >= size * 0.95:
        return None

    # Corners of the card, placed as an upright rectangle, then tilted.
    cx = rng.uniform(target_w / 2, size - target_w / 2)
    cy = rng.uniform(target_h / 2, size - target_h / 2)
    half_w, half_h = target_w / 2, target_h / 2
    dst = np.array(
        [
            [cx - half_w, cy - half_h],
            [cx + half_w, cy - half_h],
            [cx + half_w, cy + half_h],
            [cx - half_w, cy + half_h],
        ],
        np.float32,
    )

    # Perspective: nudge each corner. The jitter is proportional to the card's
    # size, so a distant card is not shaken apart.
    dst += rng.normal(0, 0.09 * target_w, dst.shape).astype(np.float32)

    # Rotation about the card's centre: nobody holds a phone square to a camera.
    angle = np.deg2rad(rng.uniform(-25, 25))
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]], np.float32)
    centre = dst.mean(axis=0)
    dst = ((dst - centre) @ rot.T + centre).astype(np.float32)

    if dst.min() < -target_w * 0.25 or dst.max() > size + target_w * 0.25:
        return None

    src = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float32)
    matrix = cv2.getPerspectiveTransform(src, dst)
    rgb = cv2.warpPerspective(card, matrix, (size, size), flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(
        np.full((ch, cw), 255, np.uint8), matrix, (size, size), flags=cv2.INTER_NEAREST
    )

    x0, y0 = dst[:, 0].min(), dst[:, 1].min()
    x1, y1 = dst[:, 0].max(), dst[:, 1].max()
    x0, y0 = max(0.0, x0), max(0.0, y0)
    x1, y1 = min(float(size), x1), min(float(size), y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    box = np.array(
        [((x0 + x1) / 2) / size, ((y0 + y1) / 2) / size, (x1 - x0) / size, (y1 - y0) / size],
        np.float32,
    )
    return rgb.astype(np.float32), (mask.astype(np.float32) / 255.0)[..., None], box


def sample(
    cards: dict[str, np.ndarray],
    rng: np.random.Generator,
    size: int,
    p_background: float,
    real: list[np.ndarray] | None = None,
    p_real: float = 0.6,
):
    """One training example: an image, a class, and a box."""
    img = (
        real_background(real, rng, size) if real and rng.random() < p_real else background(rng, size)
    )
    label, box = BACKGROUND, np.zeros(4, np.float32)

    if rng.random() >= p_background:
        organ = ORGANS[int(rng.integers(len(ORGANS)))]
        placed = warp_card(cards[organ], rng, size)
        if placed is not None:
            card_rgb, alpha, box = placed
            img = img * (1 - alpha) + card_rgb * alpha
            label = ORGANS.index(organ)

    # light: a global gain and offset, then a vignette
    img = img * rng.uniform(0.55, 1.35) + rng.uniform(-35, 35)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    vignette = 1.0 - rng.uniform(0.0, 0.45) * ((xx - 0.5) ** 2 + (yy - 0.5) ** 2) * 4
    img *= vignette[..., None]

    if rng.random() < 0.35:
        img = glare(img, rng)
    blur = rng.uniform(0.0, 1.6)
    if blur > 0.25:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    img += rng.normal(0, rng.uniform(1.5, 9.0), img.shape)
    return np.clip(img, 0, 255).astype(np.uint8), label, box


def load_cards(size: int) -> dict[str, np.ndarray]:
    cards = {}
    for organ in ORGANS:
        path = CARDS / f"{organ}.png"
        if not path.exists():
            raise SystemExit(f"{path} is missing - run `python make_cards.py` first.")
        card = cv2.imread(str(path), cv2.IMREAD_COLOR)
        # Pre-shrink: warping a 600 x 800 card straight down to 112 px aliases.
        scale = (size * 2) / card.shape[1]
        cards[organ] = cv2.resize(card, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cards


def build(n: int, seed: int, size: int, p_background: float, real: list[np.ndarray] | None = None):
    rng = np.random.default_rng(seed)
    cards = load_cards(size)
    images = np.zeros((n, size, size, 3), np.uint8)
    labels = np.zeros(n, np.int64)
    boxes = np.zeros((n, 4), np.float32)
    for i in range(n):
        images[i], labels[i], boxes[i] = sample(cards, rng, size, p_background, real)
    return images, labels, boxes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--train", type=int, default=4200)
    ap.add_argument("--val", type=int, default=900)
    ap.add_argument("--size", type=int, default=SIZE)
    ap.add_argument("--background-share", type=float, default=0.30)
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument(
        "--negatives",
        type=Path,
        default=ROOT / "negatives",
        help="folder of real camera frames (capture_frames.py). Absent = synthetic only.",
    )
    args = ap.parse_args()

    real = load_real(args.negatives)
    if real:
        print(f"{len(real)} real camera frames from {args.negatives}")
    else:
        print(
            f"no real frames in {args.negatives} - the model will not know what a real "
            "camera image looks like.\nRun `python capture_frames.py negatives` first."
        )

    OUT.mkdir(parents=True, exist_ok=True)
    for name, count, seed in (("train", args.train, args.seed), ("val", args.val, args.seed + 1)):
        images, labels, boxes = build(count, seed, args.size, args.background_share, real)
        path = OUT / f"{name}.npz"
        np.savez_compressed(path, images=images, labels=labels, boxes=boxes, classes=np.array(CLASSES))
        counts = {CLASSES[c]: int((labels == c).sum()) for c in range(len(CLASSES))}
        print(f"{path.name}: {count} samples, {path.stat().st_size / 1e6:.1f} MB")
        print(f"   {counts}")


if __name__ == "__main__":
    main()
