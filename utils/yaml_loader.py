"""
utils/yaml_loader.py
─────────────────────
Singleton loader for YAML context files.

Reads each file exactly once on first access, then caches in memory.
Provides a validate_contexts() function called at app startup to fail
fast if any required section is missing from the YAML files.

Usage:
    from utils.yaml_loader import get_builder_context, get_coder_context

    bc = get_builder_context()    # dict
    cc = get_coder_context()      # dict
"""

import yaml
from pathlib import Path
from functools import lru_cache

CONTEXT_DIR = Path(__file__).parent.parent / "context"

# ── Required top-level keys for each context file ──────────────────────────────

BUILDER_REQUIRED_KEYS = [
    "object_types",
    "topology_patterns",
    "buffer_rules",
    "agv_rules",
    "naming_conventions",
    "plantsim_constraints",
    "output_format",
]

CODER_REQUIRED_KEYS = [
    "language_rules",
    "object_creation",
    "connection_syntax",
    "method_templates",
    "routing_templates",
    "property_setters",
    "example_output",
    "naming_conventions",
    "validation_rules",
]


# ── Loaders ────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=None)
def get_builder_context() -> dict:
    """Load and cache builder_context.yaml."""
    path = CONTEXT_DIR / "builder_context.yaml"
    if not path.exists():
        raise FileNotFoundError(f"builder_context.yaml not found at: {path}")
    with open(path, "r") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def get_coder_context() -> dict:
    """Load and cache coder_context.yaml."""
    path = CONTEXT_DIR / "coder_context.yaml"
    if not path.exists():
        raise FileNotFoundError(f"coder_context.yaml not found at: {path}")
    with open(path, "r") as f:
        return yaml.safe_load(f)


# ── Validation ─────────────────────────────────────────────────────────────────

def validate_contexts() -> None:
    """
    Load both context files and assert all required top-level keys exist.
    Called at FastAPI startup in app/main.py.

    Raises:
        FileNotFoundError: If a context file does not exist.
        RuntimeError:      If a required key is missing from a context file.
    """
    bc = get_builder_context()
    cc = get_coder_context()

    missing_bc = [k for k in BUILDER_REQUIRED_KEYS if k not in bc]
    missing_cc = [k for k in CODER_REQUIRED_KEYS  if k not in cc]

    if missing_bc:
        raise RuntimeError(
            f"builder_context.yaml is missing required keys: {missing_bc}"
        )
    if missing_cc:
        raise RuntimeError(
            f"coder_context.yaml is missing required keys: {missing_cc}"
        )


# ── Dev Hot-Reload ─────────────────────────────────────────────────────────────

def reload_contexts() -> None:
    """
    Force re-read of YAML files on next access.
    Useful in development when editing context files without restarting the server.
    """
    get_builder_context.cache_clear()
    get_coder_context.cache_clear()
