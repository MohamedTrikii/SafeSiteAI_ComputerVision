"""Evidence of an alert: the annotated frame and a close-up of the person, saved as JPEG.

Annotated frame: the zone in yellow, every person in green, the person concerned in red with the alert's detail.
Close-up: the person's box with a 25 % margin, at least 256 px high. A capacity alert concerns the zone: no close-up.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

YELLOW, GREEN, RED = (255, 200, 0), (40, 200, 80), (230, 30, 30)


def _label(draw: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, size: int) -> None:
    """White text on a red band whose bottom-left corner is xy (kept inside the image)."""
    font = ImageFont.load_default(size=size)
    w = draw.textlength(text, font=font)
    x, y = max(0.0, xy[0]), max(0.0, xy[1] - size * 1.4)
    draw.rectangle((x, y, x + w + size * 0.6, y + size * 1.4), fill=RED)
    draw.text((x + size * 0.3, y + size * 0.15), text, fill=(255, 255, 255), font=font)


def save(image: Image.Image, folder: Path, polygon: list[list[float]], persons: list[tuple[float, ...]],
         box: tuple[float, ...] | None, detail: str) -> tuple[Path, Path | None]:
    folder.mkdir(parents=True, exist_ok=True)
    img = image.convert("RGB")
    width = max(2, round(min(img.size) / 300))
    shot = img.copy()
    d = ImageDraw.Draw(shot)
    d.line([tuple(p) for p in polygon] + [tuple(polygon[0])], fill=YELLOW, width=width)
    for b in persons:
        if box is None or tuple(b) != tuple(box):
            d.rectangle(b, outline=GREEN, width=width)
    size = max(14, round(min(img.size) / 40))         # readable on a phone: about 2.5 % of the image
    if box is not None:
        d.rectangle(box, outline=RED, width=width + 1)
        _label(d, (box[0], box[1]), detail, size)
    else:
        _label(d, (0, size * 1.4), detail, size)
    snapshot = folder / "snapshot.jpg"
    shot.save(snapshot, quality=85)

    crop_path = None
    if box is not None:
        x0, y0, x1, y1 = box
        mx, my = (x1 - x0) * 0.25, (y1 - y0) * 0.25
        c = img.crop((max(0, x0 - mx), max(0, y0 - my), min(img.width, x1 + mx), min(img.height, y1 + my)))
        if c.height and c.height < 256:
            c = c.resize((max(1, round(c.width * 256 / c.height)), 256))
        crop_path = folder / "crop.jpg"
        c.save(crop_path, quality=90)
    return snapshot, crop_path
