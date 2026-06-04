"""
tests/test_schema.py
──────────────────────
Unit tests for schemas/simulation_schema.json itself.
Verifies the schema file is well-formed and enforces expected constraints.
"""

import json
import pytest
from pathlib import Path
from utils.json_validator import validate_plan

SCHEMA_PATH = Path("schemas/simulation_schema.json")


# ── Schema file integrity ──────────────────────────────────────────────────────

def test_schema_file_exists():
    assert SCHEMA_PATH.exists(), f"Schema not found at {SCHEMA_PATH}"


def test_schema_is_valid_json():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    assert isinstance(schema, dict)


def test_schema_has_required_fields():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    assert "$schema" in schema
    assert "title"   in schema
    assert "version" in schema
    assert "type"    in schema


def test_schema_draft_07():
    with open(SCHEMA_PATH) as f:
        schema = json.load(f)
    assert "draft-07" in schema["$schema"]


# ── Valid example plans ────────────────────────────────────────────────────────

def test_minimal_3_station_plan_valid():
    plan = {
        "stations": [
            {"name": "Source",    "type": "Source",     "inter_arrival_time": 30},
            {"name": "Station_1", "type": "SingleProc", "cycle_time": 30},
            {"name": "Station_2", "type": "SingleProc", "cycle_time": 30},
            {"name": "Station_3", "type": "SingleProc", "cycle_time": 30},
            {"name": "Drain",     "type": "Drain"},
        ],
        "buffers": [],
        "connections": [
            {"from": "Source",    "to": "Station_1"},
            {"from": "Station_1", "to": "Station_2"},
            {"from": "Station_2", "to": "Station_3"},
            {"from": "Station_3", "to": "Drain"},
        ],
    }
    ok, errors = validate_plan(plan)
    assert ok, f"Valid 3-station plan rejected: {errors}"


def test_plan_with_buffers_valid():
    plan = {
        "meta": {"topology": "linear"},
        "stations": [
            {"name": "Source",    "type": "Source"},
            {"name": "Station_1", "type": "SingleProc", "cycle_time": 30},
            {"name": "Station_2", "type": "SingleProc", "cycle_time": 45},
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
    ok, errors = validate_plan(plan)
    assert ok, f"Valid buffered plan rejected: {errors}"


def test_all_station_types_accepted():
    valid_types = ["SingleProc", "ParallelProc", "Buffer", "Source", "Drain", "AGV", "Fork", "Merge"]
    for t in valid_types:
        plan = {
            "stations": [{"name": "TestNode", "type": t}],
            "buffers": [],
            "connections": [],
        }
        ok, errors = validate_plan(plan)
        assert ok, f"Type '{t}' should be valid but got errors: {errors}"


def test_all_buffer_strategies_accepted():
    for strategy in ["FIFO", "LIFO", "RANDOM"]:
        plan = {
            "stations": [{"name": "S1", "type": "SingleProc"}],
            "buffers": [{"name": "Buf1", "capacity": 10, "strategy": strategy}],
            "connections": [],
        }
        ok, errors = validate_plan(plan)
        assert ok, f"Strategy '{strategy}' should be valid but got: {errors}"


def test_all_connection_types_accepted():
    for conn_type in ["CONNECTED_TO", "AGV_ROUTE", "BRANCH", "MERGE"]:
        plan = {
            "stations": [
                {"name": "S1", "type": "SingleProc"},
                {"name": "S2", "type": "SingleProc"},
            ],
            "buffers": [],
            "connections": [{"from": "S1", "to": "S2", "type": conn_type}],
        }
        ok, errors = validate_plan(plan)
        assert ok, f"Connection type '{conn_type}' should be valid but got: {errors}"


def test_all_meta_topology_values_accepted():
    for topology in ["linear", "parallel", "branching", "merge"]:
        plan = {
            "meta": {"topology": topology},
            "stations": [{"name": "S1", "type": "SingleProc"}],
            "buffers": [],
            "connections": [],
        }
        ok, errors = validate_plan(plan)
        assert ok, f"Topology '{topology}' should be valid but got: {errors}"


# ── Constraint enforcement ─────────────────────────────────────────────────────

def test_unknown_station_type_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "Workstation"}],
        "buffers": [],
        "connections": [],
    }
    ok, errors = validate_plan(plan)
    assert not ok


def test_name_pattern_enforced_no_spaces():
    plan = {
        "stations": [{"name": "my station", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
    }
    ok, _ = validate_plan(plan)
    assert not ok


def test_name_pattern_enforced_no_leading_digit():
    plan = {
        "stations": [{"name": "1_Station", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
    }
    ok, _ = validate_plan(plan)
    assert not ok


def test_buffer_capacity_must_be_positive():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [{"name": "Buf1", "capacity": 0}],
        "connections": [],
    }
    ok, _ = validate_plan(plan)
    assert not ok


def test_additional_properties_at_root_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc"}],
        "buffers": [],
        "connections": [],
        "extra_key": "value",
    }
    ok, _ = validate_plan(plan)
    assert not ok


def test_additional_properties_in_station_rejected():
    plan = {
        "stations": [{"name": "S1", "type": "SingleProc", "invented_field": True}],
        "buffers": [],
        "connections": [],
    }
    ok, _ = validate_plan(plan)
    assert not ok
