"""Turns downloaded bytes into the pictures the kit draws, and lays candidates out on a sheet for the agent to look at."""
import io
import warnings
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

Image.MAX_IMAGE_PIXELS = 120_000_000
TILE, LABEL, SIDE = 250, 26, 90


def open_picture(data: bytes) -> Image.Image:
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        im = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        im.draft("RGB", (3400, 3400))
        return ImageOps.exif_transpose(im).convert("RGB")


def save_for_kit(data: bytes, out: Path, focus_x: float = 0.5) -> tuple[int, int]:
    """The kit crops around the middle, so the subject is brought there first (never narrower than 4:5)."""
    im = open_picture(data)
    w, h = im.size
    if min(w, h) < 600:
        raise ValueError(f"picture is too small: {w}x{h}")
    fx = min(1.0, max(0.0, focus_x))
    keep = min(w, max(round(2 * min(fx, 1 - fx) * w), round(h * 0.8)))
    left = min(w - keep, max(0, round(fx * w - keep / 2)))
    im = im.crop((left, 0, left + keep, h))
    im.thumbnail((3200, 2600), Image.LANCZOS)
    im.save(out, "JPEG", quality=91, subsampling=0)
    return im.size


def candidate_sheet(rows: list[tuple[str, list[bytes | None]]], out: Path) -> None:
    """One row per scene; tile k of a row is candidate k."""
    cols = max(len(tiles) for _, tiles in rows)
    sheet = Image.new("RGB", (SIDE + cols * TILE, len(rows) * (TILE + LABEL)), "#202020")
    d, font = ImageDraw.Draw(sheet), ImageFont.load_default(20)
    for r, (label, tiles) in enumerate(rows):
        y = r * (TILE + LABEL)
        d.text((8, y + TILE // 2), label, fill="#ffd54a", font=font)
        for k, data in enumerate(tiles):
            x = SIDE + k * TILE
            d.text((x + 6, y + 1), str(k), fill="white", font=font)
            try:
                im = open_picture(data) if data else None
            except Exception:  # a broken thumbnail is just an empty tile
                im = None
            if im:
                im.thumbnail((TILE - 6, TILE - 4), Image.LANCZOS)
                sheet.paste(im, (x + (TILE - im.width) // 2, y + LABEL + (TILE - im.height) // 2))
    sheet.save(out, "JPEG", quality=85)


def tile_sheet(labels: list[str], tiles: list[Image.Image], out: Path, columns: int = 3) -> None:
    """Finished pictures side by side, each under its label."""
    w, h, font = max(t.width for t in tiles) + 8, max(t.height for t in tiles) + LABEL + 8, ImageFont.load_default(24)
    sheet = Image.new("RGB", (w * min(columns, len(tiles)), h * -(-len(tiles) // columns)), "#404040")
    d = ImageDraw.Draw(sheet)
    for k, (label, t) in enumerate(zip(labels, tiles)):
        x, y = k % columns * w, k // columns * h
        d.text((x + 8, y), label, fill="#ffd54a", font=font)
        sheet.paste(t, (x + 4, y + LABEL + 4))
    sheet.save(out, "JPEG", quality=90)
