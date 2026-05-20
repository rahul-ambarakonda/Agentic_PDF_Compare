# config.py

import os

from dotenv import load_dotenv

load_dotenv()


def _bool(key: str, default: str) -> bool:
    return os.getenv(key, default).lower() in ("1", "true", "yes")


# --- PDF Rendering (annotation uses vector PDF; this is for VLM rasterization) ---
PDF_DPI = int(os.getenv("PDF_DPI", "300"))  # legacy default; prefer provider VLM DPI below

# --- VLM provider: "ollama" (local) or "gemini" (cloud) ---
VLM_PROVIDER = os.getenv("VLM_PROVIDER", "ollama").lower()

# --- Ollama (local) ---
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2-vision:11b")
OLLAMA_VLM_DPI = int(os.getenv("OLLAMA_VLM_DPI", "120"))
OLLAMA_ENABLE_TILING = _bool("OLLAMA_ENABLE_TILING", "false")
OLLAMA_NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "1536"))
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "4096"))
OLLAMA_VLM_MAX_SIDE = int(os.getenv("OLLAMA_VLM_MAX_SIDE", "896"))

OLLAMA_TURBOQUANT_ENABLED = _bool("OLLAMA_TURBOQUANT_ENABLED", "true")
OLLAMA_NEW_ENGINE = os.getenv("OLLAMA_NEW_ENGINE", "1")
OLLAMA_KV_CACHE_TYPE = os.getenv("OLLAMA_KV_CACHE_TYPE", "tq3")

# --- Gemini (cloud) ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_VLM_DPI = int(os.getenv("GEMINI_VLM_DPI", "200"))
GEMINI_ENABLE_TILING = _bool("GEMINI_ENABLE_TILING", "true")

# --- VLM image optimization (applies before every model call) ---
VLM_MAX_SIDE = int(os.getenv("VLM_MAX_SIDE", "1280"))
VLM_MAX_SIDE_FAST = int(os.getenv("VLM_MAX_SIDE_FAST", "1024"))
VLM_JPEG_QUALITY = int(os.getenv("VLM_JPEG_QUALITY", "85"))
VLM_USE_JPEG = _bool("VLM_USE_JPEG", "true")

# --- Tiling (each tile = separate VLM call; overlap avoids missing edge issues) ---
ENABLE_TILING = _bool("ENABLE_TILING", "false")
TILE_GRID = (2, 2)
TILE_OVERLAP_RATIO = float(os.getenv("TILE_OVERLAP_RATIO", "0.15"))  # 15% overlap per side
ZONE_GRID = TILE_GRID  # A0, B1, … labels use same grid as tiles

# --- Comparison Image Layout ---
LABEL_BAR_HEIGHT = 70
LABEL_BAR_HEIGHT_COMPACT = 36
DIVIDER_WIDTH = 20
REFERENCE_LABEL = "REFERENCE (SolidWorks / SolidEdge)"
REVIEW_LABEL = "CREO (Under Review)"
REFERENCE_LABEL_COLOR = (0, 140, 0)
REVIEW_LABEL_COLOR = (200, 0, 0)

# --- Output ---
OUTPUT_DIR = "output"
COMPARISONS_DIR = "output/comparisons"
REPORT_HTML_PATH = "output/report.html"
REPORT_JSON_PATH = "output/report.json"
SAVE_COMPARISON_IMAGES = True

REFERENCE_PDF_DIR = "Input_PDFs"
REVIEW_PDF_DIR = "Creo_PDFs"

ENABLE_ANNOTATION = _bool("ENABLE_ANNOTATION", "true")
ANNOTATED_PDF_DIR = os.getenv("ANNOTATED_PDF_DIR", "output")

ISSUE_TYPE_COLORS: dict[str, tuple[float, float, float]] = {
    "TEXT_OVERLAP": (1.0, 0.0, 0.0),  # red
    "TEXT_MISPLACEMENT": (0.0, 0.35, 1.0),  # blue
    "DIMENSION_OBSCURED": (1.0, 0.85, 0.0),  # gold — dimension unclear / on geometry
    "MISSING_FEATURE": (0.55, 0.0, 0.85),  # purple
    "MISSING_ANNOTATION": (0.0, 0.65, 0.2),  # green
    "FONT_ISSUE": (1.0, 0.55, 0.0),  # orange
    "TITLE_BLOCK_ISSUE": (0.0, 0.75, 0.75),  # teal
    "LEADER_LINE_ISSUE": (0.85, 0.0, 0.85),  # magenta
    "OTHER": (0.45, 0.45, 0.45),  # gray
}

CONFIDENCE_THRESHOLD = 0.5


def resolve_vlm_config(
    provider: str,
    *,
    fast: bool = False,
    dpi: int | None = None,
    tiles: bool | None = None,
    max_side: int | None = None,
) -> dict:
    """
    Provider-aware defaults. Ollama defaults favor speed; Gemini defaults favor detail.
    --fast applies aggressive settings for either provider.
    """
    provider = provider.lower()

    if fast:
        return {
            "dpi": dpi or 100,
            "tiles": False if tiles is None else tiles,
            "max_side": max_side or 768,
            "use_jpeg": True,
            "compact_labels": True,
            "jpeg_quality": 75,
            "ollama_num_predict": 1024,
        }

    if provider == "gemini":
        return {
            "dpi": dpi or GEMINI_VLM_DPI,
            "tiles": GEMINI_ENABLE_TILING if tiles is None else tiles,
            "max_side": max_side or 2048,
            "use_jpeg": False,
            "compact_labels": False,
            "jpeg_quality": VLM_JPEG_QUALITY,
            "ollama_num_predict": OLLAMA_NUM_PREDICT,
        }

    return {
        "dpi": dpi or OLLAMA_VLM_DPI,
        "tiles": OLLAMA_ENABLE_TILING if tiles is None else tiles,
        "max_side": max_side or OLLAMA_VLM_MAX_SIDE,
        "use_jpeg": VLM_USE_JPEG,
        "compact_labels": True,
        "jpeg_quality": VLM_JPEG_QUALITY,
        "ollama_num_predict": OLLAMA_NUM_PREDICT,
    }
