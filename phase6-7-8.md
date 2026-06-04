# AI Harness V1 — Phase 6, 7 & 8: Detailed Plan

---

## PHASE 6 — FastAPI Layer

**Goal:** Expose the full pipeline as a REST API.
**Timeline:** Week 3, Days 3–5
**Deliverable:** Running FastAPI server with 5 endpoints, all wired to real skills.

---

### 6.1 — Endpoint Map

| Method | Path | Input | Output | Status |
|---|---|---|---|---|
| `GET` | `/health` | — | `{status, version}` | Phase 0 stub → promote |
| `POST` | `/api/v1/parse` | `{prompt}` | `ParsedIntent` as dict | Debug only |
| `POST` | `/api/v1/build` | `{prompt}` | `{plan, metadata}` | Builder only |
| `POST` | `/api/v1/code` | `{plan}` | `{simtalk, metadata}` | Coder only |
| `POST` | `/api/v1/generate` | `{prompt, save_outputs}` | `{simtalk, plan, metadata}` | Full pipeline |

---

### 6.2 — Pydantic Models (`app/models.py`)

```python
"""app/models.py — Request and Response schemas."""

from pydantic import BaseModel, Field
from typing import Optional

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=5, description="Natural language factory description")
    save_outputs: bool = Field(True, description="Persist JSON and SimTalk to outputs/")

class BuildRequest(BaseModel):
    prompt: str = Field(..., min_length=5)

class CodeRequest(BaseModel):
    plan: dict = Field(..., description="Validated simulation plan dict")

class ParsedIntentResponse(BaseModel):
    raw_prompt: str
    num_stations: Optional[int]
    topology: str
    has_buffers: bool
    has_agvs: bool
    has_qc: bool
    cycle_time: Optional[int]
    buffer_capacity: Optional[int]

class BuildResponse(BaseModel):
    plan: dict
    metadata: dict

class CodeResponse(BaseModel):
    simtalk: str
    metadata: dict

class GenerateResponse(BaseModel):
    simtalk: str
    plan: dict
    metadata: dict

class ErrorResponse(BaseModel):
    error: str
    detail: str
```

---

### 6.3 — Routes (`app/routes/generate.py`)

```python
"""app/routes/generate.py — All pipeline endpoints."""

from fastapi import APIRouter, HTTPException
from app.models import (
    GenerateRequest, GenerateResponse,
    BuildRequest, BuildResponse,
    CodeRequest, CodeResponse,
    ParsedIntentResponse,
)
from app.services.pipeline_service import (
    run_parser, run_builder, run_coder, run_full_pipeline
)

router = APIRouter()


@router.post("/parse", response_model=ParsedIntentResponse, tags=["Pipeline"])
def parse_endpoint(request: BuildRequest):
    """Debug endpoint: inspect extracted intent before building."""
    try:
        intent = run_parser(request.prompt)
        return ParsedIntentResponse(**intent.__dict__)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/build", response_model=BuildResponse, tags=["Pipeline"])
def build_endpoint(request: BuildRequest):
    """Run Builder Skill only: NL → JSON plan."""
    try:
        plan = run_builder(request.prompt)
        return BuildResponse(plan=plan, metadata={"stage": "builder"})
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/code", response_model=CodeResponse, tags=["Pipeline"])
def code_endpoint(request: CodeRequest):
    """Run Coder Skill only: JSON plan → SimTalk."""
    try:
        simtalk = run_coder(request.plan)
        return CodeResponse(simtalk=simtalk, metadata={"stage": "coder"})
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate", response_model=GenerateResponse, tags=["Pipeline"])
def generate_endpoint(request: GenerateRequest):
    """Full pipeline: NL → SimTalk."""
    try:
        result = run_full_pipeline(
            prompt=request.prompt,
            save_outputs=request.save_outputs,
        )
        return GenerateResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
```

---

### 6.4 — Pipeline Service (`app/services/pipeline_service.py`)

```python
"""app/services/pipeline_service.py — Orchestrates the full pipeline."""

import os
from utils.parser import parse_intent, ParsedIntent
from utils.yaml_loader import get_builder_context, get_coder_context
from utils.output_writer import save_plan, save_simtalk   # Phase 7
from skills.builder_skill import BuilderSkill
from skills.coder_skill import CoderSkill
from llm.gemini import llm


def run_parser(prompt: str) -> ParsedIntent:
    return parse_intent(prompt)


def run_builder(prompt: str) -> dict:
    intent  = parse_intent(prompt)
    context = get_builder_context()
    skill   = BuilderSkill(context=context, llm=llm)
    return skill.run(intent)


def run_coder(plan: dict) -> str:
    context = get_coder_context()
    skill   = CoderSkill(context=context, llm=llm)
    return skill.run(plan)


def run_full_pipeline(prompt: str, save_outputs: bool = True) -> dict:
    """Parser → Builder → Coder → (optional) persist to disk."""
    plan    = run_builder(prompt)
    simtalk = run_coder(plan)

    if save_outputs:
        save_plan(plan)
        save_simtalk(simtalk, prompt)

    return {
        "plan":    plan,
        "simtalk": simtalk,
        "metadata": {
            "prompt":         prompt,
            "schema_version": "1.0",
            "saved":          save_outputs,
        },
    }
```

---

### 6.5 — Updated `app/main.py`

```python
"""app/main.py — AI Harness V1 FastAPI entry point."""

from fastapi import FastAPI
from contextlib import asynccontextmanager
from utils.yaml_loader import validate_contexts
from app.routes import generate


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_contexts()          # Fail fast if YAML files are broken
    print("✅  YAML contexts validated.")
    yield

app = FastAPI(
    title="AI Harness V1",
    description="Natural Language → Structured JSON → SimTalk Code",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(generate.router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "version": "1.0.0"}
```

---

### 6.6 — API Tests (`tests/test_api.py`)

```python
"""Integration tests for the FastAPI endpoints using httpx."""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from app.main import app

client = TestClient(app)

MOCK_PLAN = {
    "meta": {"topology": "linear"},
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

MOCK_SIMTALK = """method Init
  var src := .Models.Frame.createObject("Source");
  src.name := "Source";
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";
  var drn := .Models.Frame.createObject("Drain");
  drn.name := "Drain";
  src.successor := s1;
  s1.successor := drn;
end;"""


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

def test_parse_endpoint():
    r = client.post("/api/v1/parse", json={"prompt": "Create 3 stations with buffers"})
    assert r.status_code == 200
    data = r.json()
    assert data["num_stations"] == 3
    assert data["has_buffers"] is True

@patch("app.services.pipeline_service.run_builder", return_value=MOCK_PLAN)
def test_build_endpoint(mock_build):
    r = client.post("/api/v1/build", json={"prompt": "3 stations"})
    assert r.status_code == 200
    assert "plan" in r.json()

@patch("app.services.pipeline_service.run_coder", return_value=MOCK_SIMTALK)
def test_code_endpoint(mock_code):
    r = client.post("/api/v1/code", json={"plan": MOCK_PLAN})
    assert r.status_code == 200
    assert "simtalk" in r.json()

@patch("app.services.pipeline_service.run_builder", return_value=MOCK_PLAN)
@patch("app.services.pipeline_service.run_coder",   return_value=MOCK_SIMTALK)
@patch("app.services.pipeline_service.save_plan")
@patch("app.services.pipeline_service.save_simtalk")
def test_generate_endpoint(mock_save_st, mock_save_plan, mock_code, mock_build):
    r = client.post("/api/v1/generate", json={"prompt": "3 stations", "save_outputs": False})
    assert r.status_code == 200
    body = r.json()
    assert "simtalk" in body
    assert "plan" in body

def test_generate_short_prompt_rejected():
    r = client.post("/api/v1/generate", json={"prompt": "hi"})
    assert r.status_code == 422
```

---

### 6.7 — Phase 6 Definition of Done

| Check | Pass Condition |
|---|---|
| `uvicorn app.main:app --reload` starts with YAML validation | ✅ |
| `GET /health` → `{"status":"ok"}` | ✅ |
| `POST /api/v1/parse` extracts intent correctly | ✅ |
| `POST /api/v1/build` returns a JSON plan | ✅ |
| `POST /api/v1/code` accepts a plan and returns SimTalk | ✅ |
| `POST /api/v1/generate` runs full pipeline end-to-end | ✅ |
| Short prompt rejected with `422` | ✅ |
| `pytest tests/test_api.py` — all 6 tests pass | ✅ |

---
---

## PHASE 7 — Output Persistence

**Goal:** Save all artifacts to disk with timestamps for traceability.
**Timeline:** Week 3, Day 5
**Deliverable:** `utils/output_writer.py` — every run produces two files.

---

### 7.1 — Design

Every pipeline run saves:

```
outputs/
├── generated_json/
│   └── 20260528_180000_plan.json
└── generated_simtalk/
    └── 20260528_180000_output.simtalk
```

Files are timestamped so no run overwrites another. The `.simtalk` file includes a metadata header comment for traceability.

---

### 7.2 — `utils/output_writer.py`

```python
"""
utils/output_writer.py
───────────────────────
Persists generated JSON plans and SimTalk code to disk.

Output dirs:
  outputs/generated_json/     — <timestamp>_plan.json
  outputs/generated_simtalk/  — <timestamp>_output.simtalk
"""

from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path

JSON_DIR    = Path(os.getenv("OUTPUT_JSON_DIR",    "outputs/generated_json"))
SIMTALK_DIR = Path(os.getenv("OUTPUT_SIMTALK_DIR", "outputs/generated_simtalk"))


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def save_plan(plan: dict) -> Path:
    """
    Save a simulation plan dict as a JSON file.

    Returns:
        Path to the saved file.
    """
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    filename = JSON_DIR / f"{_timestamp()}_plan.json"
    with open(filename, "w") as f:
        json.dump(plan, f, indent=2)
    print(f"📄  Plan saved → {filename}")
    return filename


def save_simtalk(code: str, prompt: str = "") -> Path:
    """
    Save SimTalk code to a .simtalk file with a metadata header.

    Returns:
        Path to the saved file.
    """
    SIMTALK_DIR.mkdir(parents=True, exist_ok=True)
    filename = SIMTALK_DIR / f"{_timestamp()}_output.simtalk"

    header = (
        f"-- ════════════════════════════════════════\n"
        f"-- AI Harness V1 — Generated SimTalk\n"
        f"-- Generated : {datetime.now(timezone.utc).isoformat()}\n"
        f"-- Prompt    : {prompt[:120]}\n"
        f"-- ════════════════════════════════════════\n\n"
    )
    with open(filename, "w") as f:
        f.write(header + code)
    print(f"📄  SimTalk saved → {filename}")
    return filename


def list_outputs() -> dict:
    """Return a dict listing all saved JSON and SimTalk files."""
    json_files    = sorted(JSON_DIR.glob("*.json"))    if JSON_DIR.exists()    else []
    simtalk_files = sorted(SIMTALK_DIR.glob("*.simtalk")) if SIMTALK_DIR.exists() else []
    return {
        "json_plans": [str(f) for f in json_files],
        "simtalk_outputs": [str(f) for f in simtalk_files],
    }
```

---

### 7.3 — Add Outputs List Endpoint

```python
# Append to app/routes/generate.py

from utils.output_writer import list_outputs

@router.get("/outputs", tags=["Pipeline"])
def get_outputs():
    """List all persisted JSON and SimTalk output files."""
    return list_outputs()
```

---

### 7.4 — Output Writer Tests (`tests/test_output_writer.py`)

```python
import json
import pytest
from pathlib import Path
from utils.output_writer import save_plan, save_simtalk, list_outputs

PLAN = {
    "stations": [{"name": "S1", "type": "SingleProc"}],
    "buffers": [],
    "connections": [],
}
CODE = "method Init\n  var s1 := .Models.Frame.createObject(\"SingleProc\");\nend;"


def test_save_plan_creates_file(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    path = save_plan(PLAN)
    assert path.exists()
    data = json.loads(path.read_text())
    assert "stations" in data


def test_save_simtalk_creates_file(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(CODE, prompt="Test prompt")
    assert path.exists()
    content = path.read_text()
    assert "method Init" in content
    assert "Test prompt" in content


def test_simtalk_file_has_header(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(CODE, prompt="3 stations")
    content = path.read_text()
    assert "AI Harness V1" in content
    assert "Generated" in content


def test_list_outputs_returns_dict(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR",    tmp_path / "json")
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    save_plan(PLAN)
    save_simtalk(CODE)
    result = list_outputs()
    assert "json_plans" in result
    assert "simtalk_outputs" in result
    assert len(result["json_plans"]) == 1
    assert len(result["simtalk_outputs"]) == 1
```

---

### 7.5 — Phase 7 Definition of Done

| Check | Pass Condition |
|---|---|
| `save_plan()` writes `outputs/generated_json/<ts>_plan.json` | ✅ |
| `save_simtalk()` writes `outputs/generated_simtalk/<ts>_output.simtalk` | ✅ |
| SimTalk file starts with metadata header comment | ✅ |
| `GET /api/v1/outputs` lists all saved files | ✅ |
| Each test uses `tmp_path` — no pollution of real `outputs/` dir | ✅ |
| `pytest tests/test_output_writer.py` — all 4 tests pass | ✅ |

---
---

## PHASE 8 — Integration Testing

**Goal:** Prove end-to-end correctness with representative real prompts.
**Timeline:** Week 4, Days 1–3
**Deliverable:** Passing integration test suite + manual verification report.

---

### 8.1 — Integration Test Matrix

| # | Prompt | Expected Stations | Expected Buffers | Topology |
|---|---|---|---|---|
| T1 | "Create 3 stations in a line" | 3 SingleProc + Source + Drain | 0 | linear |
| T2 | "5 station assembly line with buffers" | 5 SingleProc + Source + Drain | 4 | linear |
| T3 | "3 stations with AGV transport" | 3 SingleProc + Source + Drain + AGVs | 0 | linear |
| T4 | "Parallel production with two lines" | 2 parallel branches | varies | parallel |
| T5 | "QC inspection after station 2, 4 stations total" | 4 stations + QC | varies | linear |

---

### 8.2 — `tests/test_integration.py`

```python
"""
tests/test_integration.py
──────────────────────────
End-to-end integration tests.
These tests call the real LLM — mark with pytest.mark.integration
so they are excluded from fast CI runs.

Run:
  pytest tests/test_integration.py -m integration -v
"""

import pytest
from app.services.pipeline_service import run_full_pipeline
from utils.json_validator import validate_plan
from utils.simtalk_validator import validate_simtalk

pytestmark = pytest.mark.integration


def _run(prompt: str) -> dict:
    return run_full_pipeline(prompt=prompt, save_outputs=False)


def _check(result: dict, min_stations: int, has_buffers: bool = False):
    """Shared assertions for all integration tests."""
    plan    = result["plan"]
    simtalk = result["simtalk"]

    # Plan must be schema-valid
    ok, errors = validate_plan(plan)
    assert ok, f"Plan validation failed: {errors}"

    # SimTalk must be structurally valid
    ok, errors = validate_simtalk(simtalk)
    assert ok, f"SimTalk validation failed: {errors}"

    # Station count (excluding Source and Drain)
    proc_stations = [
        s for s in plan["stations"]
        if s["type"] not in ("Source", "Drain")
    ]
    assert len(proc_stations) >= min_stations, (
        f"Expected ≥{min_stations} processing stations, got {len(proc_stations)}"
    )

    # Source and Drain always present
    types = [s["type"] for s in plan["stations"]]
    assert "Source" in types, "Missing Source"
    assert "Drain"  in types, "Missing Drain"

    # Buffer check
    if has_buffers:
        assert len(plan["buffers"]) > 0, "Expected buffers but got none"

    # SimTalk must contain method Init
    assert "method Init" in simtalk
    assert "end;" in simtalk


# ── Test Cases ────────────────────────────────────────────────────────────────

def test_t1_three_station_line():
    result = _run("Create 3 stations in a line")
    _check(result, min_stations=3, has_buffers=False)


def test_t2_five_station_with_buffers():
    result = _run("5 station assembly line with buffers between each station")
    _check(result, min_stations=5, has_buffers=True)
    assert len(result["plan"]["buffers"]) >= 4


def test_t3_agv_transport():
    result = _run("Create 3 stations with AGV transport between them")
    _check(result, min_stations=3)
    # AGV should appear somewhere in stations or SimTalk
    station_types = [s["type"] for s in result["plan"]["stations"]]
    simtalk_has_agv = "AGV" in result["simtalk"] or "TransportAgent" in result["simtalk"]
    assert "AGV" in station_types or simtalk_has_agv


def test_t4_parallel_lines():
    result = _run("Set up parallel production with two identical lines")
    plan = result["plan"]
    ok, errors = validate_plan(plan)
    assert ok, errors
    # Topology should be parallel
    assert plan.get("meta", {}).get("topology") == "parallel"


def test_t5_qc_inspection():
    result = _run("4 station line with QC inspection after station 2")
    _check(result, min_stations=4)
    # QC station should appear
    names = [s["name"] for s in result["plan"]["stations"]]
    has_qc = any("QC" in n or "qc" in n.lower() or "inspection" in n.lower() for n in names)
    assert has_qc, f"No QC station found. Stations: {names}"


def test_plan_connections_reference_valid_names():
    """All connection from/to names must exist in stations or buffers."""
    result = _run("Create 4 stations with buffers")
    plan = result["plan"]

    all_names = (
        {s["name"] for s in plan["stations"]} |
        {b["name"] for b in plan["buffers"]}
    )
    for conn in plan["connections"]:
        assert conn["from"] in all_names, f"Unknown from: {conn['from']}"
        assert conn["to"]   in all_names, f"Unknown to: {conn['to']}"
```

---

### 8.3 — pytest Configuration (`pytest.ini`)

```ini
[pytest]
markers =
    integration: marks tests that call the live LLM (deselect with -m "not integration")

testpaths = tests
```

**Running tests:**

```bash
# Fast tests only (mocked — run in CI)
pytest tests/ -m "not integration" -v

# Integration tests (real LLM — run manually)
pytest tests/test_integration.py -m integration -v

# All tests
pytest tests/ -v
```

---

### 8.4 — Manual Verification Checklist

Run `uvicorn app.main:app --reload` and test each endpoint manually:

```bash
# T1 — Health
curl http://localhost:8000/health

# T2 — Parse
curl -X POST http://localhost:8000/api/v1/parse \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Create 5 stations with buffers and AGV"}'

# T3 — Full pipeline
curl -X POST http://localhost:8000/api/v1/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Create 3 station assembly line with buffers", "save_outputs": true}'

# T4 — Verify output files were saved
ls -la outputs/generated_json/
ls -la outputs/generated_simtalk/

# T5 — List outputs endpoint
curl http://localhost:8000/api/v1/outputs
```

**What to verify in the SimTalk output:**

- [ ] Starts with `method Init`
- [ ] Ends with `end;`
- [ ] Every station name from the JSON plan appears in the code
- [ ] All `.successor` assignments use declared variables
- [ ] Source is the first object created
- [ ] Drain is the last object created

---

### 8.5 — Phase 8 Definition of Done

| Check | Pass Condition |
|---|---|
| T1: 3-station line plan validates against schema | ✅ |
| T2: 5-station plan has ≥ 4 buffers | ✅ |
| T3: AGV appears in plan or SimTalk | ✅ |
| T4: Parallel plan has topology = "parallel" | ✅ |
| T5: QC station name appears in plan | ✅ |
| All connection `from`/`to` names exist in stations/buffers | ✅ |
| `pytest tests/ -m "not integration"` — 100% pass (CI gate) | ✅ |
| `pytest tests/test_integration.py -m integration` — ≥ 5/6 pass | ✅ |
| Manual: `POST /generate` returns SimTalk within 30s | ✅ |
| Manual: Output files appear in `outputs/` dirs | ✅ |

---

## Final: V1 Complete — All 8 Phases

```
Phase 0 ── Scaffold ──────── uvicorn starts, /health works
Phase 1 ── YAML Context ──── builder + coder context files validated
Phase 2 ── Utils ─────────── parser + json_validator + yaml_loader
Phase 3 ── JSON Schema ────── simulation_schema.json, strict Draft-07
Phase 4 ── Builder Skill ──── NL → JSON, retry loop, meta injection
Phase 5 ── Coder Skill ────── JSON → SimTalk, symbol table validation
Phase 6 ── FastAPI Layer ──── 5 endpoints, Pydantic models, error handling
Phase 7 ── Persistence ────── timestamped JSON + SimTalk artifacts
Phase 8 ── Integration Tests ─ 6 real-LLM test cases, CI gates

POST /api/v1/generate  →  "Create 5 stations with buffers"
                       →  { simtalk: "method Init\n  ...\nend;", plan: {...} }
```

---

*Detailed plan authored: 2026-05-28 | AI Harness V1 | Team 6*
