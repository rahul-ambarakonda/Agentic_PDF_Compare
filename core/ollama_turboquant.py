"""
TurboQuant KV-cache compression for Ollama (faster local inference, lower VRAM).

TurboQuant is enabled on the Ollama *server*, not in this Python client.
Restart Ollama with the env vars below, then run: python main.py --provider ollama

Docs: https://github.com/ollama/ollama/pull/15505
"""

import os
import subprocess
import sys
from pathlib import Path

from config import (
    OLLAMA_KV_CACHE_TYPE,
    OLLAMA_NEW_ENGINE,
    OLLAMA_TURBOQUANT_ENABLED,
)


def apply_turboquant_env() -> None:
    """Set process env vars (for child processes). Server must be started with these too."""
    if not OLLAMA_TURBOQUANT_ENABLED:
        return
    os.environ["OLLAMA_NEW_ENGINE"] = OLLAMA_NEW_ENGINE
    os.environ["OLLAMA_KV_CACHE_TYPE"] = OLLAMA_KV_CACHE_TYPE


def turboquant_status_message() -> str | None:
    if not OLLAMA_TURBOQUANT_ENABLED:
        return None
    return (
        f"TurboQuant enabled (OLLAMA_NEW_ENGINE={OLLAMA_NEW_ENGINE}, "
        f"OLLAMA_KV_CACHE_TYPE={OLLAMA_KV_CACHE_TYPE}). "
        "Restart Ollama using scripts/start_ollama_turboquant.ps1 if inference is still slow."
    )


def start_ollama_server() -> None:
    """Start ollama serve with TurboQuant env (blocks until stopped)."""
    apply_turboquant_env()
    env = os.environ.copy()
    if OLLAMA_TURBOQUANT_ENABLED:
        env["OLLAMA_NEW_ENGINE"] = OLLAMA_NEW_ENGINE
        env["OLLAMA_KV_CACHE_TYPE"] = OLLAMA_KV_CACHE_TYPE
    print(
        f"Starting ollama serve with TurboQuant "
        f"(OLLAMA_KV_CACHE_TYPE={env.get('OLLAMA_KV_CACHE_TYPE', 'default')})..."
    )
    subprocess.run(["ollama", "serve"], env=env, check=False)


if __name__ == "__main__":
    start_ollama_server()
