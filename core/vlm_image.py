"""
Resize and compress images before sending to a VLM (major speed win for local Ollama).
"""

import io

from PIL import Image


def prepare_image_for_vlm(
    image_bytes: bytes,
    max_side: int = 1280,
    jpeg_quality: int = 85,
    use_jpeg: bool = True,
) -> tuple[bytes, dict]:
    """
    Downscale and compress an image for vision-model inference.

    Engineering drawings remain readable at 120-150 DPI and <=1280px longest side;
    vision models rarely benefit from 300 DPI full-page PNGs.

    Returns:
        (optimized_bytes, stats_dict) with keys width, height, bytes, format
    """
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    longest = max(w, h)

    if longest > max_side:
        scale = max_side / longest
        w2, h2 = int(w * scale), int(h * scale)
        img = img.resize((max(1, w2), max(1, h2)), Image.BILINEAR)
        w, h = img.size

    buf = io.BytesIO()
    fmt = "JPEG" if use_jpeg else "PNG"
    if use_jpeg:
        img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    else:
        img.save(buf, format="PNG", optimize=True)

    out = buf.getvalue()
    return out, {
        "width": w,
        "height": h,
        "bytes": len(out),
        "format": fmt,
    }
