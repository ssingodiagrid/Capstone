"""
tests/test_integration.py
──────────────────────────
End-to-end integration tests — calls the REAL Gemini LLM.

These tests are marked with @pytest.mark.integration so they are
excluded from the fast CI run.

Run ONLY integration tests:
    pytest tests/test_integration.py -m integration -v

Run WITHOUT integration tests (CI):
    pytest tests/ -m "not integration" -v

Prerequisites:
    - GEMINI_API_KEY set in .env
    - Internet access to reach Gemini API
"""

import pytest
from app.services.pipeline_service import run_full_pipeline
from utils.json_validator import validate_plan
from utils.simtalk_validator import validate_simtalk

pytestmark = pytest.mark.integration


# ── Shared assertion helper ────────────────────────────────────────────────────

def _assert_result(result: dict, min_proc_stations: int = 1, has_buffers: bool = False):
    """Common assertions for all integration tests."""
    plan    = result["plan"]
    simtalk = result["simtalk"]

    # Plan must pass schema validation
    ok, errors = validate_plan(plan)
    assert ok, f"Plan failed schema validation: {errors}"

    # SimTalk must pass structural validation
    ok, errors = validate_simtalk(simtalk)
    assert ok, f"SimTalk failed validation: {errors}"

    # Must have exactly Source and Drain
    types = [s["type"] for s in plan["stations"]]
    assert "Source" in types, "Missing Source node"
    assert "Drain"  in types, "Missing Drain node"

    # Processing stations (excluding Source/Drain)
    proc = [s for s in plan["stations"] if s["type"] not in ("Source", "Drain")]
    assert len(proc) >= min_proc_stations, (
        f"Expected ≥{min_proc_stations} processing stations, got {len(proc)}"
    )

    # Buffer check
    if has_buffers:
        assert len(plan["buffers"]) > 0, "Expected buffers but got none"

    # SimTalk structure
    assert "method Init" in simtalk
    assert "end;"        in simtalk
    assert "createObject" in simtalk

    # All connections reference valid node names
    all_names = (
        {s["name"] for s in plan["stations"]} |
        {b["name"] for b in plan["buffers"]}
    )
    for conn in plan["connections"]:
        assert conn["from"] in all_names, f"Unknown connection from: {conn['from']}"
        assert conn["to"]   in all_names, f"Unknown connection to: {conn['to']}"


# ── Integration Test Cases ─────────────────────────────────────────────────────

def test_t1_three_station_linear_line():
    """T1: Simple 3-station linear line — most basic valid prompt."""
    result = run_full_pipeline(
        "Create a 3-station linear assembly line",
        save_outputs=False,
    )
    _assert_result(result, min_proc_stations=3)


def test_t2_five_station_with_buffers():
    """T2: 5-station line — verify buffers are generated."""
    result = run_full_pipeline(
        "Create a 5-station assembly line with buffers between each station",
        save_outputs=False,
    )
    _assert_result(result, min_proc_stations=5, has_buffers=True)
    assert len(result["plan"]["buffers"]) >= 4


def test_t3_agv_transport():
    """T3: AGV transport — verify AGV appears in plan or SimTalk."""
    result = run_full_pipeline(
        "Create 3 stations with AGV transport between them",
        save_outputs=False,
    )
    _assert_result(result, min_proc_stations=3)
    station_types = [s["type"] for s in result["plan"]["stations"]]
    simtalk_has_agv = (
        "AGV" in result["simtalk"] or "TransportAgent" in result["simtalk"]
    )
    assert "AGV" in station_types or simtalk_has_agv, \
        "AGV should appear in stations or SimTalk"


def test_t4_parallel_topology():
    """T4: Parallel production — meta.topology should be 'parallel'."""
    result = run_full_pipeline(
        "Set up parallel production with two identical lines",
        save_outputs=False,
    )
    ok, errors = validate_plan(result["plan"])
    assert ok, f"Plan invalid: {errors}"
    topology = result["plan"].get("meta", {}).get("topology")
    assert topology == "parallel", f"Expected 'parallel', got '{topology}'"


def test_t5_qc_inspection_station():
    """T5: QC station — a QC-named station must appear in the plan."""
    result = run_full_pipeline(
        "Create a 4-station line with QC inspection after station 2",
        save_outputs=False,
    )
    _assert_result(result, min_proc_stations=4)
    names = [s["name"].lower() for s in result["plan"]["stations"]]
    has_qc = any("qc" in n or "inspection" in n or "quality" in n for n in names)
    assert has_qc, f"No QC station found. Station names: {names}"


def test_t6_connections_reference_valid_names():
    """T6: All connection from/to names must be valid node names."""
    result = run_full_pipeline(
        "Create 4 stations with buffers between each station",
        save_outputs=False,
    )
    plan = result["plan"]
    all_names = (
        {s["name"] for s in plan["stations"]} |
        {b["name"] for b in plan["buffers"]}
    )
    for conn in plan["connections"]:
        assert conn["from"] in all_names, f"Unknown from: {conn['from']}"
        assert conn["to"]   in all_names, f"Unknown to: {conn['to']}"


def test_t7_save_outputs_creates_files():
    """T7: With save_outputs=True, files should appear in outputs/."""
    import os
    from pathlib import Path

    json_dir    = Path(os.getenv("OUTPUT_JSON_DIR",    "outputs/generated_json"))
    simtalk_dir = Path(os.getenv("OUTPUT_SIMTALK_DIR", "outputs/generated_simtalk"))

    before_json    = set(json_dir.glob("*.json"))    if json_dir.exists()    else set()
    before_simtalk = set(simtalk_dir.glob("*.simtalk")) if simtalk_dir.exists() else set()

    run_full_pipeline("Create a 2-station line", save_outputs=True)

    after_json    = set(json_dir.glob("*.json"))
    after_simtalk = set(simtalk_dir.glob("*.simtalk"))

    assert len(after_json)    > len(before_json),    "No JSON file was saved"
    assert len(after_simtalk) > len(before_simtalk), "No SimTalk file was saved"
