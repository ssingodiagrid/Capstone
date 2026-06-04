"""
utils/json_validator.py
────────────────────────
Validates a simulation plan dict against schemas/simulation_schema.json.

Pipeline position:  Builder Output  →  [Validator]  →  Coder Skill

Usage:
    from utils.json_validator import validate_plan, validate_plan_or_raise

    ok, errors = validate_plan(plan_dict)
    if not ok:
        print(errors)
"""

from __future__ import annotations
import json
from pathlib import Path
import jsonschema
from jsonschema import Draft7Validator

SCHEMA_PATH = Path(__file__).parent.parent / "schemas" / "simulation_schema.json"

# Cache schema in memory after first load
_SCHEMA: dict | None = None


def _load_schema() -> dict:
    global _SCHEMA
    if _SCHEMA is None:
        if not SCHEMA_PATH.exists():
            raise FileNotFoundError(
                f"simulation_schema.json not found at: {SCHEMA_PATH}"
            )
        with open(SCHEMA_PATH, "r") as f:
            _SCHEMA = json.load(f)
    return _SCHEMA


# ── Public API ─────────────────────────────────────────────────────────────────

def validate_plan(plan: dict) -> tuple[bool, list[str]]:
    """
    Validate a simulation plan dict against the JSON schema.

    Args:
        plan: Dict produced by BuilderSkill.run()

    Returns:
        (is_valid, errors)
        - is_valid: True if the plan passes all schema checks
        - errors:   List of human-readable error strings (empty when valid)
    """
    schema = _load_schema()
    errors: list[str] = []

    validator = Draft7Validator(schema)
    for error in sorted(validator.iter_errors(plan), key=str):
        path = " → ".join(str(p) for p in error.absolute_path)
        location = f"[{path}]" if path else "[root]"
        errors.append(f"{location}: {error.message}")

    return (len(errors) == 0, errors)


def validate_plan_or_raise(plan: dict) -> dict:
    """
    Validate and return the plan, or raise ValueError listing all errors.
    Convenience wrapper used inside pipeline_service.py.

    Args:
        plan: Dict to validate.

    Returns:
        The same plan dict if valid.

    Raises:
        ValueError: With all schema errors listed.
    """
    is_valid, errors = validate_plan(plan)
    if not is_valid:
        error_block = "\n".join(f"  • {e}" for e in errors)
        raise ValueError(
            f"Simulation plan failed schema validation:\n{error_block}"
        )
    return plan


def format_errors_for_llm(errors: list[str]) -> str:
    """
    Format validation errors into a string suitable for appending to an LLM
    retry prompt. Used by BuilderSkill retry logic.

    Args:
        errors: List of error strings from validate_plan().

    Returns:
        A formatted string ready to append to the next LLM prompt.
    """
    lines = [
        "The previous JSON output had the following schema violations:",
        "Fix ALL of the following errors before returning:",
    ]
    for e in errors:
        lines.append(f"  - {e}")
    lines.append(
        "\nReturn ONLY valid JSON that passes all schema checks. No prose, no markdown."
    )
    return "\n".join(lines)


def reload_schema() -> None:
    """Force re-read of the schema file (useful in tests and dev)."""
    global _SCHEMA
    _SCHEMA = None
