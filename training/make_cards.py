#!/usr/bin/env python3
"""Draw the six organ cards: the physical objects the detector is trained on.

    python make_cards.py            # writes cards/<organ>.png and cards/sheet.png

A card is shown on a phone screen (or printed) and held up to the camera; the
detector recognises which one it is and the app opens that module. They are
*designed*, not photographed, for the same reason an ArUco marker is designed:
a card has to be told apart at arm's length, in a webcam picture, in whatever
light the room has. Three things do that work:

* **a wide band of one saturated colour per organ** - the single strongest cue
  at low resolution, and the one that survives blur and poor light;
* **a white panel inside it** - gives the card a hard edge to find against any
  wall, and a clean background for the picture;
* **the organ picture on that white**, large - what tells two cards apart when
  the colour is washed out, and what makes the card readable to a person.

The first design put the picture straight onto the colour. It looked right in
a file browser and was useless: the heart drawing is red, and on the
cardiovascular red band it nearly vanished. The white panel exists because of
that.

The organ's own name is printed under the picture. It is deliberately *not* a
cue the model can lean on - at 112 x 112 input the text is a few grey pixels.
It is there so a student knows which card they are holding.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
THUMBS = ROOT.parent / "frontend" / "public" / "content" / "thumbs"
OUT = ROOT / "cards"

CARD_W, CARD_H = 600, 800
BAND = 56  # width of the coloured band around the white panel, in pixels

#: One background per organ, taken from the body-system colours the app already
#: uses, pushed to a saturation a webcam will not wash out.
COLOURS: dict[str, tuple[int, int, int]] = {
    "heart": (198, 40, 50),  # cardiovascular red
    "brain": (102, 61, 196),  # nervous violet
    "lungs": (24, 103, 194),  # respiratory blue
    "liver": (189, 126, 10),  # digestive amber
    "kidney": (14, 131, 94),  # urinary green
    "arm": (191, 83, 18),  # musculoskeletal orange
}

ORGANS = list(COLOURS)


def _font(size: int) -> ImageFont.ImageFont:
    for name in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def _centred(draw: ImageDraw.ImageDraw, y: int, text: str, font, fill) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(((CARD_W - (box[2] - box[0])) // 2, y), text, font=font, fill=fill)


def card(organ: str) -> Image.Image:
    """One card, ready to show on a phone."""
    colour = COLOURS[organ]
    im = Image.new("RGB", (CARD_W, CARD_H), colour)
    draw = ImageDraw.Draw(im)

    # The white panel: a hard edge against any wall, and contrast for the picture.
    draw.rounded_rectangle(
        [BAND, BAND, CARD_W - BAND - 1, CARD_H - BAND - 1], radius=28, fill=(255, 255, 255)
    )

    thumb = Image.open(THUMBS / f"{organ}.png").convert("RGBA")
    side = 400
    thumb = thumb.resize((side, side), Image.LANCZOS)
    im.paste(thumb, ((CARD_W - side) // 2, 130), thumb)

    _centred(draw, 560, organ.upper(), _font(66), colour)
    _centred(draw, 660, "AnatoMotion", _font(22), (120, 120, 130))
    return im


def contact_sheet(images: dict[str, Image.Image]) -> Image.Image:
    """All six on one page, for printing or flicking through on a phone."""
    cols, rows = 3, 2
    pad = 24
    w = cols * CARD_W + (cols + 1) * pad
    h = rows * CARD_H + (rows + 1) * pad
    sheet = Image.new("RGB", (w, h), (255, 255, 255))
    for i, organ in enumerate(ORGANS):
        x = pad + (i % cols) * (CARD_W + pad)
        y = pad + (i // cols) * (CARD_H + pad)
        sheet.paste(images[organ], (x, y))
    return sheet


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    images = {}
    for organ in ORGANS:
        im = card(organ)
        images[organ] = im
        im.save(OUT / f"{organ}.png")
        print(f"cards/{organ}.png")
    contact_sheet(images).save(OUT / "sheet.png")
    (OUT / "cards.json").write_text(
        json.dumps({"organs": ORGANS, "colours": {k: list(v) for k, v in COLOURS.items()}}, indent=2) + "\n"
    )
    print("cards/sheet.png")
    print(f"\n{len(ORGANS)} cards in {OUT}")


if __name__ == "__main__":
    main()
