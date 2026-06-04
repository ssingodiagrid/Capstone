"""
tests/test_api.py
──────────────────
Integration tests for FastAPI endpoints using TestClient.
All pipeline calls are mocked — no real LLM calls in this suite.
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from app.main import app

client = TestClient(app)

# ── Shared mock data ───────────────────────────────────────────────────────────

MOCK_PLAN = {
    "meta": {"topology": "linear", "prompt": "3 stations"},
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

MOCK_SIMTALK = """method Init
  var src := .Models.Frame.createObject("Source");
  src.name := "Source";
  src.interArrivalTime := 30;

  var s1  := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";
  s1.cycleTime := 30;

  var drn := .Models.Frame.createObject("Drain");
  drn.name := "Drain";

  src.successor := s1;
  s1.successor  := drn;
end;"""


# ── Health endpoint ────────────────────────────────────────────────────────────

def test_health_returns_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_health_returns_version():
    r = client.get("/health")
    assert "version" in r.json()


# ── /parse endpoint ────────────────────────────────────────────────────────────

def test_parse_extracts_station_count():
    r = client.post("/api/v1/parse", json={"prompt": "Create 5 stations with buffers"})
    assert r.status_code == 200
    data = r.json()
    assert data["num_stations"] == 5


def test_parse_extracts_buffers_flag():
    r = client.post("/api/v1/parse", json={"prompt": "5 stations with buffers"})
    assert r.json()["has_buffers"] is True


def test_parse_extracts_agv_flag():
    r = client.post("/api/v1/parse", json={"prompt": "3 stations with AGV transport"})
    assert r.json()["has_agvs"] is True


def test_parse_extracts_parallel_topology():
    r = client.post("/api/v1/parse", json={"prompt": "parallel production with two lines"})
    assert r.json()["topology"] == "parallel"


def test_parse_short_prompt_rejected():
    r = client.post("/api/v1/parse", json={"prompt": "hi"})
    assert r.status_code == 422


def test_parse_missing_prompt_rejected():
    r = client.post("/api/v1/parse", json={})
    assert r.status_code == 422


# ── /build endpoint ────────────────────────────────────────────────────────────

@patch("app.routes.generate.run_builder", return_value=MOCK_PLAN)
def test_build_returns_plan(mock_build):
    r = client.post("/api/v1/build", json={"prompt": "Create 3 stations"})
    assert r.status_code == 200
    body = r.json()
    assert "plan" in body
    assert "metadata" in body


@patch("app.routes.generate.run_builder", return_value=MOCK_PLAN)
def test_build_plan_has_stations(mock_build):
    r = client.post("/api/v1/build", json={"prompt": "Create 3 stations"})
    assert len(r.json()["plan"]["stations"]) > 0


@patch("app.routes.generate.run_builder", side_effect=RuntimeError("LLM failed"))
def test_build_runtime_error_returns_500(mock_build):
    r = client.post("/api/v1/build", json={"prompt": "Create 3 stations"})
    assert r.status_code == 500


def test_build_short_prompt_rejected():
    r = client.post("/api/v1/build", json={"prompt": "go"})
    assert r.status_code == 422


# ── /code endpoint ─────────────────────────────────────────────────────────────

@patch("app.routes.generate.run_coder", return_value=MOCK_SIMTALK)
def test_code_returns_simtalk(mock_code):
    r = client.post("/api/v1/code", json={"plan": MOCK_PLAN})
    assert r.status_code == 200
    assert "simtalk" in r.json()


@patch("app.routes.generate.run_coder", return_value=MOCK_SIMTALK)
def test_code_simtalk_contains_method_init(mock_code):
    r = client.post("/api/v1/code", json={"plan": MOCK_PLAN})
    assert "method Init" in r.json()["simtalk"]


@patch("app.routes.generate.run_coder", side_effect=RuntimeError("Coder failed"))
def test_code_runtime_error_returns_500(mock_code):
    r = client.post("/api/v1/code", json={"plan": MOCK_PLAN})
    assert r.status_code == 500


def test_code_missing_plan_rejected():
    r = client.post("/api/v1/code", json={})
    assert r.status_code == 422


# ── /generate endpoint ─────────────────────────────────────────────────────────

@patch("app.routes.generate.run_full_pipeline", return_value={"plan": MOCK_PLAN, "simtalk": MOCK_SIMTALK, "metadata": {"prompt": "test", "schema_version": "1.0", "saved": True}})
def test_generate_returns_full_response(mock_pipeline):
    r = client.post("/api/v1/generate", json={
        "prompt": "Create 3 stations",
        "save_outputs": True,
    })
    assert r.status_code == 200
    body = r.json()
    assert "simtalk"  in body
    assert "plan"     in body
    assert "metadata" in body


@patch("app.routes.generate.run_full_pipeline", return_value={"plan": MOCK_PLAN, "simtalk": MOCK_SIMTALK, "metadata": {"prompt": "test", "schema_version": "1.0", "saved": False}})
def test_generate_simtalk_not_empty(mock_pipeline):
    r = client.post("/api/v1/generate", json={"prompt": "3 station line"})
    assert len(r.json()["simtalk"]) > 0


@patch("app.routes.generate.run_full_pipeline", return_value={"plan": MOCK_PLAN, "simtalk": MOCK_SIMTALK, "metadata": {"saved": False}})
def test_generate_save_outputs_false_no_file_write(mock_pipeline):
    """save_outputs=False should be passed through to pipeline."""
    r = client.post("/api/v1/generate", json={
        "prompt": "Create 3 stations",
        "save_outputs": False,
    })
    assert r.status_code == 200
    _, kwargs = mock_pipeline.call_args
    assert kwargs.get("save_outputs") is False or mock_pipeline.call_args[0][1] is False


@patch("app.routes.generate.run_full_pipeline", side_effect=RuntimeError("Builder died"))
def test_generate_builder_error_returns_500(mock_build):
    r = client.post("/api/v1/generate", json={"prompt": "Create 3 stations"})
    assert r.status_code == 500


def test_generate_short_prompt_rejected():
    r = client.post("/api/v1/generate", json={"prompt": "hi"})
    assert r.status_code == 422


# ── /outputs endpoint ──────────────────────────────────────────────────────────

def test_outputs_returns_dict():
    r = client.get("/api/v1/outputs")
    assert r.status_code == 200
    body = r.json()
    assert "json_plans"      in body
    assert "simtalk_outputs" in body


def test_outputs_returns_lists():
    r = client.get("/api/v1/outputs")
    body = r.json()
    assert isinstance(body["json_plans"],      list)
    assert isinstance(body["simtalk_outputs"], list)
