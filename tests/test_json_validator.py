"""
tests/test_json_validator.py
─────────────────────────────
Unit tests for utils/json_validator.py
"""

import pytest
from utils.json_validator import (
    validate_plan,
    validate_plan_or_raise,
    format_errors_for_llm,
)

# ── Fixtures ───────────────────────────────────────────────────────────────────

VALID_PLAN = {
    "meta": {"description": "Test plan", "topology": "linear"},
    "stations": [
        {"name": "Source",    "type": "Source",     "inter_arrival_time": 30},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 30},
        {"name": "Station_2", "type": "SingleProc", "cycle_time": 30},
        {"name": "Drain",     "type": "Drain"},
    ],
    "buffers": [
        {"name": "Buffer_Station_1_Station_2", "capacity": 10, "strategy": "FIFO"}
    ],
    "connections": [
        {"from": "Source",    "to": "Station_1"},
        {"from": "Station_1", "to": "Buffer_Station_1_Station_2"},
        {"from": "Buffer_Station_1_Station_2", "to": "Station_2"},
        {"from": "Station_2", "to": "Drain"},
    ],
}


# ── Valid plans ────────────────────────────────────────────────────────────────

def test_valid_plan_passes():
    ok, errors = validate_plan(VALID_PLAN)
    assert ok is True, f"Expected valid, got errors: {errors}"
    assert errors == []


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
    assert ok is True, f"Expected valid, got errors: {errors}"


def test_empty_connections_valid():
    plan = {**VALID_PLAN, "connections": []}
    ok, _ = validate_plan(plan)
    assert ok is True


def test_empty_buffers_valid():
    plan = {**VALID_PLAN, "buffers": []}
    ok, _ = validate_plan(plan)
    assert ok is True


def test_plan_without_meta_valid():
    plan = {
        "stations": [{"name": "Source", "type": "Source"}],
        "buffers": [],
        "connections": [],
    }
    ok, _ = validate_plan(plan)
    assert ok is True


# ── Invalid plans ──────────────────────────────────────────────────────────────

def test_missing_stations_key_fails():
    bad = {"buffers": [], "connections": []}
    ok, errors = validate_plan(bad)
    assert ok is False
    assert any("stations" in e for e in errors)


def test_missing_buffers_key_fails():
    bad = {"stations": [{"name": "S1", "type": "SingleProc"}], "connections": []}
    ok, errors = validate_plan(bad)
    assert ok is False


def test_missing_connections_key_fails():
    bad = {"stations": [{"name": "S1", "type": "SingleProc"}], "buffers": []}
    ok, errors = validate_plan(bad)
    assert ok is False


def test_empty_stations_array_fails():
    plan = {"stations": [], "buffers": [], "connections": []}
    ok, errors = validate_plan(plan)
    assert ok is False


def test_invalid_station_type_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "Workstation"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False
    assert any("Workstation" in e or "type" in e for e in errors)


def test_station_name_with_space_rejected():
    plan = {
        "stations": [{"name": "my station 1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_station_name_starting_with_digit_rejected():
    plan = {
        "stations": [{"name": "1_Station", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_buffer_missing_capacity_fails():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [{"name": "Buf1"}],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False
    assert any("capacity" in e for e in errors)


def test_connection_missing_to_fails():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [{"from": "S1"}],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_additional_root_property_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
        "unknown_key": "bad",
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_additional_station_property_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc", "bad_field": True}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_negative_cycle_time_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc", "cycle_time": -5}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_failure_rate_above_1_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc", "failure_rate": 1.5}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


def test_invalid_buffer_strategy_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [{"name": "Buf1", "capacity": 10, "strategy": "PRIORITY"}],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert ok is False


# ── validate_plan_or_raise ─────────────────────────────────────────────────────

def test_or_raise_returns_plan_when_valid():
    result = validate_plan_or_raise(VALID_PLAN)
    assert result == VALID_PLAN


def test_or_raise_raises_on_invalid():
    with pytest.raises(ValueError, match="schema validation"):
        validate_plan_or_raise({"buffers": [], "connections": []})


def test_or_raise_error_contains_field_path():
    with pytest.raises(ValueError) as exc_info:
        validate_plan_or_raise({"buffers": [], "connections": []})
    assert "stations" in str(exc_info.value)


# ── format_errors_for_llm ──────────────────────────────────────────────────────

def test_format_errors_for_llm_structure():
    errors = ["[root]: 'stations' is a required property", "[stations]: minimum 1"]
    msg = format_errors_for_llm(errors)
    assert "violations" in msg
    assert "stations" in msg
    assert "- [root]" in msg or "- [stations]" in msg


def test_format_errors_for_llm_empty_list():
    msg = format_errors_for_llm([])
    assert isinstance(msg, str)
    assert len(msg) > 0
