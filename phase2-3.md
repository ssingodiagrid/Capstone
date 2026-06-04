# AI Harness V1 — Phase 2 & Phase 3: Detailed Plan

---

## PHASE 2 — Utils Layer

**Goal:** Build shared utility modules consumed by both Builder and Coder skills.
**Timeline:** Week 1 Day 5 – Week 2 Day 2
**Deliverable:** Three importable, unit-tested utility modules.

---

### 2.1 — `utils/parser.py` — Natural Language Intent Extractor

**Purpose:** Convert a raw user prompt into a structured `ParsedIntent` object.
This is the first step in every pipeline run — it extracts facts from free text
so the Builder Skill receives structured input, not raw strings.

**Design decisions:**
- Use **regex first** for cheap extraction (station counts, keywords)
- Fall back to **a brief LLM call** only when regex is ambiguous
- Return a **dataclass**, not a dict, so downstream code has typed access

**Full file:**

```python
"""
utils/parser.py
────────────────
Extracts structured intent from a natural language prompt.

Pipeline position:  User Prompt  →  [Parser]  →  Builder Skill

Steps:
  1. Run regex passes to extract numeric and keyword signals
  2. If ambiguous, make a single LLM call for clarification
  3. Return a ParsedIntent dataclass
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional


# ── ParsedIntent ──────────────────────────────────────────────────────────────

@dataclass
class ParsedIntent:
    raw_prompt: str
    num_stations: Optional[int] = None
    topology: str = "linear"          # linear | parallel | branching | merge
    has_buffers: bool = False
    has_agvs: bool = False
    has_qc: bool = False
    has_parallel_proc: bool = False
    inter_arrival_time: Optional[int] = None   # seconds
    cycle_time: Optional[int] = None           # seconds (default per station)
    buffer_capacity: Optional[int] = None
    special_constraints: list[str] = field(default_factory=list)


# ── Regex Patterns ────────────────────────────────────────────────────────────

_STATION_COUNT  = re.compile(r"\b(\d+)\s*station", re.IGNORECASE)
_BUFFER_KW      = re.compile(r"\bbuffer", re.IGNORECASE)
_AGV_KW         = re.compile(r"\b(agv|automated guided vehicle|transport)", re.IGNORECASE)
_QC_KW          = re.compile(r"\b(qc|quality|inspection|check)", re.IGNORECASE)
_PARALLEL_KW    = re.compile(r"\b(parallel|redundant|two lines)", re.IGNORECASE)
_BRANCH_KW      = re.compile(r"\b(branch|routing|variant|product type)", re.IGNORECASE)
_MERGE_KW       = re.compile(r"\b(merge|join|combine)", re.IGNORECASE)
_CYCLE_TIME     = re.compile(r"cycle.?time\s*[=:of]*\s*(\d+)", re.IGNORECASE)
_INTER_ARRIVAL  = re.compile(r"(inter.?arrival|arrival.?time)\s*[=:of]*\s*(\d+)", re.IGNORECASE)
_BUFFER_CAP     = re.compile(r"buffer.{0,15}capacity\s*[=:of]*\s*(\d+)", re.IGNORECASE)


# ── Parser Function ───────────────────────────────────────────────────────────

def parse_intent(prompt: str) -> ParsedIntent:
    """
    Extract structured intent from a natural language prompt.

    Args:
        prompt: Raw user text, e.g. "Create 5 stations with AGV transport"

    Returns:
        ParsedIntent dataclass with all detected fields populated.
    """
    intent = ParsedIntent(raw_prompt=prompt)

    # Station count
    m = _STATION_COUNT.search(prompt)
    if m:
        intent.num_stations = int(m.group(1))

    # Topology
    if _PARALLEL_KW.search(prompt):
        intent.topology = "parallel"
    elif _BRANCH_KW.search(prompt):
        intent.topology = "branching"
    elif _MERGE_KW.search(prompt):
        intent.topology = "merge"
    else:
        intent.topology = "linear"

    # Feature flags
    intent.has_buffers       = bool(_BUFFER_KW.search(prompt))
    intent.has_agvs          = bool(_AGV_KW.search(prompt))
    intent.has_qc            = bool(_QC_KW.search(prompt))
    intent.has_parallel_proc = bool(_PARALLEL_KW.search(prompt))

    # Optional numeric extractions
    m = _CYCLE_TIME.search(prompt)
    if m:
        intent.cycle_time = int(m.group(1))

    m = _INTER_ARRIVAL.search(prompt)
    if m:
        intent.inter_arrival_time = int(m.group(2))

    m = _BUFFER_CAP.search(prompt)
    if m:
        intent.buffer_capacity = int(m.group(1))

    return intent


# ── LLM Fallback (used only when station count missing) ───────────────────────

def parse_intent_with_llm(prompt: str, llm) -> ParsedIntent:
    """
    Enhance a ParsedIntent with an LLM call if key fields are missing.
    Only called when regex alone is insufficient.
    """
    intent = parse_intent(prompt)

    if intent.num_stations is None:
        fallback_prompt = f"""Extract the number of stations from this factory description.
Return only a single integer, nothing else.

Description: {prompt}

Number of stations:"""
        response = llm.invoke(fallback_prompt)
        try:
            intent.num_stations = int(response.content.strip())
        except ValueError:
            intent.num_stations = 3   # safe default

    return intent
```

---

### 2.2 — `utils/json_validator.py` — JSON Schema Validator

**Purpose:** Validate the Builder's JSON output against `schemas/simulation_schema.json`
before it reaches the Coder. Catches malformed plans early with actionable error messages.

**Full file:**

```python
"""
utils/json_validator.py
────────────────────────
Validates a simulation plan dict against simulation_schema.json.

Pipeline position:  Builder Output  →  [Validator]  →  Coder Skill

Returns:
  (True, [])              — plan is valid
  (False, [error, ...])   — plan is invalid; list of human-readable errors
"""

from __future__ import annotations
import json
from pathlib import Path
import jsonschema
from jsonschema import ValidationError, SchemaError

SCHEMA_PATH = Path(__file__).parent.parent / "schemas" / "simulation_schema.json"

# Cache schema in memory after first load
_SCHEMA: dict | None = None


def _load_schema() -> dict:
    global _SCHEMA
    if _SCHEMA is None:
        with open(SCHEMA_PATH, "r") as f:
            _SCHEMA = json.load(f)
    return _SCHEMA


def validate_plan(plan: dict) -> tuple[bool, list[str]]:
    """
    Validate a simulation plan dict against the JSON schema.

    Args:
        plan: The dict produced by BuilderSkill.run()

    Returns:
        (is_valid, errors)
        - is_valid: True if the plan passes all schema checks
        - errors:   List of human-readable error messages (empty if valid)
    """
    schema = _load_schema()
    errors: list[str] = []

    validator = jsonschema.Draft7Validator(schema)
    for error in sorted(validator.iter_errors(plan), key=str):
        path = " → ".join(str(p) for p in error.absolute_path)
        location = f"[{path}]" if path else "[root]"
        errors.append(f"{location}: {error.message}")

    return (len(errors) == 0, errors)


def validate_plan_or_raise(plan: dict) -> dict:
    """
    Validate and return the plan, or raise ValueError with all errors listed.
    Convenience wrapper for use inside pipeline_service.py.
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
    retry prompt (used by BuilderSkill retry logic).
    """
    lines = ["The previous JSON output had the following schema violations:"]
    for e in errors:
        lines.append(f"  - {e}")
    lines.append("Please correct all violations and return valid JSON only.")
    return "\n".join(lines)
```

---

### 2.3 — Update `utils/yaml_loader.py`

Add a `validate_contexts()` function to catch malformed YAML early at startup:

```python
def validate_contexts() -> None:
    """
    Load both context files and assert required top-level keys exist.
    Call this at app startup in app/main.py.
    """
    BUILDER_REQUIRED = [
        "object_types", "topology_patterns", "buffer_rules",
        "agv_rules", "naming_conventions", "plantsim_constraints", "output_format",
    ]
    CODER_REQUIRED = [
        "language_rules", "object_creation", "connection_syntax",
        "method_templates", "routing_templates", "property_setters",
        "example_output", "naming_conventions", "validation_rules",
    ]

    bc = get_builder_context()
    cc = get_coder_context()

    missing_bc = [k for k in BUILDER_REQUIRED if k not in bc]
    missing_cc = [k for k in CODER_REQUIRED  if k not in cc]

    if missing_bc:
        raise RuntimeError(f"builder_context.yaml missing keys: {missing_bc}")
    if missing_cc:
        raise RuntimeError(f"coder_context.yaml missing keys: {missing_cc}")
```

Also call it in `app/main.py` at startup:

```python
# app/main.py  — add startup event
from utils.yaml_loader import validate_contexts

@app.on_event("startup")
def startup_checks():
    validate_contexts()
    print("✅  YAML context files validated.")
```

---

### 2.4 — Unit Tests for Phase 2

**`tests/test_parser.py`:**

```python
import pytest
from utils.parser import parse_intent, ParsedIntent

CASES = [
    (
        "Create 3 stations in a line",
        {"num_stations": 3, "topology": "linear", "has_buffers": False},
    ),
    (
        "Build 5 station assembly line with buffers between each station",
        {"num_stations": 5, "has_buffers": True, "topology": "linear"},
    ),
    (
        "Set up parallel production with two lines and AGV transport",
        {"topology": "parallel", "has_agvs": True},
    ),
    (
        "Create a branching line with QC inspection and 4 stations",
        {"num_stations": 4, "topology": "branching", "has_qc": True},
    ),
    (
        "5 stations, cycle time 45, buffer capacity 20",
        {"num_stations": 5, "cycle_time": 45, "buffer_capacity": 20},
    ),
]

@pytest.mark.parametrize("prompt,expected", CASES)
def test_parse_intent(prompt, expected):
    intent = parse_intent(prompt)
    for key, value in expected.items():
        assert getattr(intent, key) == value, (
            f"Field '{key}': expected {value!r}, got {getattr(intent, key)!r}"
        )

def test_returns_dataclass():
    intent = parse_intent("Create a factory")
    assert isinstance(intent, ParsedIntent)

def test_default_topology_is_linear():
    intent = parse_intent("Create 3 stations")
    assert intent.topology == "linear"

def test_missing_station_count_returns_none():
    intent = parse_intent("Build a factory line")
    assert intent.num_stations is None
```

**`tests/test_json_validator.py`:**

```python
import pytest
from utils.json_validator import validate_plan, validate_plan_or_raise, format_errors_for_llm

VALID_PLAN = {
    "meta": {"description": "Test", "topology": "linear"},
    "stations": [
        {"name": "Station_1", "type": "SingleProc"},
        {"name": "Station_2", "type": "SingleProc"},
    ],
    "buffers": [],
    "connections": [
        {"from": "Station_1", "to": "Station_2"}
    ],
}

def test_valid_plan_passes():
    ok, errors = validate_plan(VALID_PLAN)
    assert ok is True
    assert errors == []

def test_missing_stations_key_fails():
    bad = {"meta": {}, "buffers": [], "connections": []}
    ok, errors = validate_plan(bad)
    assert ok is False
    assert any("stations" in e for e in errors)

def test_invalid_station_type_fails():
    plan = dict(VALID_PLAN)
    plan["stations"] = [{"name": "S1", "type": "InvalidType"}]
    ok, errors = validate_plan(plan)
    assert ok is False

def test_or_raise_raises_on_bad_plan():
    with pytest.raises(ValueError, match="schema validation"):
        validate_plan_or_raise({"meta": {}, "buffers": []})

def test_format_errors_for_llm():
    errors = ["[stations]: required", "[connections]: required"]
    msg = format_errors_for_llm(errors)
    assert "violations" in msg
    assert "stations" in msg

def test_empty_connections_valid():
    plan = {**VALID_PLAN, "connections": []}
    ok, _ = validate_plan(plan)
    assert ok is True
```

---

### 2.5 — Phase 2 Definition of Done

| Check | Pass Condition |
|---|---|
| `utils/parser.py` imports without errors | ✅ |
| `parse_intent("Create 5 stations with buffers")` returns `num_stations=5, has_buffers=True` | ✅ |
| `utils/json_validator.py` imports without errors | ✅ |
| Valid plan passes `validate_plan()` with no errors | ✅ |
| Invalid plan (missing `stations` key) returns errors list | ✅ |
| `pytest tests/test_parser.py` — all 8 tests pass | ✅ |
| `pytest tests/test_json_validator.py` — all 6 tests pass | ✅ |
| `app startup` calls `validate_contexts()` without error | ✅ |

---
---

## PHASE 3 — JSON Schema

**Goal:** Define the strict intermediate contract between Builder and Coder.
**Timeline:** Week 2, Days 1–2
**Deliverable:** `schemas/simulation_schema.json` — validated by `json_validator.py`

---

### 3.1 — Design Rationale

The JSON schema is the **single most important contract** in the pipeline.

- The **Builder** must produce output that matches it
- The **Coder** can trust the input is well-formed
- Any future skill (Reviewer, Optimizer) can also validate against it
- Schema version is embedded — enables forward compatibility

**Key design choices:**

| Decision | Reason |
|---|---|
| Draft-07 (not Draft-2020-12) | `jsonschema` Python lib has best Draft-07 support |
| `enum` on `type` field | Prevents hallucinated object types (e.g. "Workstation") |
| `connections` uses string names (not array indices) | Readable, debuggable, matches SimTalk variable naming |
| `meta` block is optional | Allows minimal plans during development/testing |
| `buffers` is a separate array (not inside stations) | Mirrors PlantSim's object model — buffers are first-class objects |

---

### 3.2 — `schemas/simulation_schema.json`

**Full file:**

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "https://ai-harness/schemas/simulation_schema/v1",
  "title": "SimulationPlan",
  "description": "Intermediate representation produced by BuilderSkill and consumed by CoderSkill.",
  "version": "1.0",
  "type": "object",
  "required": ["stations", "buffers", "connections"],
  "additionalProperties": false,

  "properties": {

    "meta": {
      "type": "object",
      "description": "Optional metadata about this plan.",
      "additionalProperties": false,
      "properties": {
        "description":  { "type": "string", "description": "Human-readable summary of the plan." },
        "topology":     { "type": "string", "enum": ["linear", "parallel", "branching", "merge"] },
        "generated_at": { "type": "string", "description": "ISO-8601 timestamp." },
        "prompt":       { "type": "string", "description": "Original user prompt that generated this plan." },
        "schema_version": { "type": "string", "description": "Schema version used." }
      }
    },

    "stations": {
      "type": "array",
      "description": "All processing nodes in the simulation (stations, sources, drains, AGVs).",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["name", "type"],
        "additionalProperties": false,
        "properties": {
          "name": {
            "type": "string",
            "description": "Unique object name. Must follow naming_conventions in builder_context.yaml.",
            "minLength": 1,
            "pattern": "^[A-Za-z][A-Za-z0-9_]*$"
          },
          "type": {
            "type": "string",
            "description": "PlantSim object type.",
            "enum": ["SingleProc", "ParallelProc", "Buffer", "Source", "Drain", "AGV", "Fork", "Merge"]
          },
          "cycle_time": {
            "type": "number",
            "description": "Processing time in seconds.",
            "minimum": 0
          },
          "capacity": {
            "type": "integer",
            "description": "Number of entities the object can hold simultaneously.",
            "minimum": 1
          },
          "role": {
            "type": "string",
            "description": "Descriptive role (assembly, inspection, welding, etc.)"
          },
          "setup_time": {
            "type": "number",
            "description": "Setup time before processing begins, in seconds.",
            "minimum": 0
          },
          "failure_rate": {
            "type": "number",
            "description": "Probability of failure per cycle (0.0 – 1.0).",
            "minimum": 0,
            "maximum": 1
          },
          "inter_arrival_time": {
            "type": "number",
            "description": "For Source only: seconds between part arrivals.",
            "minimum": 0
          },
          "speed": {
            "type": "number",
            "description": "For AGV only: movement speed in m/s.",
            "minimum": 0
          },
          "route": {
            "type": "array",
            "description": "For AGV only: ordered list of station names on route.",
            "items": { "type": "string" }
          }
        }
      }
    },

    "buffers": {
      "type": "array",
      "description": "Standalone buffer objects (separate from stations array).",
      "items": {
        "type": "object",
        "required": ["name", "capacity"],
        "additionalProperties": false,
        "properties": {
          "name": {
            "type": "string",
            "description": "Buffer name, e.g. Buffer_Station_1_Station_2",
            "pattern": "^[A-Za-z][A-Za-z0-9_]*$"
          },
          "capacity": {
            "type": "integer",
            "description": "Maximum number of entities this buffer can hold.",
            "minimum": 1,
            "maximum": 10000
          },
          "strategy": {
            "type": "string",
            "description": "Queuing strategy.",
            "enum": ["FIFO", "LIFO", "RANDOM"],
            "default": "FIFO"
          }
        }
      }
    },

    "connections": {
      "type": "array",
      "description": "Directed edges defining material flow between objects.",
      "items": {
        "type": "object",
        "required": ["from", "to"],
        "additionalProperties": false,
        "properties": {
          "from": {
            "type": "string",
            "description": "Name of the upstream object.",
            "minLength": 1
          },
          "to": {
            "type": "string",
            "description": "Name of the downstream object.",
            "minLength": 1
          },
          "type": {
            "type": "string",
            "description": "Optional relationship type label.",
            "enum": ["CONNECTED_TO", "AGV_ROUTE", "BRANCH", "MERGE"]
          }
        }
      }
    }
  }
}
```

---

### 3.3 — Example Valid Plans

**Minimal (3-station linear):**

```json
{
  "meta": {
    "description": "3-station linear assembly line",
    "topology": "linear",
    "generated_at": "2026-05-28T12:00:00Z",
    "prompt": "Create 3 stations in a line"
  },
  "stations": [
    { "name": "Source",    "type": "Source",     "inter_arrival_time": 30 },
    { "name": "Station_1", "type": "SingleProc", "cycle_time": 30 },
    { "name": "Station_2", "type": "SingleProc", "cycle_time": 30 },
    { "name": "Station_3", "type": "SingleProc", "cycle_time": 30 },
    { "name": "Drain",     "type": "Drain" }
  ],
  "buffers": [],
  "connections": [
    { "from": "Source",    "to": "Station_1" },
    { "from": "Station_1", "to": "Station_2" },
    { "from": "Station_2", "to": "Station_3" },
    { "from": "Station_3", "to": "Drain" }
  ]
}
```

**With buffers (5-station):**

```json
{
  "meta": { "topology": "linear" },
  "stations": [
    { "name": "Source",    "type": "Source",     "inter_arrival_time": 30 },
    { "name": "Station_1", "type": "SingleProc", "cycle_time": 30 },
    { "name": "Station_2", "type": "SingleProc", "cycle_time": 45 },
    { "name": "Station_3", "type": "SingleProc", "cycle_time": 20 },
    { "name": "Drain",     "type": "Drain" }
  ],
  "buffers": [
    { "name": "Buffer_Station_1_Station_2", "capacity": 10, "strategy": "FIFO" },
    { "name": "Buffer_Station_2_Station_3", "capacity": 10, "strategy": "FIFO" }
  ],
  "connections": [
    { "from": "Source",    "to": "Station_1" },
    { "from": "Station_1", "to": "Buffer_Station_1_Station_2" },
    { "from": "Buffer_Station_1_Station_2", "to": "Station_2" },
    { "from": "Station_2", "to": "Buffer_Station_2_Station_3" },
    { "from": "Buffer_Station_2_Station_3", "to": "Station_3" },
    { "from": "Station_3", "to": "Drain" }
  ]
}
```

---

### 3.4 — Schema Validation Tests

**`tests/test_schema.py`:**

```python
import json
import pytest
from pathlib import Path
from utils.json_validator import validate_plan

SCHEMA_PATH = Path("schemas/simulation_schema.json")

def test_schema_file_exists():
    assert SCHEMA_PATH.exists()

def test_schema_is_valid_json():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    assert "$schema" in schema

def test_minimal_plan_valid():
    plan = {
        "stations": [
            {"name": "Source",    "type": "Source"},
            {"name": "Station_1", "type": "SingleProc"},
            {"name": "Drain",     "type": "Drain"},
        ],
        "buffers": [],
        "connections": [
            {"from": "Source",    "to": "Station_1"},
            {"from": "Station_1", "to": "Drain"},
        ],
    }
    ok, errors = validate_plan(plan)
    assert ok, f"Expected valid plan but got errors: {errors}"

def test_empty_stations_invalid():
    plan = {"stations": [], "buffers": [], "connections": []}
    ok, errors = validate_plan(plan)
    assert not ok

def test_invalid_station_type_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "Workstation"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert not ok
    assert any("Workstation" in e or "type" in e for e in errors)

def test_station_name_pattern_enforced():
    plan = {
        "stations": [{"name": "my station 1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert not ok

def test_buffer_requires_capacity():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [{"name": "Buf1"}],   # missing capacity
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert not ok

def test_connection_requires_from_and_to():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [{"from": "S1"}],   # missing "to"
    }
    ok, errors = validate_plan(plan)
    assert not ok

def test_additional_properties_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
        "unknown_field": "bad",
    }
    ok, errors = validate_plan(plan)
    assert not ok
```

---

### 3.5 — Phase 3 Definition of Done

| Check | Pass Condition |
|---|---|
| `schemas/simulation_schema.json` is valid JSON | ✅ |
| Schema contains `$schema`, `title`, `version` fields | ✅ |
| `type` field uses `enum` — rejects unknown object types | ✅ |
| `station.name` enforces `^[A-Za-z][A-Za-z0-9_]*$` pattern | ✅ |
| `additionalProperties: false` at root level | ✅ |
| Valid minimal 3-station plan passes validation | ✅ |
| Plan with buffers-without-capacity fails validation | ✅ |
| `pytest tests/test_schema.py` — all 9 tests pass | ✅ |

---

## Summary: Phase 2 + Phase 3 Completion Criteria

```
Phase 2 ─────────────────────────────────────────────────────────────
  ✅ utils/parser.py          — ParsedIntent dataclass + regex extraction
  ✅ utils/json_validator.py  — Schema validation + LLM retry formatter
  ✅ utils/yaml_loader.py     — validate_contexts() added + startup hook
  ✅ tests/test_parser.py     — 8 tests, all passing
  ✅ tests/test_json_validator.py — 6 tests, all passing
  ✅ App startup validates YAML contexts automatically

Phase 3 ─────────────────────────────────────────────────────────────
  ✅ schemas/simulation_schema.json — Draft-07, strict, versioned
  ✅ enum on type field — no hallucinated object types
  ✅ Pattern enforcement on name fields
  ✅ Buffers as first-class array (not nested inside stations)
  ✅ tests/test_schema.py — 9 tests, all passing
  ✅ Ready for Phase 4 (BuilderSkill)
```

---

*Detailed plan authored: 2026-05-28 | AI Harness V1 | Team 6*
