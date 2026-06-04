"""
utils/output_writer.py
───────────────────────
Persists generated JSON plans and SimTalk code to disk.

Output directories:
  outputs/generated_json/     — <timestamp>_plan.json
  outputs/generated_simtalk/  — <timestamp>_output.simtalk

Each .simtalk file includes a metadata header for traceability.

Usage:
    from utils.output_writer import save_plan, save_simtalk, list_outputs
"""

from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path

JSON_DIR    = Path(os.getenv("OUTPUT_JSON_DIR",    "outputs/generated_json"))
SIMTALK_DIR = Path(os.getenv("OUTPUT_SIMTALK_DIR", "outputs/generated_simtalk"))


# ── Internal Helpers ───────────────────────────────────────────────────────────

def _timestamp() -> str:
    """Return a filesystem-safe UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


# ── Public API ─────────────────────────────────────────────────────────────────

def save_plan(plan: dict) -> Path:
    """
    Save a simulation plan dict as a timestamped JSON file.

    Args:
        plan: Validated simulation plan dict from BuilderSkill.

    Returns:
        Path to the saved file.
    """
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    filename = JSON_DIR / f"{_timestamp()}_plan.json"
    with open(filename, "w") as f:
        json.dump(plan, f, indent=2)
    print(f"📄  Plan saved     → {filename}")
    return filename


def save_simtalk(code: str, prompt: str = "") -> Path:
    """
    Save SimTalk code to a timestamped .simtalk file with a metadata header.

    Args:
        code:   SimTalk code string from CoderSkill.
        prompt: Original user prompt (embedded in header for traceability).

    Returns:
        Path to the saved file.
    """
    SIMTALK_DIR.mkdir(parents=True, exist_ok=True)
    filename = SIMTALK_DIR / f"{_timestamp()}_output.simtalk"

    header = (
        f"-- ════════════════════════════════════════════════════════\n"
        f"-- AI Harness V1 — Generated SimTalk\n"
        f"-- Generated : {datetime.now(timezone.utc).isoformat()}\n"
        f"-- Model     : gemini-2.5-flash\n"
        f"-- Prompt    : {prompt[:120]}\n"
        f"-- ════════════════════════════════════════════════════════\n\n"
    )
    with open(filename, "w") as f:
        f.write(header + code)
    print(f"📄  SimTalk saved  → {filename}")
    return filename


def list_outputs() -> dict:
    """
    Return a dict listing all saved JSON plan and SimTalk output files.

    Returns:
        {"json_plans": [...], "simtalk_outputs": [...]}
    """
    json_files    = sorted(JSON_DIR.glob("*.json"))       if JSON_DIR.exists()    else []
    simtalk_files = sorted(SIMTALK_DIR.glob("*.simtalk")) if SIMTALK_DIR.exists() else []
    return {
        "json_plans":      [str(f) for f in json_files],
        "simtalk_outputs": [str(f) for f in simtalk_files],
    }
