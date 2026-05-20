"""Discover matching PDF pairs from reference and review folders."""

from pathlib import Path


def discover_pdf_pairs(
    ref_dir: str | Path,
    review_dir: str | Path,
) -> tuple[list[tuple[str, Path, Path]], list[str], list[str]]:
    """
    Match PDFs by filename between reference and review folders.

    Returns:
        List of (stem, ref_path, review_path) sorted by stem.
    """
    ref_path = Path(ref_dir)
    review_path = Path(review_dir)

    if not ref_path.is_dir():
        raise FileNotFoundError(f"Reference folder not found: {ref_path.resolve()}")
    if not review_path.is_dir():
        raise FileNotFoundError(f"Review folder not found: {review_path.resolve()}")

    ref_by_name = {p.name: p for p in ref_path.glob("*.pdf")}
    review_by_name = {p.name: p for p in review_path.glob("*.pdf")}

    common = sorted(set(ref_by_name) & set(review_by_name))
    if not common:
        raise FileNotFoundError(
            f"No matching PDF filenames in {ref_path.resolve()} and {review_path.resolve()}"
        )

    only_ref = sorted(set(ref_by_name) - set(review_by_name))
    only_review = sorted(set(review_by_name) - set(ref_by_name))

    pairs = []
    for name in common:
        stem = Path(name).stem
        pairs.append((stem, ref_by_name[name], review_by_name[name]))

    return pairs, only_ref, only_review
