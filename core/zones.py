"""
PDF zone grid (A0, B1, …) and duplicate issue removal in overlap regions.
"""

from __future__ import annotations

from difflib import SequenceMatcher

def col_to_letter(col: int) -> str:
    """0 -> A, 1 -> B, … 25 -> Z, 26 -> AA."""
    col += 1
    letters = ""
    while col > 0:
        col, rem = divmod(col - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def grid_to_zone(col: int, row: int) -> str:
    """Column letter + row number, e.g. A0, B2."""
    return f"{col_to_letter(col)}{row}"


def bbox_to_zone(bbox: dict[str, float], grid: tuple[int, int] = (2, 2)) -> str:
    """Map bbox center to zone label on the Creo page."""
    cols, rows = grid
    cx = (bbox["x_min"] + bbox["x_max"]) / 2
    cy = (bbox["y_min"] + bbox["y_max"]) / 2
    col = min(max(int(cx * cols), 0), cols - 1)
    row = min(max(int(cy * rows), 0), rows - 1)
    return grid_to_zone(col, row)


def assign_zones(issues: list[dict], grid: tuple[int, int] = (2, 2)) -> list[dict]:
    """Ensure every issue has a zone field (from tile or bbox center)."""
    out = []
    for issue in issues:
        issue = dict(issue)
        if not issue.get("zone"):
            bbox = issue.get("bbox")
            if bbox:
                issue["zone"] = bbox_to_zone(bbox, grid)
            elif issue.get("tile_zone"):
                issue["zone"] = issue["tile_zone"]
        out.append(issue)
    return out


def _bbox_iou(a: dict[str, float], b: dict[str, float]) -> float:
    x0 = max(a["x_min"], b["x_min"])
    y0 = max(a["y_min"], b["y_min"])
    x1 = min(a["x_max"], b["x_max"])
    y1 = min(a["y_max"], b["y_max"])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if inter <= 0:
        return 0.0
    area_a = (a["x_max"] - a["x_min"]) * (a["y_max"] - a["y_min"])
    area_b = (b["x_max"] - b["x_min"]) * (b["y_max"] - b["y_min"])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _text_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _centroid_distance(a: dict, b: dict) -> float:
    acx = (a["x_min"] + a["x_max"]) / 2
    acy = (a["y_min"] + a["y_max"]) / 2
    bcx = (b["x_min"] + b["x_max"]) / 2
    bcy = (b["y_min"] + b["y_max"]) / 2
    return ((acx - bcx) ** 2 + (acy - bcy) ** 2) ** 0.5


def issues_are_duplicates(
    a: dict,
    b: dict,
    *,
    iou_threshold: float = 0.25,
    dist_threshold: float = 0.08,
) -> bool:
    """True if two issues likely describe the same defect (overlap tile duplicate)."""
    if a.get("type") != b.get("type"):
        return False

    ba, bb = a.get("bbox"), b.get("bbox")
    if ba and bb:
        if _bbox_iou(ba, bb) >= iou_threshold:
            return True
        if _centroid_distance(ba, bb) <= dist_threshold:
            desc_sim = _text_similarity(a.get("description", ""), b.get("description", ""))
            if desc_sim >= 0.55:
                return True

    loc_sim = _text_similarity(a.get("location", ""), b.get("location", ""))
    desc_sim = _text_similarity(a.get("description", ""), b.get("description", ""))
    if loc_sim >= 0.75 and desc_sim >= 0.65:
        return True
    if desc_sim >= 0.88:
        return True
    return False


def _severity_rank(sev: str) -> int:
    return {"HIGH": 3, "MEDIUM": 2, "LOW": 1}.get(sev, 0)


def dedupe_issues(
    issues: list[dict],
    *,
    iou_threshold: float = 0.25,
) -> list[dict]:
    """Remove duplicate issues found in overlapping tile regions. Keeps higher severity."""
    kept: list[dict] = []
    for issue in issues:
        duplicate_idx = None
        for i, existing in enumerate(kept):
            if issues_are_duplicates(issue, existing, iou_threshold=iou_threshold):
                duplicate_idx = i
                break
        if duplicate_idx is None:
            kept.append(issue)
            continue
        existing = kept[duplicate_idx]
        if _severity_rank(issue.get("severity", "")) > _severity_rank(existing.get("severity", "")):
            kept[duplicate_idx] = issue
        elif _severity_rank(issue.get("severity", "")) == _severity_rank(existing.get("severity", "")):
            # Prefer issue with tighter bbox (smaller area)
            ba, bb = issue.get("bbox"), existing.get("bbox")
            if ba and bb:
                area_a = (ba["x_max"] - ba["x_min"]) * (ba["y_max"] - ba["y_min"])
                area_b = (bb["x_max"] - bb["x_min"]) * (bb["y_max"] - bb["y_min"])
                if area_a < area_b:
                    kept[duplicate_idx] = issue
    return kept
