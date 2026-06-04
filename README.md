# AI Harness V1 — Project Plan
### Natural Language → Structured JSON → SimTalk Code Generation

---

## 1. Project Overview

The **AI Harness** is an agentic pipeline that converts a plain-English factory description into executable **SimTalk** code for Siemens Plant Simulation. It is composed of two primary skills:

| Skill | Input | Output |
|---|---|---|
| **Builder Skill** | Natural language prompt | Structured JSON plan |
| **Coder Skill** | Structured JSON plan | SimTalk code |

The system currently has a working **Knowledge Graph prototype** (Neo4j + Gemini) that provides graph-aware Q&A, SimTalk generation from graph context, and autonomous debugging. The V1 pipeline described here **replaces the graph-backed context** with a **YAML-driven context** and introduces a full FastAPI layer with structured JSON as the intermediate representation between Builder and Coder.

---

## 2. Current State vs. Target State

### What Already Exists (Knowledge Graph Prototype)

| Component | File | Status |
|---|---|---|
| Graph-Aware Q&A Agent | `agents/builder.py` | ✅ Done |
| SimTalk Generator | `agents/coder.py` | ✅ Done |
| Autonomous Debugger | `agents/debugger.py` | ✅ Done |
| Neo4j Schema + Seeder | `graph/neo4j_setup.py` | ✅ Done |
| Cypher Query Helpers | `graph/graph_queries.py` | ✅ Done |
| Gemini LLM Wrapper | `llm/gemini.py` | ✅ Done |
| CLI Entry Point | `main.py` | ✅ Done |

### What V1 Adds (This Plan)

| Component | Description | Status |
|---|---|---|
| FastAPI Backend | REST API layer for all pipeline calls | 🔲 To Build |
| Request Parser | Extract intent, entities & constraints from NL | 🔲 To Build |
| Builder Skill (V1) | YAML-context + LLM → structured JSON | 🔲 To Build |
| Coder Skill (V1) | Structured JSON + YAML-context → SimTalk | 🔲 To Build |
| `builder_context.yaml` | Station templates, naming rules, PlantSim constraints | 🔲 To Build |
| `coder_context.yaml` | SimTalk syntax, method templates, routing rules | 🔲 To Build |
| JSON Schema Validator | Validate intermediate JSON before Coder receives it | 🔲 To Build |
| SimTalk Validator | Lightweight syntax check on generated SimTalk | 🔲 To Build |
| Output Writer | Persist JSON and SimTalk artifacts to disk | 🔲 To Build |

---

## 3. Architecture

```
User (Natural Language)
        │
        ▼
┌─────────────────────────────────────────────┐
│             FastAPI Backend                 │
│  app/main.py · routes/ · services/          │
│  POST /generate   POST /build   POST /code  │
└────────────────────┬────────────────────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │     Request Parser     │  utils/parser.py
        │  Extract intent,       │
        │  entities, constraints │
        └────────────┬───────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │     Builder Skill      │  skills/builder_skill.py
        │  NL + builder_context  │──► context/builder_context.yaml
        │  → Structured JSON     │
        └────────────┬───────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │   JSON Validator       │  utils/json_validator.py
        │  schemas/simulation_   │
        │  schema.json           │
        └────────────┬───────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │      Coder Skill       │  skills/coder_skill.py
        │  JSON + coder_context  │──► context/coder_context.yaml
        │  → SimTalk Code        │
        └────────────┬───────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │   SimTalk Validator    │  utils/simtalk_validator.py
        │  Syntax + structure    │
        │  check                 │
        └────────────┬───────────┘
                     │
                     ▼
        ┌────────────────────────┐
        │     Response API       │
        │  { simtalk, json,      │
        │    metadata }          │
        └────────────────────────┘
```

---

## 4. Directory Structure

```
project/
│
├── app/
│   ├── main.py                  # FastAPI entry point
│   ├── routes/
│   │   ├── __init__.py
│   │   └── generate.py          # POST /generate (full pipeline)
│   ├── services/
│   │   ├── __init__.py
│   │   └── pipeline_service.py  # Orchestrates Parser → Builder → Coder
│   └── workflows/
│       ├── __init__.py
│       └── full_pipeline.py     # Full pipeline workflow logic
│
├── skills/
│   ├── __init__.py
│   ├── builder_skill.py         # Builder Skill: NL → JSON
│   └── coder_skill.py           # Coder Skill:  JSON → SimTalk
│
├── context/
│   ├── builder_context.yaml     # Station types, buffer rules, naming conventions
│   └── coder_context.yaml       # SimTalk syntax, method templates, routing rules
│
├── templates/
│   ├── station_templates/       # Per-type station template prompts
│   ├── routing_templates/       # Routing logic prompts
│   └── simtalk_templates/       # Raw SimTalk snippet templates
│
├── schemas/
│   └── simulation_schema.json   # JSON Schema for the intermediate plan
│
├── outputs/
│   ├── generated_json/          # Persisted JSON plans (timestamped)
│   └── generated_simtalk/       # Persisted SimTalk outputs (timestamped)
│
└── utils/
    ├── __init__.py
    ├── parser.py                # NL → ParsedIntent extraction
    ├── yaml_loader.py           # Load + cache YAML context files
    └── json_validator.py        # Validate JSON against simulation_schema.json
```

---

## 5. Development Phases

### Phase 0 — Project Scaffold *(Week 1)*

**Goal:** Set up the repository skeleton so all subsequent phases have a stable base.

- [ ] Create directory structure as above
- [ ] Initialize `pyproject.toml` / `requirements.txt` with:
  - `fastapi`, `uvicorn`, `pydantic`, `pyyaml`, `jsonschema`
  - `google-generativeai` / `langchain-google-genai`
  - `python-dotenv`
- [ ] Create `.env.example` with:
  - `GEMINI_API_KEY`
  - `ENVIRONMENT` (dev / prod)
- [ ] Wire up a minimal `app/main.py` that returns `{"status": "ok"}` on `GET /health`
- [ ] Confirm the server starts: `uvicorn app.main:app --reload`

**Deliverable:** A repo that boots with a working health endpoint.

---

### Phase 1 — YAML Context Files *(Week 1)*

**Goal:** Author the two context files that ground every LLM call. These are the "brains" of the system — they encode all domain knowledge about Plant Simulation.

#### `context/builder_context.yaml`

Must include:
- `object_types` — `SingleProc`, `Buffer`, `Source`, `Drain`, `AGV`, `Connector`
- `station_templates` — default properties for each type (cycle time, capacity, etc.)
- `buffer_rules` — when to insert a buffer, default capacity, naming rules
- `agv_rules` — when to include AGVs, speed defaults, route format
- `naming_conventions` — e.g. `Station_<N>`, `Buffer_<A>_<B>`, `AGV_<N>`
- `plantsim_constraints` — maximum stations per line, max buffer depth, etc.
- `topology_patterns` — `linear`, `parallel`, `branching`, `merge`

#### `context/coder_context.yaml`

Must include:
- `simtalk_version` — target SimTalk version (e.g. `2019.1`)
- `object_creation_syntax` — how to create each object type via SimTalk API
- `connection_syntax` — how to wire `successor`/`predecessor` relationships
- `method_templates` — `EventController.init`, `EventController.onSimStart`, etc.
- `routing_templates` — table-based routing, attribute-based routing examples
- `property_setters` — SimTalk property assignment patterns
- `naming_conventions` — same as builder, so IDs remain consistent

**Deliverable:** Two thoroughly commented YAML files that an LLM can parse and use as in-context documentation.

---

### Phase 2 — Utils Layer *(Week 1–2)*

**Goal:** Build the shared utility modules that both skills depend on.

#### `utils/parser.py`

```python
# ParsedIntent dataclass
@dataclass
class ParsedIntent:
    raw_prompt: str
    num_stations: int | None
    topology: str          # "linear" | "parallel" | "branching"
    has_buffers: bool
    has_agvs: bool
    has_qc: bool
    special_constraints: list[str]
```

- Use regex + LLM fallback to extract structured intent from free-form text
- Return a `ParsedIntent` object consumed by the Builder Skill

#### `utils/yaml_loader.py`

- Singleton loader — reads YAML files once, caches in memory
- Exposes `get_builder_context()` and `get_coder_context()`
- Supports hot-reload for dev mode

#### `utils/json_validator.py`

- Validate a dict against `schemas/simulation_schema.json`
- Return structured errors if invalid (field, path, message)
- Used between Builder and Coder to catch malformed plans early

**Deliverable:** Importable, unit-testable utility modules.

---

### Phase 3 — JSON Schema *(Week 2)*

**Goal:** Define the canonical intermediate representation that connects the Builder and Coder.

#### `schemas/simulation_schema.json`

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "SimulationPlan",
  "type": "object",
  "required": ["stations", "buffers", "connections"],
  "properties": {
    "meta": {
      "type": "object",
      "properties": {
        "description": { "type": "string" },
        "topology": { "type": "string" },
        "generated_at": { "type": "string", "format": "date-time" }
      }
    },
    "stations": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["name", "type"],
        "properties": {
          "name": { "type": "string" },
          "type": { "type": "string", "enum": ["SingleProc","Buffer","Source","Drain","AGV"] },
          "cycle_time": { "type": "number" },
          "capacity": { "type": "integer" },
          "role": { "type": "string" }
        }
      }
    },
    "buffers": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["name", "capacity"],
        "properties": {
          "name": { "type": "string" },
          "capacity": { "type": "integer" }
        }
      }
    },
    "connections": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["from", "to"],
        "properties": {
          "from": { "type": "string" },
          "to": { "type": "string" },
          "type": { "type": "string" }
        }
      }
    }
  }
}
```

**Deliverable:** A versioned JSON Schema file that acts as a contract between Builder and Coder.

---

### Phase 4 — Builder Skill *(Week 2)*

**Goal:** Implement the Builder Skill that converts natural language to a validated JSON plan.

**File:** `skills/builder_skill.py`

```python
class BuilderSkill:
    def __init__(self, context: dict, llm):
        self.context = context    # loaded from builder_context.yaml
        self.llm = llm

    def run(self, parsed_intent: ParsedIntent) -> dict:
        """
        1. Build a structured prompt using YAML context + parsed intent
        2. Call LLM → raw JSON string
        3. Parse + validate against simulation_schema.json
        4. Return validated plan dict
        """
```

**Prompt Construction Strategy:**

The Builder prompt should include:
1. The full `builder_context.yaml` serialized as readable YAML inline
2. The extracted `ParsedIntent` fields
3. A few-shot example of a valid JSON plan
4. An explicit instruction to return **only valid JSON, no prose**

**LLM Output Handling:**

- Strip markdown fences (` ```json ... ``` `)
- Parse with `json.loads()`
- Validate with `json_validator.py`
- If validation fails → retry with error message appended to prompt (max 2 retries)

**Deliverable:** A `BuilderSkill` class that reliably produces valid JSON plans.

---

### Phase 5 — Coder Skill *(Week 3)*

**Goal:** Implement the Coder Skill that converts a JSON plan to SimTalk code.

**File:** `skills/coder_skill.py`

```python
class CoderSkill:
    def __init__(self, context: dict, llm):
        self.context = context    # loaded from coder_context.yaml
        self.llm = llm

    def run(self, plan: dict) -> str:
        """
        1. Build a structured prompt using YAML context + JSON plan
        2. Call LLM → raw SimTalk string
        3. Run SimTalk validator
        4. Return validated SimTalk code
        """
```

**Prompt Construction Strategy:**

The Coder prompt should include:
1. The `coder_context.yaml` serialized inline (SimTalk syntax rules, templates)
2. The full JSON plan as pretty-printed JSON
3. A few-shot example input/output pair
4. Explicit instruction to generate **only SimTalk**, no explanations

**SimTalk Validation (`utils/simtalk_validator.py`):**

Lightweight checks:
- Every `createObject()` call has a matching variable assignment
- Every `from` station in `connections` appears as a variable
- No undefined identifiers (basic symbol table check)
- Balanced `begin`/`end` blocks

**Deliverable:** A `CoderSkill` class that produces runnable SimTalk from any valid JSON plan.

---

### Phase 6 — FastAPI Layer *(Week 3)*

**Goal:** Expose the pipeline via a clean REST API.

#### Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/parse` | NL → ParsedIntent (debug endpoint) |
| `POST` | `/build` | NL → JSON plan |
| `POST` | `/code` | JSON plan → SimTalk |
| `POST` | `/generate` | Full pipeline: NL → SimTalk |

#### Request / Response Models (Pydantic)

```python
class GenerateRequest(BaseModel):
    prompt: str
    save_outputs: bool = True

class GenerateResponse(BaseModel):
    simtalk: str
    plan: dict
    metadata: dict
```

#### `app/services/pipeline_service.py`

Orchestrates the full pipeline:
```
parse(prompt) → build(intent) → validate(plan) → code(plan) → validate(simtalk)
```

**Deliverable:** A FastAPI app runnable with `uvicorn app.main:app --reload`.

---

### Phase 7 — Output Persistence *(Week 3)*

**Goal:** Save all intermediate and final artifacts to disk for traceability.

- `outputs/generated_json/<timestamp>_plan.json`
- `outputs/generated_simtalk/<timestamp>_output.simtalk`
- Each output file includes a metadata header:
  ```
  # Generated: 2026-05-28T18:00:00
  # Prompt: "Create 5 station assembly line with buffers"
  # Model: gemini-2.5-flash
  ```

**Deliverable:** All runs are automatically saved and traceable.

---

### Phase 8 — Integration Testing *(Week 4)*

**Goal:** Verify end-to-end correctness with a suite of representative prompts.

#### Test Cases

| Prompt | Expected JSON Stations | Expected SimTalk Objects |
|---|---|---|
| "Create 3 stations in a line" | 3 SingleProc | 3 createObject calls |
| "Add buffers between 5 stations" | 5 stations + 4 buffers | 9 createObject calls |
| "5 station line with AGV transport" | 5 stations + AGVs | stations + AGV setup |
| "Parallel assembly with merge point" | Branching topology | Fork/join SimTalk |

#### Test Infrastructure

- `tests/test_parser.py` — unit test ParsedIntent extraction
- `tests/test_builder.py` — unit test JSON plan generation
- `tests/test_coder.py` — unit test SimTalk generation
- `tests/test_api.py` — integration test via HTTP (httpx)

**Deliverable:** A passing test suite that validates the V1 pipeline.

---

## 6. Key Design Decisions

### D1: YAML Context Files as Ground Truth
All domain knowledge (PlantSim object types, SimTalk syntax, naming conventions) lives in YAML files. This means:
- LLM prompts are always grounded — no hallucinated object types or syntax
- Context can be updated without changing Python code
- Non-engineers can edit and extend the domain knowledge

### D2: JSON as the Builder→Coder Contract
A strict JSON Schema ensures the two skills are decoupled:
- Builder can be swapped for a rule-based system
- Coder can be swapped for a template engine
- The pipeline is testable at the seam

### D3: Retry Logic in Both Skills
Both Builder and Coder use a **validate → retry** pattern (max 2 retries):
- On failure, the validation error is appended to the next prompt
- This is a simple form of self-correction without a dedicated Reviewer agent

### D4: File-Based Output Storage
All artifacts are saved to disk with timestamps. This enables:
- Debugging failed generations
- Audit trail for generated SimTalk
- Future integration with a Reviewer or Debugger skill

---

## 7. Technology Stack

| Layer | Technology |
|---|---|
| **LLM** | Google Gemini (`gemini-2.5-flash`) |
| **API Framework** | FastAPI + Uvicorn |
| **Data Validation** | Pydantic v2 + jsonschema |
| **Context Files** | YAML (PyYAML) |
| **Graph DB** | Neo4j (existing prototype — optional for V1) |
| **Testing** | pytest + httpx |
| **Environment** | python-dotenv |

---

## 8. Versioning Roadmap

| Version | Scope |
|---|---|
| **V1 (This Plan)** | Builder Skill + Coder Skill + FastAPI + YAML Context |
| **V2** | Reviewer Skill + Debug Skill + self-healing loop |
| **V3** | Live Plant Simulation COM execution via COM bridge |
| **V4** | Optimizer Skill + autonomous experimentation |
| **V5** | Knowledge Graph integration + Multi-Agent Orchestration |

---

## 9. Definition of Done (V1)

- [ ] `POST /generate` accepts a natural language prompt and returns valid SimTalk
- [ ] `builder_context.yaml` and `coder_context.yaml` cover all PlantSim V1 object types
- [ ] Intermediate JSON is validated against `simulation_schema.json` on every run
- [ ] All runs produce persisted artifacts in `outputs/`
- [ ] Integration test suite passes for ≥ 4 representative prompts
- [ ] Server starts with `uvicorn app.main:app --reload` and returns `200` on `/health`

---

*Plan authored: 2026-05-28 | AI Harness V1 | Team 6*
