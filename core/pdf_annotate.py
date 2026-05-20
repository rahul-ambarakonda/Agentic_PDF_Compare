"""
Annotate Creo review PDFs with color-coded issue markers.
"""

from __future__ import annotations

from pathlib import Path

import fitz

from config import ANNOTATED_PDF_DIR, ISSUE_TYPE_COLORS, TILE_GRID
from core.comparison_layout import ComparisonLayout, comparison_bbox_to_creo_page
from core.tile_overlap import overlap_tile_bbox_to_page

LOCATION_REGIONS: dict[str, tuple[float, float, float, float]] = {
    "top-left": (0.02, 0.02, 0.35, 0.35),
    "top-center": (0.33, 0.02, 0.66, 0.35),
    "top-right": (0.65, 0.02, 0.98, 0.35),
    "center-left": (0.02, 0.33, 0.35, 0.66),
    "center": (0.33, 0.33, 0.66, 0.66),
    "center-right": (0.65, 0.33, 0.98, 0.66),
    "bottom-left": (0.02, 0.65, 0.35, 0.98),
    "bottom-center": (0.33, 0.65, 0.66, 0.98),
    "bottom-right": (0.65, 0.65, 0.98, 0.98),
    "title block": (0.55, 0.72, 0.98, 0.98),
    "title-block": (0.55, 0.72, 0.98, 0.98),
}


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _normalize_bbox(raw: dict | list | None) -> dict[str, float] | None:
    if raw is None:
        return None
    try:
        if isinstance(raw, list) and len(raw) >= 4:
            x0, y0, x1, y1 = raw[:4]
        elif isinstance(raw, dict):
            x0 = raw.get("x_min", raw.get("x0", raw.get("left")))
            y0 = raw.get("y_min", raw.get("y0", raw.get("top")))
            x1 = raw.get("x_max", raw.get("x1", raw.get("right")))
            y1 = raw.get("y_max", raw.get("y1", raw.get("bottom")))
        else:
            return None
        x0, y0, x1, y1 = map(_clamp01, (x0, y0, x1, y1))
        if x1 <= x0:
            x1 = min(1.0, x0 + 0.12)
        if y1 <= y0:
            y1 = min(1.0, y0 + 0.08)
        return {"x_min": x0, "y_min": y0, "x_max": x1, "y_max": y1}
    except (TypeError, ValueError):
        return None


def _location_to_bbox(location: str) -> dict[str, float]:
    loc = location.lower().replace("_", "-")
    for key, box in LOCATION_REGIONS.items():
        if key in loc:
            return {
                "x_min": box[0],
                "y_min": box[1],
                "x_max": box[2],
                "y_max": box[3],
            }
    return {"x_min": 0.33, "y_min": 0.33, "x_max": 0.66, "y_max": 0.66}


def _reconcile_bbox_with_location(bbox: dict[str, float], location: str) -> dict[str, float]:
    """Nudge bbox toward location text when model x/y frame is inconsistent."""
    loc_box = _location_to_bbox(location)
    mid_x = (bbox["x_min"] + bbox["x_max"]) / 2
    loc_mid_x = (loc_box["x_min"] + loc_box["x_max"]) / 2
    mid_y = (bbox["y_min"] + bbox["y_max"]) / 2
    loc_mid_y = (loc_box["y_min"] + loc_box["y_max"]) / 2

    if abs(mid_x - loc_mid_x) > 0.2:
        w = bbox["x_max"] - bbox["x_min"]
        h = bbox["y_max"] - bbox["y_min"]
        lw = loc_box["x_max"] - loc_box["x_min"]
        lh = loc_box["y_max"] - loc_box["y_min"]
        w = min(w, lw * 0.6) if w > 0.02 else lw * 0.35
        h = min(h, lh * 0.6) if h > 0.02 else lh * 0.25
        cx = (loc_box["x_min"] + loc_box["x_max"]) / 2
        cy = (loc_box["y_min"] + loc_box["y_max"]) / 2
        return {
            "x_min": _clamp01(cx - w / 2),
            "y_min": _clamp01(cy - h / 2),
            "x_max": _clamp01(cx + w / 2),
            "y_max": _clamp01(cy + h / 2),
        }
    if abs(mid_y - loc_mid_y) > 0.2:
        return {
            "x_min": bbox["x_min"],
            "y_min": loc_box["y_min"],
            "x_max": bbox["x_max"],
            "y_max": loc_box["y_max"],
        }
    return bbox


def tile_local_to_page(
    bbox: dict[str, float],
    tile_index: int,
    grid: tuple[int, int] = TILE_GRID,
) -> dict[str, float]:
    cols, rows = grid
    row = (tile_index - 1) // cols
    col = (tile_index - 1) % cols
    tw, th = 1.0 / cols, 1.0 / rows
    return {
        "x_min": _clamp01(col * tw + bbox["x_min"] * tw),
        "y_min": _clamp01(row * th + bbox["y_min"] * th),
        "x_max": _clamp01(col * tw + bbox["x_max"] * tw),
        "y_max": _clamp01(row * th + bbox["y_max"] * th),
    }


def resolve_issue_bbox(
    issue: dict,
    tile: int | None = None,
    layout: ComparisonLayout | dict | None = None,
    dpi: int = 150,
) -> dict[str, float]:
    bbox = _normalize_bbox(issue.get("bbox"))
    if bbox is None:
        bbox = _location_to_bbox(issue.get("location", "center"))
    elif not issue.get("_bbox_on_page") and layout is not None:
        if isinstance(layout, dict):
            layout = ComparisonLayout(**layout)
        bbox = comparison_bbox_to_creo_page(bbox, layout)
        loc = issue.get("location", "")
        if loc:
            bbox = _reconcile_bbox_with_location(bbox, loc)
        if tile is not None:
            bbox = tile_local_to_page(bbox, tile)
    elif tile is not None and not issue.get("_bbox_on_page"):
        bbox = tile_local_to_page(bbox, tile)
    return bbox


def _rgb01(name: str) -> tuple[float, float, float]:
    return ISSUE_TYPE_COLORS.get(name, ISSUE_TYPE_COLORS["OTHER"])


def _page_rect_from_bbox(page: fitz.Page, bbox: dict[str, float], dpi: int = 150) -> fitz.Rect:
    """
    Map normalized bbox (0-1, top-left origin, Creo page) to PDF coordinates.
    Matches pdf_to_images rasterization (same DPI, top-left origin).
    """
    r = page.cropbox if page.cropbox else page.rect
    rect = fitz.Rect(
        r.x0 + bbox["x_min"] * r.width,
        r.y0 + bbox["y_min"] * r.height,
        r.x0 + bbox["x_max"] * r.width,
        r.y0 + bbox["y_max"] * r.height,
    )
    if page.rotation:
        rect = rect * page.derotation_matrix
    return rect


def _draw_legend(page: fitz.Page) -> None:
    r = page.rect
    x0, y0 = r.x0 + 8, r.y0 + 8
    line_h = 11
    box_w = 155
    box_h = 8 + line_h * len(ISSUE_TYPE_COLORS)
    legend_rect = fitz.Rect(x0, y0, x0 + box_w, y0 + box_h)
    page.draw_rect(legend_rect, color=(1, 1, 1), fill=(1, 1, 1), width=0.5)
    page.draw_rect(legend_rect, color=(0.2, 0.2, 0.2), width=0.8)
    page.insert_text((x0 + 4, y0 + 10), "Issue legend", fontsize=7, color=(0, 0, 0))
    for i, (itype, rgb) in enumerate(ISSUE_TYPE_COLORS.items()):
        yy = y0 + 18 + i * line_h
        swatch = fitz.Rect(x0 + 6, yy - 7, x0 + 16, yy + 1)
        page.draw_rect(swatch, color=rgb, fill=rgb, width=0.5)
        page.insert_text((x0 + 20, yy), itype.replace("_", " "), fontsize=6.5, color=(0.1, 0.1, 0.1))


def annotate_creo_pdf(
    review_pdf_path: str,
    page_results: list[dict],
    output_path: str | None = None,
    stem: str | None = None,
    dpi: int = 150,
) -> str:
    src = Path(review_pdf_path)
    if stem is None:
        stem = src.stem
    if output_path is None:
        out_dir = Path(ANNOTATED_PDF_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(out_dir / f"{stem}_annotated.pdf")
    else:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(review_pdf_path)
    issue_counter = 0

    for page_result in page_results:
        if page_result.get("error"):
            continue
        page_idx = int(page_result.get("page", 1)) - 1
        if page_idx < 0 or page_idx >= len(doc):
            continue
        page = doc[page_idx]
        tile = page_result.get("tile")
        page_layout = page_result.get("comparison_layout")

        for issue in page_result.get("issues", []):
            if issue.get("type") == "OTHER" and issue.get("location") == "API":
                continue
            itype = str(issue.get("type", "OTHER")).upper()
            itype = itype if itype in ISSUE_TYPE_COLORS else "OTHER"
            color = _rgb01(itype)

            issue_layout = issue.get("comparison_layout") or page_layout
            bbox = resolve_issue_bbox(issue, tile=tile, layout=issue_layout, dpi=dpi)
            rect = _page_rect_from_bbox(page, bbox, dpi=dpi)
            issue_counter += 1

            page.draw_rect(rect, color=color, width=2.5, overlay=True)
            try:
                page.draw_rect(
                    rect, color=color, fill=color, width=0, fill_opacity=0.15, overlay=True
                )
            except TypeError:
                pass

            label = f"{issue_counter}: [{issue.get('zone', '?')}] {itype.replace('_', ' ')}"
            loc = (issue.get("location") or "")[:40]
            if loc:
                label = f"{label} — {loc}"
            label_rect = fitz.Rect(
                rect.x0,
                max(page.rect.y0 + 2, rect.y0 - 14),
                min(page.rect.x1 - 2, rect.x0 + 220),
                rect.y0 - 2,
            )
            if label_rect.y1 <= label_rect.y0:
                label_rect = fitz.Rect(rect.x0, rect.y1 + 2, rect.x0 + 220, rect.y1 + 14)
            page.insert_textbox(
                label_rect, label, fontsize=6, color=(0, 0, 0), align=fitz.TEXT_ALIGN_LEFT
            )

        if page_result.get("page_has_issues"):
            _draw_legend(page)

    doc.save(output_path, garbage=4, deflate=True)
    doc.close()
    return output_path


def layout_to_dict(layout: ComparisonLayout) -> dict:
    return {
        "ref_panel_width": layout.ref_panel_width,
        "review_panel_width": layout.review_panel_width,
        "label_bar_height": layout.label_bar_height,
        "total_width": layout.total_width,
        "total_height": layout.total_height,
        "divider_width": layout.divider_width,
    }


def transform_issues_to_page_coords(
    issues: list[dict],
    layout: ComparisonLayout,
    tile_index: int | None = None,
    tile_info: dict | None = None,
) -> list[dict]:
    """Apply comparison -> Creo page bbox mapping (overlap tile or legacy grid)."""
    out = []
    for issue in issues:
        issue = dict(issue)
        bbox = _normalize_bbox(issue.get("bbox"))
        if bbox:
            bbox = comparison_bbox_to_creo_page(bbox, layout)
            loc = issue.get("location", "")
            if loc:
                bbox = _reconcile_bbox_with_location(bbox, loc)
            if tile_info is not None:
                bbox = overlap_tile_bbox_to_page(bbox, tile_info)
            elif tile_index is not None:
                bbox = tile_local_to_page(bbox, tile_index)
            issue["bbox"] = bbox
            issue["_bbox_on_page"] = True
        if tile_info and tile_info.get("zone"):
            issue["tile_zone"] = tile_info["zone"]
            issue["zone"] = tile_info["zone"]
        issue["comparison_layout"] = layout_to_dict(layout)
        out.append(issue)
    return out
