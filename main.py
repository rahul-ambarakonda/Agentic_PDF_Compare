# main.py
# CLI Usage:
#   python main.py --provider ollama --fast
#   python main.py --provider gemini

import json
import os
import time
from pathlib import Path

import click
from rich.console import Console
from tqdm import tqdm

from config import (
    ENABLE_ANNOTATION,
    GEMINI_MODEL,
    OLLAMA_MODEL,
    OUTPUT_DIR,
    REFERENCE_PDF_DIR,
    REVIEW_PDF_DIR,
    SAVE_COMPARISON_IMAGES,
    TILE_GRID,
    VLM_PROVIDER,
    resolve_vlm_config,
)
from core.image_utils import create_comparison_image
from core.ollama_turboquant import turboquant_status_message
from core.comparison_layout import ComparisonLayout
from core.pdf_annotate import (
    annotate_creo_pdf,
    layout_to_dict,
    transform_issues_to_page_coords,
)
from core.tile_overlap import tile_image_overlap
from core.pdf_zone_grid import assign_sheet_zones, extract_sheet_zone_grid
from core.zones import dedupe_issues
from core.pdf_paths import discover_pdf_pairs
from core.pdf_utils import pdf_to_images
from core.qa_agent import analyze_page
from core.report import generate_report

console = Console()


def merge_tile_results(tile_results: list[dict], page_num: int, sheet_grid) -> dict:
    """Merge overlapping tile results, dedupe overlap duplicates, assign sheet zones."""
    all_issues = []
    total_sec = 0.0
    for t in tile_results:
        total_sec += t.get("inference_sec", 0) or 0
        layout_data = t.get("comparison_layout")
        tile_info = t.get("tile_info")
        issues = t.get("issues", [])
        if layout_data and issues:
            layout = ComparisonLayout(**layout_data)
            issues = transform_issues_to_page_coords(
                issues, layout, tile_info=tile_info
            )
        all_issues.extend(issues)

    all_issues = dedupe_issues(all_issues)
    all_issues = assign_sheet_zones(all_issues, sheet_grid)

    return {
        "page": page_num,
        "page_has_issues": bool(all_issues),
        "issues": all_issues,
        "summary": " | ".join(t.get("summary", "") for t in tile_results if t.get("summary")),
        "inference_sec": round(total_sec, 1),
        "sheet_grid": sheet_grid.to_dict(),
        "zone_grid": _format_sheet_grid(sheet_grid),
    }


def _format_sheet_grid(grid) -> str:
    cols = ",".join(grid.col_labels) if grid.col_labels else "A-D"
    rows = ",".join(grid.row_labels) if grid.row_labels else "1-4"
    return f"Columns {cols} × Rows {rows}"


def run_comparison(
    ref: str,
    review: str,
    out: str,
    provider: str,
    model: str,
    vlm_cfg: dict,
    annotate: bool,
    stem: str,
) -> list[dict]:
    """Compare one reference/review PDF pair and write reports to out/."""
    os.makedirs(out, exist_ok=True)
    os.makedirs(f"{out}/comparisons", exist_ok=True)

    dpi = vlm_cfg["dpi"]
    tiles = vlm_cfg["tiles"]
    compact = vlm_cfg["compact_labels"]
    pair_start = time.perf_counter()

    ref_images = pdf_to_images(ref, dpi=dpi)
    review_images = pdf_to_images(review, dpi=dpi)

    if len(ref_images) != len(review_images):
        console.print(
            f"[yellow]WARN Page count mismatch: ref={len(ref_images)}, review={len(review_images)}[/yellow]"
        )

    page_count = min(len(ref_images), len(review_images))
    all_results = []
    vlm_calls = 0
    sheet_grids = [
        extract_sheet_zone_grid(review, page_index=i) for i in range(page_count)
    ]

    for page_num in tqdm(range(page_count), desc=f"Analyzing {Path(ref).name}", leave=False):
        console.print(f"\n[bold]Page {page_num + 1} / {page_count}[/bold]")

        ref_img = ref_images[page_num]
        review_img = review_images[page_num]
        sheet_grid = sheet_grids[page_num]
        ollama_predict = vlm_cfg.get("ollama_num_predict") if provider == "ollama" else None

        if tiles:
            ref_tiles = tile_image_overlap(ref_img)
            review_tiles = tile_image_overlap(review_img)
            tile_results = []
            for (rt, rinfo), (ct, cinfo) in zip(ref_tiles, review_tiles):
                zone = cinfo.zone
                comp, layout = create_comparison_image(
                    rt, ct, label_suffix=f" — Zone {zone}", compact=compact
                )
                result = analyze_page(
                    comp,
                    page_num + 1,
                    tile=cinfo.index,
                    model=model,
                    provider=provider,
                    vlm_max_side=vlm_cfg["max_side"],
                    vlm_use_jpeg=vlm_cfg["use_jpeg"],
                    vlm_jpeg_quality=vlm_cfg["jpeg_quality"],
                    ollama_num_predict=ollama_predict,
                )
                result["comparison_layout"] = layout_to_dict(layout)
                result["tile_info"] = cinfo.to_dict()
                result["tile_zone"] = zone
                vlm_calls += 1
                _log_inference(result, console)
                tile_results.append(result)
                if SAVE_COMPARISON_IMAGES:
                    save_path = f"{out}/comparisons/page_{page_num + 1}_zone_{zone}.jpg"
                    with open(save_path, "wb") as f:
                        f.write(comp)
                    result["comparison_image"] = save_path
            page_result = merge_tile_results(tile_results, page_num + 1, sheet_grid)
        else:
            comp, layout = create_comparison_image(ref_img, review_img, compact=compact)
            page_result = analyze_page(
                comp,
                page_num + 1,
                model=model,
                provider=provider,
                vlm_max_side=vlm_cfg["max_side"],
                vlm_use_jpeg=vlm_cfg["use_jpeg"],
                vlm_jpeg_quality=vlm_cfg["jpeg_quality"],
                ollama_num_predict=ollama_predict,
            )
            page_result["comparison_layout"] = layout_to_dict(layout)
            if page_result.get("issues"):
                page_result["issues"] = transform_issues_to_page_coords(
                    page_result["issues"], layout
                )
                page_result["issues"] = assign_sheet_zones(page_result["issues"], sheet_grid)
            page_result["sheet_grid"] = sheet_grid.to_dict()
            page_result["zone_grid"] = _format_sheet_grid(sheet_grid)
            vlm_calls += 1
            _log_inference(page_result, console)
            if SAVE_COMPARISON_IMAGES:
                save_path = f"{out}/comparisons/page_{page_num + 1}.jpg"
                with open(save_path, "wb") as f:
                    f.write(comp)
                page_result["comparison_image"] = save_path

        all_results.append(page_result)
        _print_page_summary(page_result, console)

    elapsed = time.perf_counter() - pair_start
    console.print(
        f"[cyan]  PDF done in {elapsed:.0f}s ({vlm_calls} VLM call(s), "
        f"DPI={dpi}, max_side={vlm_cfg['max_side']}, tiles={'on' if tiles else 'off'})[/cyan]"
    )

    with open(f"{out}/report.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    generate_report(all_results, output_path=f"{out}/report.html")

    if annotate:
        annotated_path = str(Path(out) / f"{stem}_annotated.pdf")
        annotate_creo_pdf(review, all_results, output_path=annotated_path, stem=stem, dpi=dpi)
        console.print(f"[green]Annotated PDF: {annotated_path}[/green]")

    return all_results


def _log_inference(result: dict, console: Console) -> None:
    sec = result.get("inference_sec")
    stats = result.get("vlm_image") or {}
    if sec is not None:
        w, h = stats.get("width"), stats.get("height")
        kb = (stats.get("bytes") or 0) // 1024
        dim = f"{w}x{h} {kb}KB" if w else ""
        console.print(f"  [dim]VLM {sec}s[/dim] {dim}")


@click.command()
@click.option("--ref", default=None, type=click.Path(exists=True, dir_okay=False))
@click.option("--review", default=None, type=click.Path(exists=True, dir_okay=False))
@click.option("--ref-dir", default=REFERENCE_PDF_DIR)
@click.option("--review-dir", default=REVIEW_PDF_DIR)
@click.option("--provider", type=click.Choice(["ollama", "gemini"], case_sensitive=False), default=None)
@click.option("--model", default=None)
@click.option("--dpi", default=None, type=int, help="PDF render DPI for VLM (lower=faster)")
@click.option("--max-side", default=None, type=int, help="Max pixels on longest image edge sent to VLM")
@click.option("--tiles/--no-tiles", default=None, help="2x2 tiles = 4x more VLM calls")
@click.option(
    "--fast",
    is_flag=True,
    help="Speed mode: DPI 100, max-side 768, no tiles, JPEG (best for local Ollama)",
)
@click.option("--annotate/--no-annotate", default=ENABLE_ANNOTATION)
@click.option("--out", default=OUTPUT_DIR)
def main(ref, review, ref_dir, review_dir, provider, model, dpi, max_side, tiles, fast, annotate, out):
    """Compare Input_PDFs vs Creo_PDFs by matching filename."""
    provider = (provider or VLM_PROVIDER).lower()
    if model is None:
        model = GEMINI_MODEL if provider == "gemini" else OLLAMA_MODEL

    vlm_cfg = resolve_vlm_config(
        provider, fast=fast, dpi=dpi, tiles=tiles, max_side=max_side
    )

    console.print("[bold green]Drawing QA Agent[/bold green]")
    console.print(f"  Provider  : {provider}")
    console.print(f"  Model     : {model}")
    console.print(f"  VLM DPI   : {vlm_cfg['dpi']}")
    console.print(f"  Max side  : {vlm_cfg['max_side']} px")
    console.print(f"  Tiling    : {'2x2 overlap' if vlm_cfg['tiles'] else 'off (1 call/page)'}")
    console.print(f"  JPEG      : {'yes' if vlm_cfg['use_jpeg'] else 'no'}")
    if fast:
        console.print("  [yellow]Fast mode ON[/yellow]")
    console.print(f"  Annotate  : {'Yes' if annotate else 'No'}\n")

    if provider == "ollama":
        tq_msg = turboquant_status_message()
        if tq_msg:
            console.print(f"[cyan]{tq_msg}[/cyan]")
        if vlm_cfg["tiles"]:
            console.print(
                "[yellow]Tip: --no-tiles cuts local runtime by ~4x. Use --tiles only for very dense drawings.[/yellow]"
            )
        console.print(
            "[dim]Local 11B vision on CPU can still take several minutes per page. "
            "Use --provider gemini for ~1 min/PDF, --fast, and TurboQuant (see scripts/).[/dim]\n"
        )

    if provider == "gemini" and not os.getenv("GEMINI_API_KEY"):
        console.print("[red]ERROR: GEMINI_API_KEY not set.[/red]")
        raise SystemExit(1)

    if ref and review:
        pairs = [(Path(ref).stem, Path(ref), Path(review))]
    else:
        pairs, only_ref, only_review = discover_pdf_pairs(ref_dir, review_dir)
        console.print(f"  Pairs found: {len(pairs)}\n")
        for stem, ref_p, review_p in pairs:
            console.print(f"    [cyan]{stem}[/cyan]  {ref_p.name}  <->  {review_p.name}")
        if only_ref:
            console.print(f"[yellow]WARN Only in {ref_dir}: {', '.join(only_ref)}[/yellow]")
        if only_review:
            console.print(f"[yellow]WARN Only in {review_dir}: {', '.join(only_review)}[/yellow]")
        console.print()

    for stem, ref_path, review_path in pairs:
        pair_out = out if len(pairs) == 1 else f"{out}/{stem}"
        console.print(f"\n[bold magenta]--- {stem} ---[/bold magenta]")
        run_comparison(
            str(ref_path),
            str(review_path),
            pair_out,
            provider,
            model,
            vlm_cfg,
            annotate,
            stem,
        )
        console.print(f"[bold green]OK {pair_out}/report.html[/bold green]")


def _print_page_summary(result, console):
    if result.get("page_has_issues"):
        console.print(f"  [red]WARN {len(result.get('issues', []))} issue(s)[/red]")
        for issue in result.get("issues", [])[:8]:
            sev_color = {"HIGH": "red", "MEDIUM": "yellow", "LOW": "blue"}.get(
                issue.get("severity"), "white"
            )
            console.print(
                f"    [{sev_color}]{issue.get('type')} [{issue.get('zone', '?')}] — {issue.get('location')}[/{sev_color}]"
            )
    else:
        console.print("  [green]OK No issues[/green]")


if __name__ == "__main__":
    main()
