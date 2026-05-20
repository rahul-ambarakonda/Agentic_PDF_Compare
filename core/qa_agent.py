"""
Sends comparison images to a vision model (Ollama local or Gemini cloud) and returns QA results.
"""

import base64
import json
import time
from pathlib import Path

import ollama

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_NUM_CTX,
    OLLAMA_NUM_PREDICT,
)
from core.ollama_turboquant import apply_turboquant_env
from core.vlm_image import prepare_image_for_vlm

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "qa_system_prompt.txt"


def _load_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def _parse_json_response(raw_text: str, page_num: int, tile: int | None) -> dict:
    clean = raw_text.strip()
    if clean.startswith("```"):
        clean = clean.split("```")[1]
        if clean.startswith("json"):
            clean = clean[4:]
    clean = clean.strip()

    try:
        result = json.loads(clean)
    except json.JSONDecodeError:
        result = {
            "page_has_issues": True,
            "issues": [],
            "summary": raw_text,
            "parse_error": True,
        }

    result["page"] = page_num
    result["tile"] = tile
    return result


def _call_ollama(
    prompt: str,
    image_bytes: bytes,
    model: str,
    num_predict: int | None = None,
    num_ctx: int | None = None,
) -> str:
    apply_turboquant_env()
    img_b64 = base64.b64encode(image_bytes).decode("utf-8")
    client = ollama.Client(host=OLLAMA_BASE_URL)
    options = {
        "num_predict": num_predict or OLLAMA_NUM_PREDICT,
        "num_ctx": num_ctx or OLLAMA_NUM_CTX,
        "temperature": 0.1,
    }
    response = client.chat(
        model=model,
        messages=[
            {
                "role": "user",
                "content": prompt,
                "images": [img_b64],
            }
        ],
        options=options,
    )
    return response.message.content


def _call_gemini(prompt: str, image_bytes: bytes, model: str) -> str:
    if not GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY is not set. Add it to .env or pass GEMINI_API_KEY in the environment."
        )

    from google import genai
    from google.genai import types

    mime = "image/jpeg" if image_bytes[:2] == b"\xff\xd8" else "image/png"
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_text(text=prompt),
            types.Part.from_bytes(data=image_bytes, mime_type=mime),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    return response.text


def analyze_page(
    comparison_image_bytes: bytes,
    page_num: int,
    tile: int | None = None,
    model: str | None = None,
    provider: str = "ollama",
    vlm_max_side: int = 1280,
    vlm_use_jpeg: bool = True,
    vlm_jpeg_quality: int = 85,
    ollama_num_predict: int | None = None,
) -> dict:
    """
    Send a comparison image to the configured VLM and return parsed QA results.
    Images are resized/compressed before inference to reduce local model latency.
    """
    provider = provider.lower()
    if model is None:
        model = GEMINI_MODEL if provider == "gemini" else OLLAMA_MODEL

    prompt = _load_prompt()
    payload, img_stats = prepare_image_for_vlm(
        comparison_image_bytes,
        max_side=vlm_max_side,
        jpeg_quality=vlm_jpeg_quality,
        use_jpeg=vlm_use_jpeg,
    )

    t0 = time.perf_counter()
    try:
        if provider == "gemini":
            raw_text = _call_gemini(prompt, payload, model)
        elif provider == "ollama":
            raw_text = _call_ollama(prompt, payload, model, num_predict=ollama_num_predict)
        else:
            raise ValueError(f"Unknown provider: {provider}. Use 'ollama' or 'gemini'.")
    except Exception as e:
        label = "Gemini" if provider == "gemini" else "Ollama"
        return {
            "page": page_num,
            "tile": tile,
            "page_has_issues": True,
            "issues": [
                {
                    "type": "OTHER",
                    "severity": "HIGH",
                    "location": "API",
                    "description": f"Could not get response from {label}: {e}",
                    "reference_has": "N/A",
                    "creo_shows": "N/A",
                }
            ],
            "summary": f"ERROR: Could not get response from {label} — {str(e)}",
            "error": True,
            "inference_sec": round(time.perf_counter() - t0, 1),
        }

    result = _parse_json_response(raw_text, page_num, tile)
    result["inference_sec"] = round(time.perf_counter() - t0, 1)
    result["vlm_image"] = img_stats
    return result
