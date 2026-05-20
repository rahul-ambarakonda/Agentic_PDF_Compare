"""
Handles all image manipulation:
- create_comparison_image: Side-by-side composite with labeled headers
- tile_image: Splits an image into a 2x2 grid for detailed analysis
"""

import io
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import (
    DIVIDER_WIDTH,
    LABEL_BAR_HEIGHT,
    LABEL_BAR_HEIGHT_COMPACT,
    REFERENCE_LABEL,
    REFERENCE_LABEL_COLOR,
    REVIEW_LABEL,
    REVIEW_LABEL_COLOR,
    TILE_GRID,
)
from core.comparison_layout import ComparisonLayout


def _bytes_to_image(img_bytes: bytes) -> Image.Image:
    return Image.open(io.BytesIO(img_bytes)).convert("RGB")


def _image_to_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _load_label_font(size: int = 28) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Try common system font paths (Linux, macOS, Windows), then default."""
    candidates = []
    if sys.platform == "win32":
        windir = Path(os.environ.get("WINDIR", "C:/Windows"))
        candidates.extend(
            [
                windir / "Fonts" / "arialbd.ttf",
                windir / "Fonts" / "Arial Bold.ttf",
            ]
        )
    elif sys.platform == "darwin":
        candidates.extend(
            [
                Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
                Path("/Library/Fonts/Arial Bold.ttf"),
            ]
        )
    else:
        candidates.extend(
            [
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
            ]
        )

    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)

    return ImageFont.load_default()


def create_comparison_image(
    ref_bytes: bytes,
    review_bytes: bytes,
    label_suffix: str = "",
    compact: bool = False,
) -> tuple[bytes, ComparisonLayout]:
    """
    Creates a side-by-side comparison image.
    Left = Reference (green label), Right = Creo review (red label).

    Args:
        ref_bytes: PNG bytes of reference page
        review_bytes: PNG bytes of Creo page
        label_suffix: Optional string appended to both labels (e.g. " — Quadrant 1")

    Returns:
        (PNG bytes of the combined comparison image, layout for bbox mapping)
    """
    ref_img = _bytes_to_image(ref_bytes)
    review_img = _bytes_to_image(review_bytes)

    # Normalize heights
    target_h = max(ref_img.height, review_img.height)
    ref_img = ref_img.resize(
        (int(ref_img.width * target_h / ref_img.height), target_h),
        Image.LANCZOS,
    )
    review_img = review_img.resize(
        (int(review_img.width * target_h / review_img.height), target_h),
        Image.LANCZOS,
    )

    bar_h = LABEL_BAR_HEIGHT_COMPACT if compact else LABEL_BAR_HEIGHT
    font_size = 14 if compact else 28
    total_w = ref_img.width + DIVIDER_WIDTH + review_img.width
    total_h = target_h + bar_h

    combined = Image.new("RGB", (total_w, total_h), "white")
    draw = ImageDraw.Draw(combined)
    font = _load_label_font(font_size)

    # Draw labels
    ref_label = REFERENCE_LABEL + label_suffix
    review_label = REVIEW_LABEL + label_suffix
    ty = 8 if compact else 15
    draw.text((10, ty), ref_label, fill=REFERENCE_LABEL_COLOR, font=font)
    draw.text(
        (ref_img.width + DIVIDER_WIDTH + 10, ty),
        review_label,
        fill=REVIEW_LABEL_COLOR,
        font=font,
    )

    # Draw divider
    draw.rectangle(
        [ref_img.width, 0, ref_img.width + DIVIDER_WIDTH, total_h],
        fill=(180, 180, 180),
    )

    # Paste images
    combined.paste(ref_img, (0, bar_h))
    combined.paste(review_img, (ref_img.width + DIVIDER_WIDTH, bar_h))

    layout = ComparisonLayout(
        ref_panel_width=ref_img.width,
        review_panel_width=review_img.width,
        label_bar_height=bar_h,
        total_width=total_w,
        total_height=total_h,
        divider_width=DIVIDER_WIDTH,
    )
    return _image_to_bytes(combined), layout


def tile_image(img_bytes: bytes, grid: tuple = TILE_GRID) -> list[bytes]:
    """
    Splits an image into a grid of tiles for detailed sub-region analysis.

    Args:
        img_bytes: PNG bytes of the full page image
        grid: Tuple (cols, rows). Default from config TILE_GRID.

    Returns:
        List of PNG bytes, one per tile (row-major order)
    """
    img = _bytes_to_image(img_bytes)
    w, h = img.size
    cols, rows = grid
    tile_w, tile_h = w // cols, h // rows
    tiles = []

    for row in range(rows):
        for col in range(cols):
            box = (
                col * tile_w,
                row * tile_h,
                (col + 1) * tile_w,
                (row + 1) * tile_h,
            )
            tile = img.crop(box)
            tiles.append(_image_to_bytes(tile))

    return tiles
