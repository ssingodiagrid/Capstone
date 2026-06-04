"""
tests/test_builder_skill.py
────────────────────────────
Unit tests for skills/builder_skill.py
All LLM calls are mocked — no real API calls in this suite.
"""

import json
import pytest
from unittest.mock import MagicMock, patch
from skills.builder_skill import BuilderSkill, _FEW_SHOT_EXAMPLE
from utils.parser import ParsedIntent
from utils.json_validator import validate_plan


# ── Helpers ────────────────────────────────────────────────────────────────────

MINIMAL_CONTEXT = {
    "object_types": {},
    "topology_patterns": {},
    "buffer_rules": {},
    "agv_rules": {},
    "naming_conventions": {},
    "plantsim_constraints": {},
    "output_format": {},
}

VALID_PLAN = {
    "stations": [
        {"name": "Source",    "type": "Source",     "inter_arrival_time": 30},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 30},
        {"name": "Drain",     "type": "Drain"},
    ],
    "buffers": [],
    "connections": [
        {"from": "Source",    "to": "Station_1"},
        {"from": "Station_1", "to": "Drain"},
    ],
}


def _make_skill(return_value: str) -> BuilderSkill:
    """Create a BuilderSkill with a mocked LLM."""
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = return_value
    return BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)


def _make_intent(**overrides) -> ParsedIntent:
    defaults = dict(
        raw_prompt="Create 1 station",
        num_stations=1,
        topology="linear",
        has_buffers=False,
        has_agvs=False,
        has_qc=False,
        has_parallel_proc=False,
    )
    defaults.update(overrides)
    return ParsedIntent(**defaults)


# ── Core behaviour ─────────────────────────────────────────────────────────────

def test_returns_valid_plan_dict():
    skill = _make_skill(json.dumps(VALID_PLAN))
    plan = skill.run(_make_intent())
    assert isinstance(plan, dict)
    assert "stations" in plan
    assert "buffers" in plan
    assert "connections" in plan


def test_meta_injected_on_success():
    skill = _make_skill(json.dumps(VALID_PLAN))
    plan = skill.run(_make_intent(raw_prompt="Test prompt", topology="linear"))
    assert plan["meta"]["prompt"] == "Test prompt"
    assert plan["meta"]["topology"] == "linear"
    assert plan["meta"]["schema_version"] == "1.0"
    assert "generated_at" in plan["meta"]


def test_strips_json_markdown_fence():
    fenced = "```json\n" + json.dumps(VALID_PLAN) + "\n```"
    skill = _make_skill(fenced)
    plan = skill.run(_make_intent())
    assert "stations" in plan


def test_strips_plain_markdown_fence():
    fenced = "```\n" + json.dumps(VALID_PLAN) + "\n```"
    skill = _make_skill(fenced)
    plan = skill.run(_make_intent())
    assert "stations" in plan


def test_llm_called_once_on_first_success():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = json.dumps(VALID_PLAN)
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    skill.run(_make_intent())
    assert mock_llm.invoke.call_count == 1


# ── Retry logic ────────────────────────────────────────────────────────────────

def test_retries_on_invalid_json():
    """LLM returns bad JSON first, valid JSON second."""
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [
        MagicMock(content="not json at all!!!"),
        MagicMock(content=json.dumps(VALID_PLAN)),
    ]
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    plan = skill.run(_make_intent(), max_retries=2)
    assert "stations" in plan
    assert mock_llm.invoke.call_count == 2


def test_retries_on_schema_invalid_plan():
    """LLM returns schema-invalid plan first, valid plan second."""
    invalid_plan = {"stations": [], "buffers": [], "connections": []}  # empty stations fails minItems
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [
        MagicMock(content=json.dumps(invalid_plan)),
        MagicMock(content=json.dumps(VALID_PLAN)),
    ]
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    plan = skill.run(_make_intent(), max_retries=2)
    assert len(plan["stations"]) > 0


def test_raises_runtime_error_after_max_retries():
    """LLM always returns non-JSON — should exhaust retries and raise."""
    skill = _make_skill("this is not json at all")
    with pytest.raises(RuntimeError, match="failed to produce a valid plan"):
        skill.run(_make_intent(), max_retries=1)


def test_raises_after_max_retries_with_bad_schema():
    """LLM always returns empty stations — should exhaust retries and raise."""
    bad_plan = {"stations": [], "buffers": [], "connections": []}
    skill = _make_skill(json.dumps(bad_plan))
    with pytest.raises(RuntimeError, match="failed to produce a valid plan"):
        skill.run(_make_intent(), max_retries=0)


def test_error_appended_to_prompt_on_retry():
    """Second LLM call prompt should contain error context from first attempt."""
    invalid_plan = {"stations": [], "buffers": [], "connections": []}
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [
        MagicMock(content=json.dumps(invalid_plan)),
        MagicMock(content=json.dumps(VALID_PLAN)),
    ]
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    skill.run(_make_intent(), max_retries=2)

    second_call_prompt = mock_llm.invoke.call_args_list[1][0][0]
    assert "violations" in second_call_prompt or "errors" in second_call_prompt.lower()


# ── Few-shot example integrity ─────────────────────────────────────────────────

def test_few_shot_example_passes_schema_validation():
    """The embedded few-shot example must itself be a valid plan."""
    ok, errors = validate_plan(_FEW_SHOT_EXAMPLE)
    assert ok, f"_FEW_SHOT_EXAMPLE is invalid: {errors}"


def test_few_shot_has_source_and_drain():
    types = [s["type"] for s in _FEW_SHOT_EXAMPLE["stations"]]
    assert "Source" in types
    assert "Drain"  in types


def test_few_shot_connections_reference_valid_names():
    all_names = (
        {s["name"] for s in _FEW_SHOT_EXAMPLE["stations"]}
        | {b["name"] for b in _FEW_SHOT_EXAMPLE["buffers"]}
    )
    for conn in _FEW_SHOT_EXAMPLE["connections"]:
        assert conn["from"] in all_names, f"Unknown from: {conn['from']}"
        assert conn["to"]   in all_names, f"Unknown to: {conn['to']}"


# ── Prompt construction ────────────────────────────────────────────────────────

def test_prompt_contains_raw_prompt():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = json.dumps(VALID_PLAN)
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    skill.run(_make_intent(raw_prompt="MY_UNIQUE_PROMPT_STRING"))
    called_prompt = mock_llm.invoke.call_args[0][0]
    assert "MY_UNIQUE_PROMPT_STRING" in called_prompt


def test_prompt_contains_topology():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = json.dumps(VALID_PLAN)
    skill = BuilderSkill(context=MINIMAL_CONTEXT, llm=mock_llm)
    skill.run(_make_intent(topology="parallel"))
    called_prompt = mock_llm.invoke.call_args[0][0]
    assert "parallel" in called_prompt
