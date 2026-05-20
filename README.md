# Drawing QA Agent

A local Python CLI agent that compares two engineering drawing PDFs — one exported from **SolidWorks/SolidEdge** (reference) and one from **Creo** (under review) — and generates a detailed QA report identifying visual issues such as text overlap, misplacement, missing features, and missing annotations.

Supports **local Ollama** (Llama 3.2 Vision, offline) or **cloud Gemini** (faster, requires API key).

## Project structure

```
├── main.py                     # CLI entry point
├── config.py                   # All configurable settings
├── core/
│   ├── pdf_utils.py            # PDF to image (PyMuPDF)
│   ├── image_utils.py          # Side-by-side compositing, tiling
│   ├── qa_agent.py             # Ollama Vision API + prompt logic
│   └── report.py               # HTML + JSON report generation
├── prompts/
│   └── qa_system_prompt.txt    # QA inspection prompt (editable)
├── output/                     # Created at runtime
├── requirements.txt
└── .env.example
```

## Setup

### 1. Install Ollama

- **Windows / macOS / Linux:** [https://ollama.com](https://ollama.com)

### 2. Pull the vision model

```bash
# Minimum (8–12 GB VRAM or 16 GB RAM)
ollama pull llama3.2-vision:11b

# Better accuracy for dense drawings (48+ GB VRAM or 64 GB RAM)
ollama pull llama3.2-vision:90b
```

### 3. Verify Ollama is running

```bash
ollama serve
ollama list
```

### 4. Python environment

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and adjust settings.

### Gemini (cloud, recommended for speed)

1. Get an API key from [Google AI Studio](https://aistudio.google.com/apikey)
2. Add to `.env`:
   ```
   VLM_PROVIDER=gemini
   GEMINI_API_KEY=your_key_here
   GEMINI_MODEL=gemini-3.5-flash
   ```

## Usage

```bash
# Batch: match Input_PDFs/*.pdf with Creo_PDFs/*.pdf by filename
python main.py

# Cloud Gemini (fast)
python main.py --provider gemini

# Local Ollama (offline)
python main.py --provider ollama

# Single pair
python main.py --ref Input_PDFs/v1.pdf --review Creo_PDFs/v1.pdf --provider gemini

# Faster cloud run (no tiling)
python main.py --provider gemini --no-tiles --dpi 200

# Fast local Ollama (~target: minutes not hours per PDF)
python main.py --provider ollama --fast

# Custom: 1 VLM call/page, 150 DPI, 1280px max edge
python main.py --provider ollama --no-tiles --dpi 150 --max-side 1280

# Skip annotated PDF output
python main.py --no-annotate
```

Open `output/report.html` in a browser when finished. JSON results are in `output/report.json`.

### Annotated Creo PDFs

Each run writes a color-coded markup PDF next to the report, e.g. `output/v1/v1_annotated.pdf`:

| Issue type | Color |
|------------|-------|
| TEXT_OVERLAP | Red |
| TEXT_MISPLACEMENT | Blue |
| DIMENSION_OBSCURED | Gold — dimension unclear or overlapped by geometry/lines |
| MISSING_FEATURE | Purple |
| MISSING_ANNOTATION | Green |
| FONT_ISSUE | Orange |
| TITLE_BLOCK_ISSUE | Teal |
| LEADER_LINE_ISSUE | Magenta |
| OTHER | Gray |

### Sheet zones (A–D, 1–4 from PDF border)

Zone labels are read from the **Creo PDF** margin (column letters on the top border, row numbers on the left). Each issue is mapped to a sheet zone such as **B4** (column B, row 4) using its bounding box.

- Each issue in the HTML report shows a **Zone** badge (e.g. `Zone B4`).
- Annotated PDF labels include the zone id.
- Tiles **overlap by 15%** (configurable) so offset drawings are fully covered; duplicates in overlap strips are removed automatically.

Set overlap in `.env`: `TILE_OVERLAP_RATIO=0.15`

### TurboQuant (faster local Ollama)

[TurboQuant](https://github.com/ollama/ollama/pull/15505) compresses the KV cache for faster inference and lower VRAM. It is enabled on the **Ollama server**, not in Python alone.

1. Stop the running Ollama app.
2. Start with TurboQuant (Windows PowerShell):

```powershell
.\scripts\start_ollama_turboquant.ps1
```

Or set in `.env`: `OLLAMA_TURBOQUANT_ENABLED=true`, `OLLAMA_KV_CACHE_TYPE=tq3`, `OLLAMA_NEW_ENGINE=1`, then restart `ollama serve` with those variables.

Requires a recent Ollama build with TurboQuant support. Use `tq3k` if flash attention is unavailable.

## Speed (why local Ollama was >1 hour)

Each **tile** is a separate VLM call. With 2×2 tiling + 300 DPI PNGs, one page = **4 calls × 15–25 min** on CPU.

| Setting | Effect |
|---------|--------|
| `--no-tiles` | **4× fewer** API calls |
| Overlap tiling | Tiles share ~15% border; dedupes duplicate findings |
| `--dpi 150` (or `--fast` → 120) | Smaller PDF rasterization |
| `VLM_MAX_SIDE=1280` | Resize before model (auto) |
| JPEG payload | Faster encode/upload for Ollama |
| TurboQuant + GPU | Faster inference per call |

**~1 min per PDF** is realistic with **`--provider gemini`**. For local Ollama use **`--fast`**; on CPU expect a few minutes per single-page PDF, not 1 hour.

## Configuration

Edit `config.py` or `.env` for DPI, tiling, and `VLM_MAX_SIDE`. Edit `prompts/qa_system_prompt.txt` to change inspection behavior.

## Testing

| Test case | How to test |
|-----------|-------------|
| Identical PDFs | Point `--ref` and `--review` at the same file — expect 0 issues |
| Multi-page | Use a 3+ page drawing |
| Ollama offline | Stop Ollama — expect graceful error in results |
| Single-page | Standard part drawing |

## Requirements

- Python 3.10+
- Ollama with `llama3.2-vision:11b` (or larger model)
- Sufficient RAM/VRAM for the chosen vision model
