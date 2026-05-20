"""
Overlapping tile extraction for full-page coverage with offset-tolerant QA.
"""

from __future__ import annotations

from dataclasses import dataclass

from config import TILE_GRID, TILE_OVERLAP_RATIO
from core.image_utils import _bytes_to_image, _image_to_bytes
from core.zones import grid_to_zone


@dataclass
class TileInfo:
    """One overlapping crop of a page image."""

    index: int  # 1-based, row-major
    row: int
    col: int
    zone: str  # e.g. A0, B1
    x0: int
    y0: int
    x1: int
    y1: int
    page_w: int
    page_h: int

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "row": self.row,
            "col": self.col,
            "zone": self.zone,
            "x0": self.x0,
            "y0": self.y0,
            "x1": self.x1,
            "y1": self.y1,
            "page_w": self.page_w,
            "page_h": self.page_h,
        }


def tile_info_from_dict(d: dict) -> TileInfo:
    return TileInfo(**{k: d[k] for k in TileInfo.__dataclass_fields__})


def tile_image_overlap(
    img_bytes: bytes,
    grid: tuple[int, int] = TILE_GRID,
    overlap_ratio: float = TILE_OVERLAP_RATIO,
) -> list[tuple[bytes, TileInfo]]:
    """
    Split a page into overlapping tiles so boundary/offset issues are not missed.

    Each tile extends by overlap_ratio beyond its grid cell on each side (clamped to page).
    Returns (tile_png_bytes, TileInfo) in row-major order.
    """
    img = _bytes_to_image(img_bytes)
    w, h = img.size
    cols, rows = grid
    base_tw = w / cols
    base_th = h / rows
    pad_x = int(base_tw * overlap_ratio)
    pad_y = int(base_th * overlap_ratio)

    tiles: list[tuple[bytes, TileInfo]] = []
    idx = 0
    for row in range(rows):
        for col in range(cols):
            idx += 1
            cx0 = int(col * base_tw)
            cy0 = int(row * base_th)
            cx1 = int((col + 1) * base_tw)
            cy1 = int((row + 1) * base_th)

            x0 = max(0, cx0 - pad_x)
            y0 = max(0, cy0 - pad_y)
            x1 = min(w, cx1 + pad_x)
            y1 = min(h, cy1 + pad_y)

            crop = img.crop((x0, y0, x1, y1))
            info = TileInfo(
                index=idx,
                row=row,
                col=col,
                zone=grid_to_zone(col, row),
                x0=x0,
                y0=y0,
                x1=x1,
                y1=y1,
                page_w=w,
                page_h=h,
            )
            tiles.append((_image_to_bytes(crop), info))
    return tiles


def overlap_tile_bbox_to_page(bbox: dict[str, float], tile_info: dict | TileInfo) -> dict[str, float]:
    """Map normalized bbox on an overlap tile crop to full-page normalized coords."""
    if isinstance(tile_info, dict):
        tile_info = tile_info_from_dict(tile_info)
    tw = tile_info.x1 - tile_info.x0
    th = tile_info.y1 - tile_info.y0
    pw, ph = tile_info.page_w, tile_info.page_h

    def clamp(v: float) -> float:
        return max(0.0, min(1.0, v))

    return {
        "x_min": clamp((tile_info.x0 + bbox["x_min"] * tw) / pw),
        "y_min": clamp((tile_info.y0 + bbox["y_min"] * th) / ph),
        "x_max": clamp((tile_info.x0 + bbox["x_max"] * tw) / pw),
        "y_max": clamp((tile_info.y0 + bbox["y_max"] * th) / ph),
    }
