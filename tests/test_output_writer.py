"""
tests/test_output_writer.py
────────────────────────────
Unit tests for utils/output_writer.py
Uses tmp_path + monkeypatch to avoid touching the real outputs/ directory.
"""

import json
import pytest
from pathlib import Path
from utils.output_writer import save_plan, save_simtalk, list_outputs

# ── Fixtures ───────────────────────────────────────────────────────────────────

SAMPLE_PLAN = {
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

SAMPLE_CODE = """method Init
  var src := .Models.Frame.createObject("Source");
  src.name := "Source";
  var s1  := .Models.Frame.createObject("SingleProc");
  s1.name := "Station_1";
  var drn := .Models.Frame.createObject("Drain");
  drn.name := "Drain";
  src.successor := s1;
  s1.successor  := drn;
end;"""


# ── save_plan tests ────────────────────────────────────────────────────────────

def test_save_plan_creates_file(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    path = save_plan(SAMPLE_PLAN)
    assert path.exists()


def test_save_plan_is_valid_json(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    path = save_plan(SAMPLE_PLAN)
    data = json.loads(path.read_text())
    assert "stations" in data


def test_save_plan_preserves_all_keys(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    path = save_plan(SAMPLE_PLAN)
    data = json.loads(path.read_text())
    assert data["stations"] == SAMPLE_PLAN["stations"]
    assert data["buffers"]  == SAMPLE_PLAN["buffers"]


def test_save_plan_filename_ends_with_plan_json(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    path = save_plan(SAMPLE_PLAN)
    assert path.name.endswith("_plan.json")


def test_save_plan_creates_dir_if_missing(tmp_path, monkeypatch):
    import utils.output_writer as ow
    target = tmp_path / "new_dir" / "json"
    monkeypatch.setattr(ow, "JSON_DIR", target)
    save_plan(SAMPLE_PLAN)
    assert target.exists()


def test_save_plan_returns_path(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR", tmp_path / "json")
    result = save_plan(SAMPLE_PLAN)
    assert isinstance(result, Path)


# ── save_simtalk tests ─────────────────────────────────────────────────────────

def test_save_simtalk_creates_file(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(SAMPLE_CODE, prompt="Test prompt")
    assert path.exists()


def test_save_simtalk_contains_code(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(SAMPLE_CODE)
    content = path.read_text()
    assert "method Init" in content


def test_save_simtalk_has_metadata_header(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(SAMPLE_CODE, prompt="3 station line")
    content = path.read_text()
    assert "AI Harness V1" in content
    assert "Generated" in content
    assert "gemini-2.5-flash" in content


def test_save_simtalk_prompt_in_header(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(SAMPLE_CODE, prompt="MY_UNIQUE_PROMPT")
    assert "MY_UNIQUE_PROMPT" in path.read_text()


def test_save_simtalk_filename_ends_with_simtalk(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    path = save_simtalk(SAMPLE_CODE)
    assert path.name.endswith("_output.simtalk")


def test_save_simtalk_creates_dir_if_missing(tmp_path, monkeypatch):
    import utils.output_writer as ow
    target = tmp_path / "new_dir" / "simtalk"
    monkeypatch.setattr(ow, "SIMTALK_DIR", target)
    save_simtalk(SAMPLE_CODE)
    assert target.exists()


def test_save_simtalk_returns_path(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    result = save_simtalk(SAMPLE_CODE)
    assert isinstance(result, Path)


# ── list_outputs tests ─────────────────────────────────────────────────────────

def test_list_outputs_returns_dict(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR",    tmp_path / "json")
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    result = list_outputs()
    assert "json_plans"      in result
    assert "simtalk_outputs" in result


def test_list_outputs_empty_when_no_files(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR",    tmp_path / "json")
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    result = list_outputs()
    assert result["json_plans"]      == []
    assert result["simtalk_outputs"] == []


def test_list_outputs_finds_saved_files(tmp_path, monkeypatch):
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR",    tmp_path / "json")
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    save_plan(SAMPLE_PLAN)
    save_simtalk(SAMPLE_CODE)
    result = list_outputs()
    assert len(result["json_plans"])      == 1
    assert len(result["simtalk_outputs"]) == 1


def test_list_outputs_multiple_files(tmp_path, monkeypatch):
    import time
    import utils.output_writer as ow
    monkeypatch.setattr(ow, "JSON_DIR",    tmp_path / "json")
    monkeypatch.setattr(ow, "SIMTALK_DIR", tmp_path / "simtalk")
    save_plan(SAMPLE_PLAN)
    time.sleep(1)   # ensure different timestamps so filenames differ
    save_plan(SAMPLE_PLAN)
    result = list_outputs()
    assert len(result["json_plans"]) == 2
