"""
Map VLM bounding boxes from comparison images to Creo PDF page coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass

from config import DIVIDER_WIDTH


@dataclass
class ComparisonLayout:
    """Pixel geometry of a side-by-side comparison image (before VLM resize)."""

    ref_panel_width: int
    review_panel_width: int
    label_bar_height: int
    total_width: int
    total_height: int
    divider_width: int = DIVIDER_WIDTH

    @property
    def creo_x0_norm(self) -> float:
        return (self.ref_panel_width + self.divider_width) / self.total_width

    @property
    def creo_y0_norm(self) -> float:
        return self.label_bar_height / self.total_height

    @property
    def creo_width_norm(self) -> float:
        return self.review_panel_width / self.total_width

    @property
    def creo_height_norm(self) -> float:
        return (self.total_height - self.label_bar_height) / self.total_height


def layout_from_comparison_bytes(comp_bytes: bytes) -> ComparisonLayout | None:
    """Recover layout from a saved comparison JPEG/PNG if dimensions only."""
    import io

    from PIL import Image

    img = Image.open(io.BytesIO(comp_bytes))
    return ComparisonLayout(
        ref_panel_width=img.width // 2,
        review_panel_width=img.width // 2,
        label_bar_height=0,
        total_width=img.width,
        total_height=img.height,
    )


def comparison_bbox_to_creo_page(
    bbox: dict[str, float],
    layout: ComparisonLayout,
) -> dict[str, float]:
    """
    Convert normalized bbox from the VLM comparison image to normalized 0-1
    coordinates on the Creo PDF page alone.

    Handles both:
    - Coordinates relative to the full side-by-side image (common model behavior)
    - Coordinates relative to the Creo panel only (per prompt)
    """
    cx0 = layout.creo_x0_norm
    cy0 = layout.creo_y0_norm
    cw = layout.creo_width_norm
    ch = layout.creo_height_norm

    xm = bbox["x_min"]
    ym = bbox["y_min"]
    xM = bbox["x_max"]
    yM = bbox["y_max"]
    mid_x = (xm + xM) / 2
    mid_y = (ym + yM) / 2

    # --- X axis ---
    if mid_x >= cx0 - 0.08:
        # Bbox center sits on the Creo (right) panel in full-image space
        xm = (xm - cx0) / cw
        xM = (xM - cx0) / cw
    elif xM <= cx0 + 0.05:
        # Entirely on reference (left) panel — model used wrong horizontal frame;
        # keep values as Creo-local (cannot shift from ref panel reliably)
        pass
    else:
        # Spans divider; clamp to Creo panel
        xm = max(0.0, (xm - cx0) / cw)
        xM = min(1.0, (xM - cx0) / cw)

    # --- Y axis (remove label bar if coords use full image height) ---
    if mid_y >= cy0 + ch * 0.15 or yM > 1.0 or (ym >= cy0 and yM > ch):
        ym = (ym - cy0) / ch
        yM = (yM - cy0) / ch
    elif ym >= cy0 * 0.5 and ym < cy0:
        ym = (ym - cy0) / ch
        yM = (yM - cy0) / ch

    return _clamp_bbox(xm, ym, xM, yM)


def _clamp_bbox(xm: float, ym: float, xM: float, yM: float) -> dict[str, float]:
    xm, ym, xM, yM = max(0.0, min(1.0, xm)), max(0.0, min(1.0, ym)), max(0.0, min(1.0, xM)), max(0.0, min(1.0, yM))
    if xM <= xm:
        xM = min(1.0, xm + 0.08)
    if yM <= ym:
        yM = min(1.0, ym + 0.06)
    return {"x_min": xm, "y_min": ym, "x_max": xM, "y_max": yM}
