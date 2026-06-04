"""
tests/test_simtalk_validator.py + tests/test_coder_skill.py combined
──────────────────────────────────────────────────────────────────────
Unit tests for:
  - utils/simtalk_validator.py
  - skills/coder_skill.py
All LLM calls are mocked — no real API calls in this suite.
"""

import json
import pytest
from unittest.mock import MagicMock
from utils.simtalk_validator import validate_simtalk, format_simtalk_errors_for_llm
from skills.coder_skill import CoderSkill


# ═══════════════════════════════════════════════════════════════════
# SIMTALK VALIDATOR TESTS
# ═══════════════════════════════════════════════════════════════════

VALID_SIMTALK = """method Init
  var src  := .Models.Frame.createObject("Source");
  src.name := "Source";
  src.interArrivalTime := 30;

  var s1   := .Models.Frame.createObject("SingleProc");
  s1.name  := "Station_1";
  s1.cycleTime := 30;

  var s2   := .Models.Frame.createObject("SingleProc");
  s2.name  := "Station_2";
  s2.cycleTime := 30;

  var drn  := .Models.Frame.createObject("Drain");
  drn.name := "Drain";

  src.successor := s1;
  s1.successor  := s2;
  s2.successor  := drn;
end;"""


def test_valid_simtalk_passes():
    ok, errors = validate_simtalk(VALID_SIMTALK)
    assert ok is True, f"Expected valid, got errors: {errors}"
    assert errors == []


def test_empty_string_fails():
    ok, errors = validate_simtalk("")
    assert ok is False
    assert any("empty" in e.lower() for e in errors)


def test_whitespace_only_fails():
    ok, errors = validate_simtalk("   \n\t  ")
    assert ok is False


def test_no_create_object_calls_fails():
    code = "method Init\n  -- nothing here\nend;"
    ok, errors = validate_simtalk(code)
    assert ok is False
    assert any("createObject" in e for e in errors)


def test_undeclared_successor_lhs_caught():
    bad = """method Init
  var s1 := .Models.Frame.createObject("SingleProc");
  ghost.successor := s1;
end;"""
    ok, errors = validate_simtalk(bad)
    assert ok is False
    assert any("ghost" in e for e in errors)


def test_undeclared_successor_rhs_caught():
    bad = """method Init
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.successor := ghost;
end;"""
    ok, errors = validate_simtalk(bad)
    assert ok is False
    assert any("ghost" in e for e in errors)


def test_unbalanced_method_missing_end_caught():
    bad = """method Init
  var s1 := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";"""
    ok, errors = validate_simtalk(bad)
    assert ok is False
    assert any("Unbalanced" in e or "method" in e.lower() for e in errors)


def test_unbalanced_extra_end_caught():
    bad = VALID_SIMTALK + "\nend;"   # extra end;
    ok, errors = validate_simtalk(bad)
    assert ok is False


def test_all_declared_vars_collected():
    """Verify all three variables are detected in symbol table."""
    code = """method Init
  var src := .Models.Frame.createObject("Source");
  var s1  := .Models.Frame.createObject("SingleProc");
  var drn := .Models.Frame.createObject("Drain");
  src.successor := s1;
  s1.successor  := drn;
end;"""
    ok, errors = validate_simtalk(code)
    assert ok is True, f"Unexpected errors: {errors}"


def test_multiple_errors_reported():
    bad = """method Init
  var s1 := .Models.Frame.createObject("SingleProc");
  ghost1.successor := ghost2;
"""
    ok, errors = validate_simtalk(bad)
    assert ok is False
    assert len(errors) >= 2   # ghost1, ghost2, and unbalanced method


# ── format_simtalk_errors_for_llm ──────────────────────────────────

def test_format_simtalk_errors_structure():
    errors = ["Undeclared variable 'ghost'", "Unbalanced method blocks"]
    msg = format_simtalk_errors_for_llm(errors)
    assert "ghost" in msg
    assert "Unbalanced" in msg
    assert "method Init" in msg   # instructions mention method Init


def test_format_simtalk_errors_empty():
    msg = format_simtalk_errors_for_llm([])
    assert isinstance(msg, str)
    assert len(msg) > 0


# ═══════════════════════════════════════════════════════════════════
# CODER SKILL TESTS
# ═══════════════════════════════════════════════════════════════════

PLAN = {
    "meta": {"topology": "linear"},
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


def _make_coder(simtalk: str) -> CoderSkill:
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = simtalk
    return CoderSkill(context={}, llm=mock_llm)


def test_coder_returns_string():
    skill = _make_coder(VALID_SIMTALK)
    result = skill.run(PLAN)
    assert isinstance(result, str)


def test_coder_output_contains_method_init():
    skill = _make_coder(VALID_SIMTALK)
    result = skill.run(PLAN)
    assert "method Init" in result


def test_coder_output_contains_end():
    skill = _make_coder(VALID_SIMTALK)
    result = skill.run(PLAN)
    assert "end;" in result


def test_coder_strips_simtalk_fence():
    fenced = f"```simtalk\n{VALID_SIMTALK}\n```"
    skill = _make_coder(fenced)
    result = skill.run(PLAN)
    assert "```" not in result


def test_coder_strips_pascal_fence():
    fenced = f"```pascal\n{VALID_SIMTALK}\n```"
    skill = _make_coder(fenced)
    result = skill.run(PLAN)
    assert "```" not in result


def test_coder_strips_plain_fence():
    fenced = f"```\n{VALID_SIMTALK}\n```"
    skill = _make_coder(fenced)
    result = skill.run(PLAN)
    assert "```" not in result


def test_coder_llm_called_once_on_success():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = VALID_SIMTALK
    skill = CoderSkill(context={}, llm=mock_llm)
    skill.run(PLAN)
    assert mock_llm.invoke.call_count == 1


def test_coder_retries_on_invalid_simtalk():
    """First call returns invalid code; second returns valid."""
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [
        MagicMock(content="this is not simtalk"),
        MagicMock(content=VALID_SIMTALK),
    ]
    skill = CoderSkill(context={}, llm=mock_llm)
    result = skill.run(PLAN, max_retries=2)
    assert "method Init" in result
    assert mock_llm.invoke.call_count == 2


def test_coder_raises_after_max_retries():
    skill = _make_coder("not simtalk at all")
    with pytest.raises(RuntimeError, match="failed to produce valid SimTalk"):
        skill.run(PLAN, max_retries=0)


def test_coder_error_appended_on_retry():
    """Second prompt should contain error context."""
    mock_llm = MagicMock()
    mock_llm.invoke.side_effect = [
        MagicMock(content=""),           # empty — will fail
        MagicMock(content=VALID_SIMTALK),
    ]
    skill = CoderSkill(context={}, llm=mock_llm)
    skill.run(PLAN, max_retries=2)
    second_prompt = mock_llm.invoke.call_args_list[1][0][0]
    assert "issues" in second_prompt or "errors" in second_prompt.lower()


def test_coder_prompt_contains_plan_json():
    mock_llm = MagicMock()
    mock_llm.invoke.return_value.content = VALID_SIMTALK
    skill = CoderSkill(context={}, llm=mock_llm)
    skill.run(PLAN)
    called_prompt = mock_llm.invoke.call_args[0][0]
    assert "Station_1" in called_prompt
    assert "SingleProc" in called_prompt
