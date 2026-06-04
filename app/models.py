"""
app/models.py — Pydantic Request & Response Models
────────────────────────────────────────────────────
All API request/response schemas for the AI Harness V1 pipeline.
Used by app/routes/generate.py.
"""

from pydantic import BaseModel, Field
from typing import Optional


# ── Request Models ─────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=5,
        description="Natural language factory description",
        examples=["Create a 5-station assembly line with buffers between stations"],
    )
    save_outputs: bool = Field(
        True,
        description="Persist generated JSON and SimTalk to outputs/ directory",
    )


class BuildRequest(BaseModel):
    prompt: str = Field(
        ...,
        min_length=5,
        description="Natural language factory description",
    )


class CodeRequest(BaseModel):
    plan: dict = Field(
        ...,
        description="Validated simulation plan dict (output of /build endpoint)",
    )


# ── Response Models ────────────────────────────────────────────────────────────

class ParsedIntentResponse(BaseModel):
    raw_prompt: str
    num_stations: Optional[int] = None
    topology: str = "linear"
    has_buffers: bool = False
    has_agvs: bool = False
    has_qc: bool = False
    has_parallel_proc: bool = False
    cycle_time: Optional[int] = None
    buffer_capacity: Optional[int] = None
    inter_arrival_time: Optional[int] = None


class BuildResponse(BaseModel):
    plan: dict
    metadata: dict


class CodeResponse(BaseModel):
    simtalk: str
    metadata: dict


class GenerateResponse(BaseModel):
    simtalk: str
    plan: dict
    metadata: dict


class OutputsResponse(BaseModel):
    json_plans: list[str]
    simtalk_outputs: list[str]


class ErrorResponse(BaseModel):
    error: str
    detail: str


# ── Copilot (Orchestrator) Models ──────────────────────────────────────────────

class CopilotRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=5,
        description="Natural language query — can be BUILD or OPTIMIZE intent.",
        examples=[
            "Optimize throughput of Station_3",
            "Build a 3-station linear assembly line with buffers",
        ],
    )


class CopilotResponse(BaseModel):
    simtalk_code: str = Field(description="Generated SimTalk code (full model for BUILD, patch for OPTIMIZE)")
