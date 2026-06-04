"""
tests/test_parser.py
─────────────────────
Unit tests for utils/parser.py — ParsedIntent extraction.
"""

import pytest
from utils.parser import parse_intent, ParsedIntent


# ── Parametrized happy-path cases ─────────────────────────────────────────────

CASES = [
    (
        "Create 3 stations in a line",
        {"num_stations": 3, "topology": "linear", "has_buffers": False, "has_agvs": False},
    ),
    (
        "Build 5 station assembly line with buffers between each station",
        {"num_stations": 5, "has_buffers": True, "topology": "linear"},
    ),
    (
        "Set up parallel production with two lines and AGV transport",
        {"topology": "parallel", "has_agvs": True, "has_parallel_proc": True},
    ),
    (
        "Create a branching line with QC inspection and 4 stations",
        {"num_stations": 4, "topology": "branching", "has_qc": True},
    ),
    (
        "5 stations, cycle time 45, buffer capacity 20",
        {"num_stations": 5, "cycle_time": 45, "buffer_capacity": 20},
    ),
    (
        "3 station line with AGV automated guided vehicle",
        {"num_stations": 3, "has_agvs": True},
    ),
    (
        "merge two upstream lines into one output drain",
        {"topology": "merge"},
    ),
    (
        "10 stations inter-arrival time 15 seconds",
        {"num_stations": 10, "inter_arrival_time": 15},
    ),
]


@pytest.mark.parametrize("prompt,expected", CASES)
def test_parse_intent_parametrized(prompt, expected):
    intent = parse_intent(prompt)
    for key, value in expected.items():
        actual = getattr(intent, key)
        assert actual == value, (
            f"Prompt: '{prompt}'\n"
            f"  Field '{key}': expected {value!r}, got {actual!r}"
        )


# ── Type and default checks ────────────────────────────────────────────────────

def test_returns_dataclass():
    intent = parse_intent("Create a factory")
    assert isinstance(intent, ParsedIntent)


def test_raw_prompt_preserved():
    prompt = "Create 3 stations with buffers"
    intent = parse_intent(prompt)
    assert intent.raw_prompt == prompt


def test_default_topology_is_linear():
    intent = parse_intent("Create 3 stations")
    assert intent.topology == "linear"


def test_missing_station_count_returns_none():
    intent = parse_intent("Build a factory production line")
    assert intent.num_stations is None


def test_no_buffers_by_default():
    intent = parse_intent("Create 3 stations in a line")
    assert intent.has_buffers is False


def test_no_agvs_by_default():
    intent = parse_intent("Create 3 stations in a line")
    assert intent.has_agvs is False


def test_no_qc_by_default():
    intent = parse_intent("Create 3 stations in a line")
    assert intent.has_qc is False


def test_special_constraints_default_empty():
    intent = parse_intent("3 stations")
    assert intent.special_constraints == []


# ── Edge cases ─────────────────────────────────────────────────────────────────

def test_station_count_zero_not_extracted():
    # "0 stations" should technically parse as 0 — regex extracts digits
    intent = parse_intent("0 stations in a line")
    assert intent.num_stations == 0


def test_large_station_count():
    intent = parse_intent("Create 50 stations")
    assert intent.num_stations == 50


def test_qc_keyword_variants():
    for prompt in ["quality check station", "QC station after station 2", "inspection point"]:
        intent = parse_intent(prompt)
        assert intent.has_qc is True, f"Expected has_qc=True for: '{prompt}'"


def test_buffer_keyword_case_insensitive():
    intent = parse_intent("Add BUFFER between stations")
    assert intent.has_buffers is True
