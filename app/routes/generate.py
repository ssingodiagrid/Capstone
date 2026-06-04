"""
app/routes/generate.py — Pipeline API Routes (Phase 6 — Fully Wired)
──────────────────────────────────────────────────────────────────────
All endpoints now call the real pipeline service.

Endpoints:
  POST /api/v1/parse     — NL → ParsedIntent (debug)
  POST /api/v1/build     — NL → JSON plan
  POST /api/v1/code      — JSON plan → SimTalk
  POST /api/v1/generate  — Full pipeline: NL → SimTalk
  GET  /api/v1/outputs   — List persisted output files
"""

from fastapi import APIRouter, HTTPException
from app.models import (
    GenerateRequest, GenerateResponse,
    BuildRequest,    BuildResponse,
    CodeRequest,     CodeResponse,
    ParsedIntentResponse,
    OutputsResponse,
    CopilotRequest,  CopilotResponse,
)
from app.services.pipeline_service import (
    run_parser,
    run_builder,
    run_coder,
    run_full_pipeline,
)
from graphs.orchestrator import run as run_orchestrator
from utils.output_writer import list_outputs

router = APIRouter()


# ── Debug: Parse intent ────────────────────────────────────────────────────────

@router.post(
    "/parse",
    response_model=ParsedIntentResponse,
    tags=["Pipeline"],
    summary="Extract intent from natural language (debug)",
)
def parse_endpoint(request: BuildRequest):
    """
    Parse a natural language prompt and return the extracted intent.
    Useful for debugging what the Builder Skill will receive.
    """
    try:
        intent = run_parser(request.prompt)
        return ParsedIntentResponse(**intent.__dict__)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Stage 1: Build ─────────────────────────────────────────────────────────────

@router.post(
    "/build",
    response_model=BuildResponse,
    tags=["Pipeline"],
    summary="Run Builder Skill: NL → JSON plan",
)
def build_endpoint(request: BuildRequest):
    """
    Convert a natural language description into a validated simulation plan JSON.
    Runs only the Builder Skill (no SimTalk generation).
    """
    try:
        plan = run_builder(request.prompt)
        return BuildResponse(
            plan=plan,
            metadata={
                "stage":          "builder",
                "schema_version": "1.0",
                "prompt":         request.prompt,
            },
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")


# ── Stage 2: Code ──────────────────────────────────────────────────────────────

@router.post(
    "/code",
    response_model=CodeResponse,
    tags=["Pipeline"],
    summary="Run Coder Skill: JSON plan → SimTalk",
)
def code_endpoint(request: CodeRequest):
    """
    Convert a validated simulation plan JSON into SimTalk code.
    Runs only the Coder Skill (plan must already be valid).
    """
    try:
        simtalk = run_coder(request.plan)
        return CodeResponse(
            simtalk=simtalk,
            metadata={"stage": "coder"},
        )
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")


# ── Full Pipeline ──────────────────────────────────────────────────────────────

@router.post(
    "/generate",
    response_model=GenerateResponse,
    tags=["Pipeline"],
    summary="Full pipeline: NL → SimTalk (main endpoint)",
)
def generate_endpoint(request: GenerateRequest):
    """
    Run the complete AI Harness pipeline end-to-end.

    Stages: Parser → Builder Skill → JSON Validation → Coder Skill → SimTalk Validation → (Output Writer)

    Returns the generated SimTalk code and the intermediate JSON plan.
    """
    try:
        result = run_full_pipeline(
            prompt=request.prompt,
            save_outputs=request.save_outputs,
        )
        return GenerateResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")


# ── Outputs ────────────────────────────────────────────────────────────────────

@router.get(
    "/outputs",
    response_model=OutputsResponse,
    tags=["Pipeline"],
    summary="List all persisted output files",
)
def outputs_endpoint():
    """
    Returns paths to all generated JSON plans and SimTalk files saved to disk.
    Files are stored in outputs/generated_json/ and outputs/generated_simtalk/.
    """
    return list_outputs()


# ── AI Copilot (Orchestrator) ──────────────────────────────────────────────────

@router.post(
    "/copilot",
    response_model=CopilotResponse,
    tags=["Copilot"],
    summary="AI Copilot: any natural language → BUILD or OPTIMIZE",
)
def copilot_endpoint(request: CopilotRequest):
    """
    The main AI Copilot endpoint.

    Accepts any natural language query and automatically:
    - Detects intent (BUILD or OPTIMIZE)
    - Routes to the correct LangGraph pipeline
    - Returns the result in a unified response

    **BUILD example input:**
    ```json
    { "query": "Build a 3-station linear assembly line with buffers" }
    ```

    **OPTIMIZE example input:**
    ```json
    { "query": "Optimize throughput of Station_3" }
    ```
    """
    try:
        state = run_orchestrator(request.query)

        intent = state.get("intent", "UNKNOWN")

        if intent in ("BUILD", "MODIFY"):
            simtalk = state.get("simtalk_code", "")
        else:  # OPTIMIZE — return the winning patch
            best = state.get("best_candidate", {})
            simtalk = best.get("simtalk_patch", "")

        if not simtalk:
            raise HTTPException(status_code=500, detail="No SimTalk code was generated.")

        return CopilotResponse(simtalk_code=simtalk)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
