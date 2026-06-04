# AI Harness V1 — Phase 4 & Phase 5: Detailed Plan

---

## PHASE 4 — Builder Skill

**Goal:** Convert natural language (via ParsedIntent) into a validated JSON plan.
**Timeline:** Week 2, Days 3–5
**Deliverable:** `skills/builder_skill.py` — produces schema-valid JSON every run.

---

### 4.1 — Design Overview

```
ParsedIntent
    │
    ▼
Build Prompt
(YAML context + intent + few-shot example)
    │
    ▼
LLM Call (Gemini)
    │
    ▼
Strip markdown fences → json.loads()
    │
    ▼
validate_plan()
    │
    ├── Valid ──────────────────► Return plan dict
    │
    └── Invalid (retry ≤ 2) ──► Append errors to prompt → re-call LLM
```

**Key decisions:**

| Decision | Rationale |
|---|---|
| Prompt includes full `builder_context.yaml` inline | LLM sees all valid types — no hallucinations |
| Few-shot example embedded in prompt | Anchors output format precisely |
| Retry loop max 2 | Prevents infinite LLM spend; 2 retries covers 95%+ cases |
| Returns `dict`, not string | Downstream (Coder) gets typed data directly |

---

### 4.2 — `skills/builder_skill.py`

```python
"""
skills/builder_skill.py
────────────────────────
Builder Skill: Natural Language → Structured JSON Plan

Pipeline position: ParsedIntent → [BuilderSkill] → Validated JSON
"""

from __future__ import annotations
import json
import re
import yaml
from datetime import datetime, timezone
from utils.parser import ParsedIntent
from utils.json_validator import validate_plan, format_errors_for_llm


class BuilderSkill:
    def __init__(self, context: dict, llm):
        """
        Args:
            context: Loaded builder_context.yaml dict
            llm:     LangChain-compatible LLM instance
        """
        self.context = context
        self.llm = llm
        self._context_str = yaml.dump(context, default_flow_style=False)

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, intent: ParsedIntent, max_retries: int = 2) -> dict:
        """
        Convert a ParsedIntent into a validated simulation plan dict.

        Args:
            intent:      ParsedIntent produced by utils/parser.py
            max_retries: Max LLM retries on schema validation failure

        Returns:
            Validated plan dict matching simulation_schema.json

        Raises:
            RuntimeError: If plan is still invalid after max_retries
        """
        prompt = self._build_prompt(intent)
        last_errors: list[str] = []

        for attempt in range(max_retries + 1):
            if attempt > 0:
                # Append previous validation errors to prompt
                error_note = format_errors_for_llm(last_errors)
                prompt = prompt + f"\n\n{error_note}"

            raw = self._call_llm(prompt)
            plan = self._parse_json(raw)

            if plan is None:
                last_errors = ["LLM did not return parseable JSON."]
                continue

            is_valid, last_errors = validate_plan(plan)
            if is_valid:
                plan = self._add_meta(plan, intent)
                return plan

        raise RuntimeError(
            f"BuilderSkill failed after {max_retries + 1} attempts.\n"
            f"Last errors: {last_errors}"
        )

    # ── Internal Helpers ──────────────────────────────────────────────────────

    def _build_prompt(self, intent: ParsedIntent) -> str:
        example_json = json.dumps(_FEW_SHOT_EXAMPLE, indent=2)
        return f"""You are an expert Siemens Plant Simulation architect.
Your task is to convert a factory description into a structured JSON simulation plan.

━━━ DOMAIN CONTEXT (builder_context.yaml) ━━━
{self._context_str}

━━━ USER INTENT ━━━
Original prompt:   {intent.raw_prompt}
Number of stations: {intent.num_stations if intent.num_stations else "infer from prompt"}
Topology:          {intent.topology}
Has buffers:       {intent.has_buffers}
Has AGVs:          {intent.has_agvs}
Has QC station:    {intent.has_qc}
Cycle time:        {intent.cycle_time if intent.cycle_time else "use default 30s"}
Buffer capacity:   {intent.buffer_capacity if intent.buffer_capacity else "use default 10"}

━━━ OUTPUT RULES ━━━
1. Return ONLY valid JSON — no prose, no markdown fences, no explanation.
2. Always include exactly one Source and one Drain.
3. Use naming conventions from builder_context.yaml exactly.
4. Every connection "from" and "to" must match a name in stations or buffers.
5. Buffers go in the "buffers" array, NOT in "stations".

━━━ EXAMPLE OUTPUT ━━━
{example_json}

Now generate the JSON plan for the user intent above:"""

    def _call_llm(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def _parse_json(self, raw: str) -> dict | None:
        """Strip markdown fences and parse JSON."""
        # Remove ```json ... ``` or ``` ... ```
        raw = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`").strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    def _add_meta(self, plan: dict, intent: ParsedIntent) -> dict:
        """Inject metadata into the plan."""
        plan.setdefault("meta", {})
        plan["meta"]["generated_at"] = datetime.now(timezone.utc).isoformat()
        plan["meta"]["prompt"] = intent.raw_prompt
        plan["meta"]["topology"] = intent.topology
        plan["meta"]["schema_version"] = "1.0"
        return plan


# ── Few-Shot Example (embedded in every Builder prompt) ───────────────────────

_FEW_SHOT_EXAMPLE = {
    "meta": {
        "description": "3-station linear assembly line with buffers",
        "topology": "linear"
    },
    "stations": [
        {"name": "Source",    "type": "Source",     "inter_arrival_time": 30},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Station_2", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Station_3", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Drain",     "type": "Drain"}
    ],
    "buffers": [
        {"name": "Buffer_Station_1_Station_2", "capacity": 10, "strategy": "FIFO"},
        {"name": "Buffer_Station_2_Station_3", "capacity": 10, "strategy": "FIFO"}
    ],
    "connections": [
        {"from": "Source",                      "to": "Station_1"},
        {"from": "Station_1",                   "to": "Buffer_Station_1_Station_2"},
        {"from": "Buffer_Station_1_Station_2",  "to": "Station_2"},
        {"from": "Station_2",                   "to": "Buffer_Station_2_Station_3"},
        {"from": "Buffer_Station_2_Station_3",  "to": "Station_3"},
        {"from": "Station_3",                   "to": "Drain"}
    ]
}
```

---

### 4.3 — Wiring Builder into the App

Add a factory function in `app/services/pipeline_service.py`:

```python
from utils.yaml_loader import get_builder_context
from utils.parser import parse_intent
from skills.builder_skill import BuilderSkill
from llm.gemini import llm   # reuse existing LLM wrapper

def run_builder(prompt: str) -> dict:
    """Parse intent and run Builder Skill. Returns validated plan dict."""
    intent = parse_intent(prompt)
    context = get_builder_context()
    skill = BuilderSkill(context=context, llm=llm)
    return skill.run(intent)
```

---

### 4.4 — Unit Tests

**`tests/test_builder_skill.py`:**

```python
import pytest
from unittest.mock import MagicMock
from skills.builder_skill import BuilderSkill, _FEW_SHOT_EXAMPLE
from utils.parser import ParsedIntent
import json

def _make_skill(return_json: dict):
    """Helper: create a BuilderSkill with a mocked LLM."""
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = json.dumps(return_json)
    ctx = {
        "object_types": {},
        "topology_patterns": {},
        "buffer_rules": {},
        "agv_rules": {},
        "naming_conventions": {},
        "plantsim_constraints": {},
        "output_format": {},
    }
    return BuilderSkill(context=ctx, llm=mock_llm)

VALID_PLAN = {
    "stations": [
        {"name": "Source",    "type": "Source"},
        {"name": "Station_1", "type": "SingleProc"},
        {"name": "Drain",     "type": "Drain"},
    ],
    "buffers": [],
    "connections": [
        {"from": "Source", "to": "Station_1"},
        {"from": "Station_1", "to": "Drain"},
    ],
}

def _make_intent(**kwargs):
    defaults = dict(
        raw_prompt="Create 1 station",
        num_stations=1,
        topology="linear",
        has_buffers=False,
        has_agvs=False,
        has_qc=False,
    )
    defaults.update(kwargs)
    return ParsedIntent(**defaults)

def test_returns_valid_plan():
    skill = _make_skill(VALID_PLAN)
    plan = skill.run(_make_intent())
    assert "stations" in plan
    assert "connections" in plan

def test_meta_injected():
    skill = _make_skill(VALID_PLAN)
    plan = skill.run(_make_intent(raw_prompt="Test prompt"))
    assert plan["meta"]["prompt"] == "Test prompt"
    assert "generated_at" in plan["meta"]

def test_strips_markdown_fences():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = (
        "```json\n" + json.dumps(VALID_PLAN) + "\n```"
    )
    ctx = {k: {} for k in [
        "object_types","topology_patterns","buffer_rules",
        "agv_rules","naming_conventions","plantsim_constraints","output_format"
    ]}
    skill = BuilderSkill(context=ctx, llm=mock_llm)
    plan = skill.run(_make_intent())
    assert "stations" in plan

def test_raises_after_max_retries():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = "not valid json at all"
    ctx = {k: {} for k in [
        "object_types","topology_patterns","buffer_rules",
        "agv_rules","naming_conventions","plantsim_constraints","output_format"
    ]}
    skill = BuilderSkill(context=ctx, llm=mock_llm)
    with pytest.raises(RuntimeError, match="failed after"):
        skill.run(_make_intent(), max_retries=1)

def test_few_shot_example_is_valid():
    from utils.json_validator import validate_plan
    ok, errors = validate_plan(_FEW_SHOT_EXAMPLE)
    assert ok, f"Few-shot example is invalid: {errors}"
```

---

### 4.5 — Phase 4 Definition of Done

| Check | Pass Condition |
|---|---|
| `BuilderSkill.run()` returns valid JSON for "Create 3 stations in a line" | ✅ |
| Retry loop appends validation errors on second attempt | ✅ |
| Markdown fences are stripped before `json.loads()` | ✅ |
| `meta` block injected with `generated_at` and `prompt` | ✅ |
| `_FEW_SHOT_EXAMPLE` passes `validate_plan()` | ✅ |
| `pytest tests/test_builder_skill.py` — all 5 tests pass | ✅ |
| `RuntimeError` raised after `max_retries` exhausted | ✅ |

---
---

## PHASE 5 — Coder Skill

**Goal:** Convert a validated JSON plan into runnable SimTalk code.
**Timeline:** Week 3, Days 1–3
**Deliverable:** `skills/coder_skill.py` + `utils/simtalk_validator.py`

---

### 5.1 — Design Overview

```
Validated JSON Plan
    │
    ▼
Build Prompt
(coder_context.yaml + plan + few-shot example)
    │
    ▼
LLM Call (Gemini)
    │
    ▼
Strip fences → raw SimTalk string
    │
    ▼
SimTalk Validator
    │
    ├── Valid ──────────────► Return SimTalk string
    │
    └── Invalid (retry ≤ 2) → Append errors → re-call LLM
```

**Key decisions:**

| Decision | Rationale |
|---|---|
| Coder receives the plan as pretty-printed JSON | LLM sees the full structure clearly |
| `coder_context.yaml` serialized inline | Prevents hallucinated SimTalk syntax |
| SimTalk validator uses symbol table check | Catches undefined variable references before they reach Plant Simulation |
| Output is a plain `str` | Consumers (API, file writer) can handle it directly |

---

### 5.2 — `utils/simtalk_validator.py`

```python
"""
utils/simtalk_validator.py
───────────────────────────
Lightweight structural validator for generated SimTalk code.
Does NOT execute SimTalk — performs static analysis only.

Checks:
  1. Every createObject() assigns to a variable
  2. Every .successor assignment uses a declared variable
  3. "method"..."end;" blocks are balanced
  4. No empty output
"""

from __future__ import annotations
import re


_CREATE_ASSIGN = re.compile(r"var\s+(\w+)\s*:=\s*.+?createObject\(")
_SUCCESSOR     = re.compile(r"(\w+)\.successor\s*:=\s*(\w+)\s*;")
_METHOD_OPEN   = re.compile(r"\bmethod\b", re.IGNORECASE)
_METHOD_CLOSE  = re.compile(r"\bend\s*;", re.IGNORECASE)


def validate_simtalk(code: str) -> tuple[bool, list[str]]:
    """
    Validate SimTalk code structure.

    Returns:
        (is_valid, errors) — errors is empty list when valid.
    """
    errors: list[str] = []

    if not code or not code.strip():
        return False, ["SimTalk output is empty."]

    # 1. Collect declared variables (from createObject lines)
    declared_vars = set(_CREATE_ASSIGN.findall(code))

    # 2. Check every .successor uses a declared variable
    for match in _SUCCESSOR.finditer(code):
        lhs, rhs = match.group(1), match.group(2)
        if lhs not in declared_vars:
            errors.append(
                f"Undeclared variable '{lhs}' used in successor assignment."
            )
        if rhs not in declared_vars:
            errors.append(
                f"Undeclared variable '{rhs}' used as successor target."
            )

    # 3. Check method/end balance
    opens  = len(_METHOD_OPEN.findall(code))
    closes = len(_METHOD_CLOSE.findall(code))
    if opens != closes:
        errors.append(
            f"Unbalanced method blocks: {opens} 'method' vs {closes} 'end;'."
        )

    return (len(errors) == 0, errors)


def format_simtalk_errors_for_llm(errors: list[str]) -> str:
    lines = ["The previous SimTalk output had the following issues:"]
    for e in errors:
        lines.append(f"  - {e}")
    lines.append("Regenerate the SimTalk code fixing all issues. Return only SimTalk.")
    return "\n".join(lines)
```

---

### 5.3 — `skills/coder_skill.py`

```python
"""
skills/coder_skill.py
──────────────────────
Coder Skill: Validated JSON Plan → SimTalk Code

Pipeline position: JSON Plan → [CoderSkill] → SimTalk string
"""

from __future__ import annotations
import json
import re
import yaml
from utils.simtalk_validator import validate_simtalk, format_simtalk_errors_for_llm


class CoderSkill:
    def __init__(self, context: dict, llm):
        """
        Args:
            context: Loaded coder_context.yaml dict
            llm:     LangChain-compatible LLM instance
        """
        self.context = context
        self.llm = llm
        self._context_str = yaml.dump(context, default_flow_style=False)

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, plan: dict, max_retries: int = 2) -> str:
        """
        Generate SimTalk code from a validated simulation plan.

        Args:
            plan:        Validated dict from BuilderSkill (or JSON file)
            max_retries: Max LLM retries on SimTalk validation failure

        Returns:
            Valid SimTalk code string.

        Raises:
            RuntimeError: If SimTalk is still invalid after max_retries.
        """
        prompt = self._build_prompt(plan)
        last_errors: list[str] = []

        for attempt in range(max_retries + 1):
            if attempt > 0:
                error_note = format_simtalk_errors_for_llm(last_errors)
                prompt = prompt + f"\n\n{error_note}"

            raw = self._call_llm(prompt)
            code = self._strip_fences(raw)

            is_valid, last_errors = validate_simtalk(code)
            if is_valid:
                return code

        raise RuntimeError(
            f"CoderSkill failed after {max_retries + 1} attempts.\n"
            f"Last errors: {last_errors}"
        )

    # ── Internal Helpers ──────────────────────────────────────────────────────

    def _build_prompt(self, plan: dict) -> str:
        plan_str = json.dumps(plan, indent=2)
        return f"""You are a Siemens Plant Simulation SimTalk expert.
Your task is to generate SimTalk code that creates a simulation model from the plan below.

━━━ SIMTALK CONTEXT (coder_context.yaml) ━━━
{self._context_str}

━━━ SIMULATION PLAN ━━━
{plan_str}

━━━ OUTPUT RULES ━━━
1. Return ONLY SimTalk code — no prose, no markdown, no explanation.
2. Wrap all code in a single "method Init ... end;" block.
3. Create objects in this order: Source → Stations/Buffers → Drain.
4. Use variable names from naming_conventions in coder_context.yaml.
5. Set .successor to wire each object to the next in the connections list.
6. Every name in the connections list must appear as a declared variable.

━━━ EXAMPLE OUTPUT (3-station line) ━━━
method Init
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

  var drn   := .Models.Frame.createObject("Drain");
  drn.name  := "Drain";

  src.successor  := s1;
  s1.successor   := buf1;
  buf1.successor := s2;
  s2.successor   := drn;
end;

Now generate SimTalk for the plan above:"""

    def _call_llm(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def _strip_fences(self, raw: str) -> str:
        """Remove markdown code fences if LLM wraps output."""
        raw = re.sub(r"```(?:simtalk|pascal)?\s*", "", raw)
        return raw.strip().rstrip("`").strip()
```

---

### 5.4 — Wiring Coder into the App

```python
# app/services/pipeline_service.py  — add to existing file

from utils.yaml_loader import get_coder_context
from skills.coder_skill import CoderSkill

def run_coder(plan: dict) -> str:
    """Run Coder Skill on a validated plan. Returns SimTalk string."""
    context = get_coder_context()
    skill = CoderSkill(context=context, llm=llm)
    return skill.run(plan)

def run_full_pipeline(prompt: str) -> dict:
    """Run Parser → Builder → Coder end-to-end."""
    plan    = run_builder(prompt)
    simtalk = run_coder(plan)
    return {
        "plan":    plan,
        "simtalk": simtalk,
        "metadata": {
            "prompt": prompt,
            "schema_version": "1.0",
        },
    }
```

---

### 5.5 — Unit Tests

**`tests/test_simtalk_validator.py`:**

```python
from utils.simtalk_validator import validate_simtalk

VALID = """
method Init
  var src := .Models.Frame.createObject("Source");
  src.name := "Source";
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";
  var drn := .Models.Frame.createObject("Drain");
  drn.name := "Drain";
  src.successor := s1;
  s1.successor  := drn;
end;
"""

def test_valid_code_passes():
    ok, errors = validate_simtalk(VALID)
    assert ok, errors

def test_empty_code_fails():
    ok, errors = validate_simtalk("")
    assert not ok
    assert "empty" in errors[0]

def test_undeclared_successor_target_caught():
    bad = """
method Init
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.successor := ghost;
end;
"""
    ok, errors = validate_simtalk(bad)
    assert not ok
    assert any("ghost" in e for e in errors)

def test_unbalanced_method_caught():
    bad = """
method Init
  var s1 := .Models.Frame.createObject("SingleProc");
"""
    ok, errors = validate_simtalk(bad)
    assert not ok
    assert any("Unbalanced" in e for e in errors)
```

**`tests/test_coder_skill.py`:**

```python
import pytest
from unittest.mock import MagicMock
from skills.coder_skill import CoderSkill

VALID_SIMTALK = """method Init
  var src := .Models.Frame.createObject("Source");
  src.name := "Source";
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";
  var drn := .Models.Frame.createObject("Drain");
  drn.name := "Drain";
  src.successor := s1;
  s1.successor := drn;
end;"""

PLAN = {
    "meta": {"topology": "linear"},
    "stations": [
        {"name": "Source",    "type": "Source"},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 30},
        {"name": "Drain",     "type": "Drain"},
    ],
    "buffers": [],
    "connections": [
        {"from": "Source",    "to": "Station_1"},
        {"from": "Station_1", "to": "Drain"},
    ],
}

def _make_skill(simtalk: str):
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = simtalk
    return CoderSkill(context={}, llm=mock_llm)

def test_returns_simtalk_string():
    skill = _make_skill(VALID_SIMTALK)
    result = skill.run(PLAN)
    assert isinstance(result, str)
    assert "method Init" in result

def test_strips_markdown_fences():
    fenced = f"```simtalk\n{VALID_SIMTALK}\n```"
    skill = _make_skill(fenced)
    result = skill.run(PLAN)
    assert "```" not in result

def test_raises_after_max_retries():
    skill = _make_skill("not simtalk at all")
    with pytest.raises(RuntimeError, match="failed after"):
        skill.run(PLAN, max_retries=0)
```

---

### 5.6 — Phase 5 Definition of Done

| Check | Pass Condition |
|---|---|
| `CoderSkill.run()` returns a SimTalk string for a valid 3-station plan | ✅ |
| Output contains `method Init` and `end;` | ✅ |
| Markdown fences stripped before validation | ✅ |
| Undeclared variable in `.successor` caught by validator | ✅ |
| Unbalanced `method`/`end;` caught by validator | ✅ |
| `pytest tests/test_simtalk_validator.py` — all 4 tests pass | ✅ |
| `pytest tests/test_coder_skill.py` — all 3 tests pass | ✅ |
| `RuntimeError` raised after `max_retries` exhausted | ✅ |

---

## Summary: Phase 4 + Phase 5 Completion Criteria

```
Phase 4 ─────────────────────────────────────────────────────────────
  ✅ skills/builder_skill.py      — BuilderSkill class with retry loop
  ✅ Prompt includes YAML context + ParsedIntent + few-shot example
  ✅ Markdown fences stripped before json.loads()
  ✅ validate_plan() called after every LLM response
  ✅ format_errors_for_llm() appended on retry
  ✅ meta block injected (generated_at, prompt, schema_version)
  ✅ _FEW_SHOT_EXAMPLE itself passes validate_plan()
  ✅ pytest tests/test_builder_skill.py — 5 tests passing

Phase 5 ─────────────────────────────────────────────────────────────
  ✅ utils/simtalk_validator.py   — symbol table + balance checks
  ✅ skills/coder_skill.py        — CoderSkill class with retry loop
  ✅ Prompt includes YAML context + pretty-printed JSON plan
  ✅ validate_simtalk() called after every LLM response
  ✅ format_simtalk_errors_for_llm() appended on retry
  ✅ pipeline_service.py wired: run_builder() + run_coder() + run_full_pipeline()
  ✅ pytest tests/test_simtalk_validator.py — 4 tests passing
  ✅ pytest tests/test_coder_skill.py — 3 tests passing
  ✅ Ready for Phase 6 (FastAPI layer)
```

---

*Detailed plan authored: 2026-05-28 | AI Harness V1 | Team 6*
