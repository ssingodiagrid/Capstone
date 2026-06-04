# AI Harness V1 — Phase 0 & Phase 1: Detailed Plan

---

## PHASE 0 — Project Scaffold

**Goal:** Create a bootable project skeleton that all future phases build on top of.  
**Timeline:** Week 1, Days 1–2  
**Deliverable:** Server starts, `GET /health` returns `200 OK`

---

### 0.1 — Repository Initialization

**Steps:**

```bash
# 1. Navigate to project root
cd /Users/ssingodia/Desktop/Team_6

# 2. Create a Python virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Initialize git
git init
echo ".venv/" >> .gitignore
echo "__pycache__/" >> .gitignore
echo "*.pyc" >> .gitignore
echo ".env" >> .gitignore
echo "outputs/" >> .gitignore
```

---

### 0.2 — Directory Structure Creation

Create every folder and placeholder file up front so imports never fail.

```bash
mkdir -p app/routes app/services app/workflows
mkdir -p skills context templates/station_templates templates/routing_templates templates/simtalk_templates
mkdir -p schemas outputs/generated_json outputs/generated_simtalk
mkdir -p utils tests

# Placeholder __init__.py files
touch app/__init__.py
touch app/routes/__init__.py
touch app/services/__init__.py
touch app/workflows/__init__.py
touch skills/__init__.py
touch utils/__init__.py
touch tests/__init__.py
```

**Final layout:**

```
Team_6/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── routes/
│   │   ├── __init__.py
│   │   └── generate.py
│   ├── services/
│   │   ├── __init__.py
│   │   └── pipeline_service.py
│   └── workflows/
│       ├── __init__.py
│       └── full_pipeline.py
├── skills/
│   ├── __init__.py
│   ├── builder_skill.py
│   └── coder_skill.py
├── context/
│   ├── builder_context.yaml
│   └── coder_context.yaml
├── templates/
│   ├── station_templates/
│   ├── routing_templates/
│   └── simtalk_templates/
├── schemas/
│   └── simulation_schema.json
├── outputs/
│   ├── generated_json/
│   └── generated_simtalk/
├── utils/
│   ├── __init__.py
│   ├── parser.py
│   ├── yaml_loader.py
│   └── json_validator.py
├── tests/
│   └── __init__.py
├── .env
├── .env.example
└── requirements.txt
```

---

### 0.3 — Dependencies

**`requirements.txt`:**

```
# API
fastapi==0.111.0
uvicorn[standard]==0.30.1
pydantic==2.7.1

# LLM
google-generativeai==0.7.2
langchain-google-genai==1.0.3

# Context & Validation
pyyaml==6.0.1
jsonschema==4.22.0

# Utilities
python-dotenv==1.0.1

# Testing
pytest==8.2.0
httpx==0.27.0
```

**Install:**

```bash
pip install -r requirements.txt
```

---

### 0.4 — Environment Configuration

**`.env.example`** (commit this):

```ini
# Google Gemini
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.5-flash

# App settings
ENVIRONMENT=development
LOG_LEVEL=INFO
MAX_RETRIES=2

# Output paths (optional overrides)
OUTPUT_JSON_DIR=outputs/generated_json
OUTPUT_SIMTALK_DIR=outputs/generated_simtalk
```

**`.env`** (never commit — already gitignored):

```ini
GEMINI_API_KEY=<your real key>
GEMINI_MODEL=gemini-2.5-flash
ENVIRONMENT=development
LOG_LEVEL=INFO
MAX_RETRIES=2
```

---

### 0.5 — FastAPI Entry Point

**`app/main.py`:**

```python
"""
app/main.py — AI Harness V1 Entry Point
"""

from fastapi import FastAPI
from app.routes import generate

app = FastAPI(
    title="AI Harness V1",
    description="Natural Language → SimTalk Code Generator",
    version="1.0.0",
)

app.include_router(generate.router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok", "version": "1.0.0"}
```

**`app/routes/generate.py`** (stub only for Phase 0):

```python
"""
app/routes/generate.py — Pipeline API routes (stub for Phase 0)
"""

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class GenerateRequest(BaseModel):
    prompt: str
    save_outputs: bool = True


class GenerateResponse(BaseModel):
    simtalk: str
    plan: dict
    metadata: dict


@router.post("/generate", response_model=GenerateResponse, tags=["Pipeline"])
def generate(request: GenerateRequest):
    # Stub — will be wired in Phase 6
    return GenerateResponse(
        simtalk="-- SimTalk placeholder",
        plan={},
        metadata={"status": "stub"},
    )


@router.post("/build", tags=["Pipeline"])
def build(request: GenerateRequest):
    return {"plan": {}, "status": "stub"}


@router.post("/code", tags=["Pipeline"])
def code(request: dict):
    return {"simtalk": "-- stub", "status": "stub"}
```

---

### 0.6 — Verify Phase 0 is Complete

```bash
# Start the server
uvicorn app.main:app --reload

# In another terminal — confirm health endpoint
curl http://localhost:8000/health
# Expected: {"status":"ok","version":"1.0.0"}

# Check OpenAPI docs load
open http://localhost:8000/docs
```

### Phase 0 — Definition of Done

| Check | Pass Condition |
|---|---|
| `uvicorn app.main:app --reload` starts without errors | ✅ |
| `GET /health` returns `{"status": "ok"}` | ✅ |
| `GET /docs` shows Swagger UI with 4 endpoints | ✅ |
| All `__init__.py` files present, no ImportError | ✅ |
| `.env.example` committed, `.env` gitignored | ✅ |

---
---

## PHASE 1 — YAML Context Files

**Goal:** Author the two domain knowledge files that ground every LLM call.  
**Timeline:** Week 1, Days 3–5  
**Deliverable:** Two complete, validated YAML files that cover all PlantSim V1 object types.

These files are the **single source of truth** for the system. They replace the need for the LLM to guess PlantSim object names, SimTalk syntax, or naming conventions.

---

### 1.1 — `context/builder_context.yaml`

This file tells the Builder Skill what objects exist in Plant Simulation and how to model a factory topology.

**Full file content:**

```yaml
# ============================================================
# builder_context.yaml
# AI Harness V1 — Builder Skill Domain Context
# Used by: skills/builder_skill.py
# Purpose: Ground the LLM in valid PlantSim object types,
#          topology rules, and naming conventions.
# ============================================================

version: "1.0"
target_software: "Siemens Plant Simulation 2302"

# ------------------------------------------------------------
# OBJECT TYPES
# Every object the Builder is allowed to place in a plan.
# ------------------------------------------------------------
object_types:

  SingleProc:
    description: >
      A single-process workstation. Processes one entity at a time.
      The most common station type on a production line.
    use_when:
      - A station performs a sequential operation (drilling, assembly, welding)
      - Only one part is processed at a time
    default_properties:
      cycle_time: 30          # seconds
      setup_time: 0
      capacity: 1
      failure_rate: 0.0
    roles:
      - assembly
      - inspection
      - welding
      - painting
      - drilling

  ParallelProc:
    description: >
      A multi-process workstation. Processes multiple entities simultaneously.
    use_when:
      - Multiple identical operations happen in parallel
      - Throughput must match a high-speed upstream station
    default_properties:
      cycle_time: 30
      capacity: 3
      failure_rate: 0.0

  Buffer:
    description: >
      A FIFO queue between stations. Decouples upstream and downstream throughput.
    use_when:
      - Stations have different cycle times
      - A station is prone to failure (buffer absorbs starvation)
      - User explicitly requests buffers
    default_properties:
      capacity: 10
      strategy: FIFO
    naming_rule: "Buffer_<upstream_station>_<downstream_station>"

  Source:
    description: >
      Generates entities (parts, products) into the simulation.
      Every model must have exactly one Source.
    default_properties:
      inter_arrival_time: 30   # seconds between part arrivals
      entity_type: "Part"
    count: 1                   # always exactly 1 Source per model
    position: first            # always the first node in the topology

  Drain:
    description: >
      Destroys entities that have completed processing. Acts as the sink.
      Every model must have exactly one Drain.
    count: 1                   # always exactly 1 Drain per model
    position: last             # always the last node in the topology

  AGV:
    description: >
      Automated Guided Vehicle. Transports entities between stations
      when conveyors are not used.
    use_when:
      - User requests AGV transport
      - Layout is non-linear (workshop, job shop)
    default_properties:
      speed: 1.0               # meters per second
      load_time: 5             # seconds
      unload_time: 5
      route: []
    naming_rule: "AGV_<N>"

  Connector:
    description: >
      A passive routing element. Connects two nodes with a relationship.
      Used to represent material flow between objects.
    use_when:
      - Two objects must be linked in the flow
      - No buffer is needed between them

# ------------------------------------------------------------
# TOPOLOGY PATTERNS
# High-level layout templates the Builder chooses from.
# ------------------------------------------------------------
topology_patterns:

  linear:
    description: >
      Stations arranged in a single sequential chain.
      Source → S1 → S2 → ... → Sn → Drain
    use_when:
      - User says "assembly line", "production line", "sequential"
      - No branching or parallel paths mentioned
    buffer_placement: between_every_station_if_cycle_times_differ

  parallel:
    description: >
      Multiple identical lines running in parallel, fed from a single Source.
      Source → [Fork] → Line_A & Line_B → [Merge] → Drain
    use_when:
      - User mentions "parallel", "redundant", "two lines"
    requires:
      - Fork object
      - Merge object

  branching:
    description: >
      Flow splits after a station, each branch leads to different processing.
    use_when:
      - User mentions "routing", "variants", "product types"
    requires:
      - Routing table or attribute-based routing logic

  merge:
    description:
      Two upstream flows merge into a single downstream station.
    use_when:
      - User mentions "merge", "combine", "join"

# ------------------------------------------------------------
# BUFFER RULES
# When and how to insert buffers into the plan.
# ------------------------------------------------------------
buffer_rules:
  insert_between_stations_when:
    - cycle_time_difference_exceeds: 10  # seconds
    - station_has_failure_rate_above: 0.05
    - user_explicitly_requests: true
  default_capacity: 10
  max_capacity: 100
  naming: "Buffer_<from>_<to>"
  position: immediately_after_upstream_station

# ------------------------------------------------------------
# AGV RULES
# ------------------------------------------------------------
agv_rules:
  min_agvs_for_single_line: 1
  speed_default: 1.0           # m/s
  route_format: list_of_station_names
  add_when:
    - user_mentions_agv: true
    - topology: "parallel"
    - topology: "branching"

# ------------------------------------------------------------
# NAMING CONVENTIONS
# All object names must follow these patterns exactly.
# ------------------------------------------------------------
naming_conventions:
  station:    "Station_<N>"           # N = 1-indexed integer
  buffer:     "Buffer_<from>_<to>"   # from/to = station names
  agv:        "AGV_<N>"
  source:     "Source"               # always singular, no number
  drain:      "Drain"                # always singular, no number
  parallel_proc: "ParallelStation_<N>"
  fork:       "Fork_<N>"
  merge:      "Merge_<N>"
  rules:
    - use_underscore_not_hyphen: true
    - no_spaces: true
    - pascal_case_for_type: true
    - sequential_numbering_starts_at: 1

# ------------------------------------------------------------
# PLANTSIM CONSTRAINTS
# Hard limits the Builder must never exceed.
# ------------------------------------------------------------
plantsim_constraints:
  max_stations_per_line: 50
  max_buffers_per_model: 100
  max_agvs: 20
  source_count: 1
  drain_count: 1
  min_stations: 1
  model_root_path: ".Models.Frame"

# ------------------------------------------------------------
# JSON OUTPUT FORMAT
# The exact structure the Builder must produce.
# ------------------------------------------------------------
output_format:
  required_keys:
    - meta
    - stations
    - buffers
    - connections
  meta_fields:
    - description
    - topology
    - generated_at
  station_required_fields:
    - name
    - type
  connection_required_fields:
    - from
    - to
```

---

### 1.2 — `context/coder_context.yaml`

This file tells the Coder Skill exactly how to write SimTalk code for every object type.

**Full file content:**

```yaml
# ============================================================
# coder_context.yaml
# AI Harness V1 — Coder Skill Domain Context
# Used by: skills/coder_skill.py
# Purpose: Ground the LLM in valid SimTalk syntax, object
#          creation APIs, connection patterns, and method templates.
# ============================================================

version: "1.0"
simtalk_version: "2019.1"
target_software: "Siemens Plant Simulation 2302"

# ------------------------------------------------------------
# SIMTALK LANGUAGE BASICS
# ------------------------------------------------------------
language_rules:
  - Variables declared with: "var <name> := <value>;"
  - Assignment operator: ":="
  - Statement terminator: ";"
  - String literals: double quotes  e.g.  "Station_1"
  - Comments: "-- this is a comment"
  - Case sensitive: true
  - Block structure: "begin ... end;"
  - Method signature: "method <Name>\n  -- body\nend;"

# ------------------------------------------------------------
# OBJECT CREATION SYNTAX
# How to create each PlantSim object type via SimTalk.
# Model root is always: .Models.Frame
# ------------------------------------------------------------
object_creation:

  SingleProc:
    template: |
      var {var_name} := .Models.Frame.createObject("SingleProc");
      {var_name}.name := "{obj_name}";
      {var_name}.cycleTime := {cycle_time};
    var_naming: "s{n}"        # s1, s2, s3 ...
    properties:
      cycleTime:   number (seconds)
      setupTime:   number (seconds)
      capacity:    integer

  ParallelProc:
    template: |
      var {var_name} := .Models.Frame.createObject("ParallelProc");
      {var_name}.name := "{obj_name}";
      {var_name}.cycleTime := {cycle_time};
      {var_name}.capacity := {capacity};
    var_naming: "pp{n}"

  Buffer:
    template: |
      var {var_name} := .Models.Frame.createObject("Buffer");
      {var_name}.name := "{obj_name}";
      {var_name}.capacity := {capacity};
    var_naming: "buf{n}"       # buf1, buf2 ...
    properties:
      capacity: integer

  Source:
    template: |
      var {var_name} := .Models.Frame.createObject("Source");
      {var_name}.name := "Source";
      {var_name}.interArrivalTime := {inter_arrival_time};
    var_naming: "src"          # always "src", only one Source

  Drain:
    template: |
      var {var_name} := .Models.Frame.createObject("Drain");
      {var_name}.name := "Drain";
    var_naming: "drn"          # always "drn", only one Drain

  AGV:
    template: |
      var {var_name} := .Models.Frame.createObject("TransportAgent");
      {var_name}.name := "{obj_name}";
      {var_name}.speed := {speed};
    var_naming: "agv{n}"

# ------------------------------------------------------------
# CONNECTION SYNTAX
# How to wire successor/predecessor relationships.
# ------------------------------------------------------------
connection_syntax:
  simple_successor: |
    -- Connect {from_var} → {to_var}
    {from_var}.successor := {to_var};

  rules:
    - Use .successor to connect one station to the next
    - Source always connects to the first station or buffer
    - Drain is the final successor in the chain
    - Do NOT set .predecessor — Plant Simulation infers it
    - Connections must follow the order defined in "connections" array

# ------------------------------------------------------------
# METHOD TEMPLATES
# Standard SimTalk methods used in every model.
# ------------------------------------------------------------
method_templates:

  init_method:
    description: >
      Called at simulation start. Creates all objects and wires connections.
      This is the primary generated method.
    template: |
      method Init
        -- ── Object Creation ──────────────────────────────
        {object_creation_block}

        -- ── Connections ──────────────────────────────────
        {connections_block}

        -- ── Properties ───────────────────────────────────
        {properties_block}
      end;

  on_sim_start:
    description: Called when simulation run begins.
    template: |
      method OnSimStart
        -- Reset counters or initialize state here
      end;

  on_entity_enter:
    description: Fires when a part enters a station.
    template: |
      method OnEnter (theObject: Object)
        -- theObject is the entity entering this station
      end;

# ------------------------------------------------------------
# ROUTING TEMPLATES
# SimTalk patterns for routing logic.
# ------------------------------------------------------------
routing_templates:

  sequential:
    description: Simple A → B → C chain using .successor
    template: |
      {a}.successor := {b};
      {b}.successor := {c};

  table_routing:
    description: >
      Use a routing table object when parts must be sent to
      different stations based on an attribute.
    template: |
      var rt := .Models.Frame.createObject("TableFile");
      rt.name := "RoutingTable";
      -- Populate routing table rows based on part type

  attribute_routing:
    description: >
      Route based on a custom entity attribute inside OnExit method.
    template: |
      method OnExit (theEntity: Object)
        if theEntity.partType = "TypeA" then
          self.successor := stationA;
        else
          self.successor := stationB;
        end;
      end;

# ------------------------------------------------------------
# PROPERTY SETTER PATTERNS
# Common property assignments in SimTalk.
# ------------------------------------------------------------
property_setters:
  set_name:           "{var}.name := \"{name}\";"
  set_cycle_time:     "{var}.cycleTime := {value};"
  set_capacity:       "{var}.capacity := {value};"
  set_inter_arrival:  "{var}.interArrivalTime := {value};"
  set_speed:          "{var}.speed := {value};"
  set_successor:      "{var}.successor := {target_var};"

# ------------------------------------------------------------
# FULL EXAMPLE — 3-Station Linear Line
# The Coder should produce output matching this style.
# ------------------------------------------------------------
example_output:
  prompt: "Create a 3-station linear assembly line with buffers"
  simtalk: |
    method Init
      -- ── Create Objects ───────────────────────────────────
      var src   := .Models.Frame.createObject("Source");
      src.name  := "Source";
      src.interArrivalTime := 30;

      var s1    := .Models.Frame.createObject("SingleProc");
      s1.name   := "Station_1";
      s1.cycleTime := 30;

      var buf1  := .Models.Frame.createObject("Buffer");
      buf1.name := "Buffer_Station_1_Station_2";
      buf1.capacity := 10;

      var s2    := .Models.Frame.createObject("SingleProc");
      s2.name   := "Station_2";
      s2.cycleTime := 30;

      var buf2  := .Models.Frame.createObject("Buffer");
      buf2.name := "Buffer_Station_2_Station_3";
      buf2.capacity := 10;

      var s3    := .Models.Frame.createObject("SingleProc");
      s3.name   := "Station_3";
      s3.cycleTime := 30;

      var drn   := .Models.Frame.createObject("Drain");
      drn.name  := "Drain";

      -- ── Wire Connections ─────────────────────────────────
      src.successor  := s1;
      s1.successor   := buf1;
      buf1.successor := s2;
      s2.successor   := buf2;
      buf2.successor := s3;
      s3.successor   := drn;
    end;

# ------------------------------------------------------------
# NAMING CONVENTIONS (mirrors builder_context.yaml)
# Must stay in sync — Coder uses these to generate variable names.
# ------------------------------------------------------------
naming_conventions:
  station_var:  "s{n}"        # s1, s2, s3
  buffer_var:   "buf{n}"      # buf1, buf2
  source_var:   "src"
  drain_var:    "drn"
  agv_var:      "agv{n}"
  object_type_map:
    Station:      "SingleProc"
    Buffer:       "Buffer"
    Source:       "Source"
    Drain:        "Drain"
    AGV:          "TransportAgent"

# ------------------------------------------------------------
# VALIDATION RULES
# Rules the SimTalk validator (utils/simtalk_validator.py) checks.
# ------------------------------------------------------------
validation_rules:
  - Every createObject call must assign to a variable
  - Every "from" in connections must exist as a declared variable
  - Every "to" in connections must exist as a declared variable
  - Source must appear before any station in creation order
  - Drain must appear after all stations in creation order
  - All successor assignments must use variables, not string names
  - begin/end blocks must be balanced
  - No raw string node names in .successor — must use var references
```

---

### 1.3 — YAML Loader Stub (`utils/yaml_loader.py`)

Author this now so Phase 1 is immediately usable:

```python
"""
utils/yaml_loader.py
─────────────────────
Singleton loader for YAML context files.
Reads each file once, caches in memory.
"""

import yaml
from pathlib import Path
from functools import lru_cache

CONTEXT_DIR = Path(__file__).parent.parent / "context"


@lru_cache(maxsize=None)
def get_builder_context() -> dict:
    """Load and cache builder_context.yaml."""
    path = CONTEXT_DIR / "builder_context.yaml"
    with open(path, "r") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def get_coder_context() -> dict:
    """Load and cache coder_context.yaml."""
    path = CONTEXT_DIR / "coder_context.yaml"
    with open(path, "r") as f:
        return yaml.safe_load(f)


def reload_contexts() -> None:
    """Force re-read of YAML files (useful in dev mode)."""
    get_builder_context.cache_clear()
    get_coder_context.cache_clear()
```

**Smoke test:**

```bash
python - <<'EOF'
from utils.yaml_loader import get_builder_context, get_coder_context
bc = get_builder_context()
cc = get_coder_context()
print("Builder keys:", list(bc.keys()))
print("Coder keys:",   list(cc.keys()))
assert "object_types" in bc
assert "object_creation" in cc
print("✅ Both YAML files load cleanly.")
EOF
```

---

### 1.4 — Phase 1 Validation Checklist

Run these checks before marking Phase 1 complete:

```bash
# 1. Verify YAML syntax is valid
python -c "import yaml; yaml.safe_load(open('context/builder_context.yaml'))"
python -c "import yaml; yaml.safe_load(open('context/coder_context.yaml'))"

# 2. Verify loader works
python -c "from utils.yaml_loader import get_builder_context, get_coder_context; \
           bc=get_builder_context(); cc=get_coder_context(); \
           print('builder keys:', list(bc.keys())); \
           print('coder keys:', list(cc.keys()))"

# 3. Verify all required sections exist
python - <<'EOF'
from utils.yaml_loader import get_builder_context, get_coder_context

bc = get_builder_context()
cc = get_coder_context()

REQUIRED_BUILDER = [
    "object_types", "topology_patterns", "buffer_rules",
    "agv_rules", "naming_conventions", "plantsim_constraints", "output_format"
]
REQUIRED_CODER = [
    "language_rules", "object_creation", "connection_syntax",
    "method_templates", "routing_templates", "property_setters",
    "example_output", "naming_conventions", "validation_rules"
]

for key in REQUIRED_BUILDER:
    assert key in bc, f"Missing builder key: {key}"
for key in REQUIRED_CODER:
    assert key in cc, f"Missing coder key: {key}"

print("✅ All required YAML sections present.")
EOF
```

### Phase 1 — Definition of Done

| Check | Pass Condition |
|---|---|
| `builder_context.yaml` parses without YAML errors | ✅ |
| `coder_context.yaml` parses without YAML errors | ✅ |
| All 7 required builder sections present | ✅ |
| All 9 required coder sections present | ✅ |
| `utils/yaml_loader.py` caches both files | ✅ |
| Smoke test prints all keys and `✅ Both YAML files load cleanly` | ✅ |
| `example_output` in coder context produces valid SimTalk pattern | ✅ |

---

## Summary: Phase 0 + Phase 1 Completion Criteria

```
Phase 0 ─────────────────────────────────────────────────────
  ✅ Repo scaffold created (all dirs + __init__.py files)
  ✅ requirements.txt installed in .venv
  ✅ .env + .env.example present
  ✅ app/main.py + app/routes/generate.py (stubs)
  ✅ uvicorn app.main:app --reload starts
  ✅ GET /health → {"status":"ok","version":"1.0.0"}
  ✅ GET /docs   → Swagger UI loads

Phase 1 ─────────────────────────────────────────────────────
  ✅ context/builder_context.yaml — all 7 sections authored
  ✅ context/coder_context.yaml  — all 9 sections authored
  ✅ utils/yaml_loader.py        — singleton loader with cache
  ✅ All YAML validation checks pass
  ✅ Ready for Phase 2 (utils/parser.py)
```

---

*Detailed plan authored: 2026-05-28 | AI Harness V1 | Team 6*
