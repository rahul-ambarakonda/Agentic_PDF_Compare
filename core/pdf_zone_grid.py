"""
Extract zone grid labels (A, B, C … and 1, 2, 3 …) from drawing PDF borders
and map issue bboxes to sheet zones like B4.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import fitz

from core.zones import col_to_letter


@dataclass
class SheetZoneGrid:
    """Zone grid read from PDF margin labels (or inferred from border positions)."""

    col_labels: list[str] = field(default_factory=list)  # A, B, C, D
    row_labels: list[str] = field(default_factory=list)  # 1, 2, 3, 4
    col_bounds: list[float] = field(default_factory=list)  # x edges 0-1, len = cols+1
    row_bounds: list[float] = field(default_factory=list)  # y edges 0-1, len = rows+1
    source: str = "computed"

    def to_dict(self) -> dict:
        return {
            "col_labels": self.col_labels,
            "row_labels": self.row_labels,
            "col_bounds": self.col_bounds,
            "row_bounds": self.row_bounds,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, d: dict) -> SheetZoneGrid:
        return cls(
            col_labels=d.get("col_labels", []),
            row_labels=d.get("row_labels", []),
            col_bounds=d.get("col_bounds", []),
            row_bounds=d.get("row_bounds", []),
            source=d.get("source", "computed"),
        )


def _norm_x(x: float, page_w: float) -> float:
    return max(0.0, min(1.0, x / page_w))


def _norm_y(y: float, page_h: float) -> float:
    return max(0.0, min(1.0, y / page_h))


def _cluster_margin_positions(
    items: list[tuple[float, str]],
    *,
    min_gap: float = 0.04,
    numeric: bool = False,
) -> list[tuple[float, str]]:
    """
    Cluster margin labels. For rows (numeric=True), group by label value first
    so repeated '1' at different Y positions become one row.
    """
    if not items:
        return []

    if numeric:
        by_label: dict[str, list[float]] = {}
        for pos, label in items:
            by_label.setdefault(label, []).append(pos)
        merged = [
            (sum(positions) / len(positions), label)
            for label, positions in sorted(by_label.items(), key=lambda x: int(x[0]))
        ]
        return merged

    items = sorted(items, key=lambda t: t[0])
    merged: list[tuple[float, str]] = []
    bucket_pos: list[float] = []
    bucket_labels: list[str] = []

    def flush():
        if not bucket_pos:
            return
        pos = sum(bucket_pos) / len(bucket_pos)
        label = bucket_labels[0]
        for lb in bucket_labels:
            if lb.isalpha() and lb not in ("L", "I", "O"):
                label = lb
                break
        merged.append((pos, label))

    for pos, label in items:
        if bucket_pos and pos - bucket_pos[-1] > min_gap:
            flush()
            bucket_pos, bucket_labels = [], []
        bucket_pos.append(pos)
        bucket_labels.append(label)
    flush()
    return merged


def _bounds_from_centers(centers: list[float]) -> list[float]:
    """Build 0-1 boundary edges from cell center positions."""
    if not centers:
        return [0.0, 1.0]
    if len(centers) == 1:
        return [0.0, 1.0]
    bounds = [0.0]
    for i in range(len(centers) - 1):
        bounds.append((centers[i] + centers[i + 1]) / 2)
    bounds.append(1.0)
    return bounds


def extract_sheet_zone_grid(pdf_path: str, page_index: int = 0) -> SheetZoneGrid:
    """
    Read column letters (top/bottom border) and row numbers (left/right border)
    from PDF text, then build zone boundaries.
    """
    doc = fitz.open(pdf_path)
    page = doc[page_index]
    pw, ph = page.rect.width, page.rect.height

    col_items: list[tuple[float, str]] = []
    row_items: list[tuple[float, str]] = []

    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "").strip().upper()
                if not text:
                    continue
                bbox = span["bbox"]
                cx = _norm_x((bbox[0] + bbox[2]) / 2, pw)
                cy = _norm_y((bbox[1] + bbox[3]) / 2, ph)

                # Column letters on top or bottom margin
                if re.match(r"^[A-Z]$", text) and (cy < 0.14 or cy > 0.86):
                    col_items.append((cx, text))
                # Row numbers on left or right margin
                if re.match(r"^\d{1,2}$", text) and (cx < 0.14 or cx > 0.86):
                    row_items.append((cy, text))

    doc.close()

    cols = _cluster_margin_positions(col_items)
    rows = _cluster_margin_positions(row_items, numeric=True)

    grid = SheetZoneGrid(source="pdf_text")

    if cols:
        col_centers = [c[0] for c in cols]
        grid.col_labels = []
        for i, (_, lbl) in enumerate(cols):
            if lbl.isalpha() and lbl not in ("L", "I", "O") and len(lbl) == 1:
                grid.col_labels.append(lbl)
            else:
                grid.col_labels.append(col_to_letter(i))
        grid.col_bounds = _bounds_from_centers(col_centers)
    else:
        grid.col_labels = ["A", "B", "C", "D"]
        grid.col_bounds = [0.0, 0.25, 0.5, 0.75, 1.0]

    rows = _prune_margin_rows(rows)

    if rows and _rows_look_like_sheet_grid(rows):
        row_centers = [r[0] for r in rows]
        grid.row_labels = [r[1] for r in rows]
        grid.row_bounds = _bounds_from_centers(row_centers)
    else:
        nrows = 4
        grid.row_labels = [str(i) for i in range(1, nrows + 1)]
        grid.row_bounds = [i / nrows for i in range(nrows + 1)]
        if rows:
            grid.source = "pdf_text+inferred_rows"
        else:
            grid.source = "inferred"

    return grid


def _prune_margin_rows(rows: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """Keep left-margin row markers; drop scattered detail-view numbers."""
    left = [(p, lbl) for p, lbl in rows if p < 0.12]
    if len(left) >= 2:
        return left
    return rows


def _rows_look_like_sheet_grid(rows: list[tuple[float, str]]) -> bool:
    """True when margin numbers look like a zone row index (1,2,3…), not random detail IDs."""
    try:
        labels = sorted({int(lbl) for _, lbl in rows})
    except ValueError:
        return False
    if len(labels) < 2 or labels[0] != 1 or len(labels) > 8:
        return False
    gaps = [labels[i + 1] - labels[i] for i in range(len(labels) - 1)]
    return max(gaps) <= 2


def _zone_index(value: float, bounds: list[float]) -> int:
    idx = 0
    for i in range(len(bounds) - 1):
        if value >= bounds[i] and value < bounds[i + 1]:
            return i
        if value >= bounds[-2]:
            return len(bounds) - 2
    return min(idx, len(bounds) - 2)


def bbox_to_sheet_zone(bbox: dict[str, float], grid: SheetZoneGrid) -> str:
    """Map bbox center to sheet zone label e.g. B4 (column B, row 4)."""
    cx = (bbox["x_min"] + bbox["x_max"]) / 2
    cy = (bbox["y_min"] + bbox["y_max"]) / 2
    ci = _zone_index(cx, grid.col_bounds)
    ri = _zone_index(cy, grid.row_bounds)
    ci = min(ci, len(grid.col_labels) - 1)
    ri = min(ri, len(grid.row_labels) - 1)
    return f"{grid.col_labels[ci]}{grid.row_labels[ri]}"


def zone_from_location_text(location: str) -> str | None:
    """Parse zone from location string (e.g. 'detail 2A', 'zone B4')."""
    if not location:
        return None
    loc = location.upper()
    m = re.search(r"\b([1-9]\d?[A-Z])\b", loc)
    if m:
        return m.group(1)
    m = re.search(r"\b([A-Z][1-9]\d?)\b", loc)
    if m:
        return m.group(1)
    m = re.search(r"ZONE\s*([A-Z][1-9]\d?|[1-9]\d?[A-Z])", loc)
    if m:
        return m.group(1)
    return None


def assign_sheet_zones(
    issues: list[dict],
    grid: SheetZoneGrid,
) -> list[dict]:
    """Set issue zone from PDF border grid (preferred) or location hint."""
    out = []
    for issue in issues:
        issue = dict(issue)
        loc = issue.get("location", "")
        zone = zone_from_location_text(loc)
        bbox = issue.get("bbox")
        if zone is None and bbox and grid.col_bounds:
            zone = bbox_to_sheet_zone(bbox, grid)
        if zone is None and issue.get("tile_zone"):
            zone = issue["tile_zone"]
        if zone:
            issue["zone"] = zone
            issue["sheet_zone"] = zone
        out.append(issue)
    return out
