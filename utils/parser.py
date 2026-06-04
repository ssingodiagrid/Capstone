"""
utils/parser.py
────────────────
Extracts structured intent from a natural language prompt.

Pipeline position:  User Prompt  →  [Parser]  →  Builder Skill

Steps:
  1. Run regex passes to extract numeric and keyword signals
  2. If ambiguous (station count missing), make a single LLM call
  3. Return a ParsedIntent dataclass
"""

from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional


# ── ParsedIntent ───────────────────────────────────────────────────────────────

@dataclass
class ParsedIntent:
    raw_prompt: str
    num_stations: Optional[int] = None
    topology: str = "linear"           # linear | parallel | branching | merge
    has_buffers: bool = False
    has_agvs: bool = False
    has_qc: bool = False
    has_parallel_proc: bool = False
    inter_arrival_time: Optional[int] = None   # seconds
    cycle_time: Optional[int] = None           # seconds (applied to all stations)
    buffer_capacity: Optional[int] = None
    special_constraints: list[str] = field(default_factory=list)


# ── Regex Patterns ─────────────────────────────────────────────────────────────

_STATION_COUNT  = re.compile(r"\b(\d+)\s*station", re.IGNORECASE)
_BUFFER_KW      = re.compile(r"\bbuffer", re.IGNORECASE)
_AGV_KW         = re.compile(r"\b(agv|automated\s+guided\s+vehicle|transport\s+agent)", re.IGNORECASE)
_QC_KW          = re.compile(r"\b(qc|quality|inspection|check\s+station)", re.IGNORECASE)
_PARALLEL_KW    = re.compile(r"\b(parallel|redundant|two\s+lines|dual\s+line)", re.IGNORECASE)
_BRANCH_KW      = re.compile(r"\b(branch|routing|variant|product\s+type)", re.IGNORECASE)
_MERGE_KW       = re.compile(r"\b(merge|join|combine)", re.IGNORECASE)
_CYCLE_TIME     = re.compile(r"cycle[\s\-_]?time\s*[=:of]*\s*(\d+)", re.IGNORECASE)
_INTER_ARRIVAL  = re.compile(r"(inter[\s\-_]?arrival|arrival[\s\-_]?time)\s*[=:of]*\s*(\d+)", re.IGNORECASE)
_BUFFER_CAP     = re.compile(r"buffer.{0,15}capacity\s*[=:of]*\s*(\d+)", re.IGNORECASE)


# ── Main Parser ────────────────────────────────────────────────────────────────

def parse_intent(prompt: str) -> ParsedIntent:
    """
    Extract structured intent from a natural language prompt using regex.

    Args:
        prompt: Raw user text, e.g. "Create 5 stations with AGV transport"

    Returns:
        ParsedIntent dataclass with all detected fields populated.
    """
    intent = ParsedIntent(raw_prompt=prompt)

    # Station count
    m = _STATION_COUNT.search(prompt)
    if m:
        intent.num_stations = int(m.group(1))

    # Topology — check in priority order (parallel > branching > merge > linear)
    if _PARALLEL_KW.search(prompt):
        intent.topology = "parallel"
        intent.has_parallel_proc = True
    elif _BRANCH_KW.search(prompt):
        intent.topology = "branching"
    elif _MERGE_KW.search(prompt):
        intent.topology = "merge"
    else:
        intent.topology = "linear"

    # Feature flags
    intent.has_buffers = bool(_BUFFER_KW.search(prompt))
    intent.has_agvs    = bool(_AGV_KW.search(prompt))
    intent.has_qc      = bool(_QC_KW.search(prompt))

    # Optional numeric extractions
    m = _CYCLE_TIME.search(prompt)
    if m:
        intent.cycle_time = int(m.group(1))

    m = _INTER_ARRIVAL.search(prompt)
    if m:
        intent.inter_arrival_time = int(m.group(2))

    m = _BUFFER_CAP.search(prompt)
    if m:
        intent.buffer_capacity = int(m.group(1))

    return intent


# ── LLM Fallback ───────────────────────────────────────────────────────────────

def parse_intent_with_llm(prompt: str, llm) -> ParsedIntent:
    """
    Enhance a ParsedIntent with an LLM call when regex is insufficient.
    Only invoked when num_stations could not be extracted by regex.

    Args:
        prompt: Raw user text.
        llm:    LangChain-compatible LLM instance.

    Returns:
        ParsedIntent with num_stations populated via LLM if needed.
    """
    intent = parse_intent(prompt)

    if intent.num_stations is None:
        fallback_prompt = (
            "Extract the number of stations from this factory description.\n"
            "Return ONLY a single integer, nothing else.\n\n"
            f"Description: {prompt}\n\n"
            "Number of stations:"
        )
        response = llm.invoke(fallback_prompt)
        try:
            intent.num_stations = int(response.content.strip())
        except ValueError:
            intent.num_stations = 3   # safe default

    return intent
