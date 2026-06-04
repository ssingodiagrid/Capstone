"""
app/services/pipeline_service.py — Pipeline Orchestrator
──────────────────────────────────────────────────────────
Orchestrates: Parser → Builder → (JSON Validator) → Coder → (SimTalk Validator) → Output Writer

All skill instances are created fresh per-request (stateless).
LLM is imported once at module level and shared across requests.
"""

from __future__ import annotations
from utils.parser import parse_intent, ParsedIntent
from utils.yaml_loader import get_builder_context, get_coder_context
from utils.output_writer import save_plan, save_simtalk
from utils.kg_updater import update_knowledge_graph
from skills.builder_skill import BuilderSkill
from skills.coder_skill import CoderSkill
from llm.gemini import llm


# ── Individual stage runners ───────────────────────────────────────────────────

def run_parser(prompt: str) -> ParsedIntent:
    """
    Stage 1: Parse natural language into a structured ParsedIntent.

    Args:
        prompt: Raw user text.

    Returns:
        ParsedIntent dataclass.
    """
    return parse_intent(prompt)


def run_builder(prompt: str) -> dict:
    """
    Stage 2: Convert natural language into a validated JSON simulation plan.

    Args:
        prompt: Raw user text.

    Returns:
        Validated simulation plan dict.

    Raises:
        RuntimeError: If Builder fails after all retries.
    """
    intent  = parse_intent(prompt)
    context = get_builder_context()
    skill   = BuilderSkill(context=context, llm=llm)
    return skill.run(intent)


def run_coder(plan: dict) -> str:
    """
    Stage 3: Convert a validated JSON plan into SimTalk code.

    Args:
        plan: Validated simulation plan dict.

    Returns:
        SimTalk code string.

    Raises:
        RuntimeError: If Coder fails after all retries.
    """
    context = get_coder_context()
    skill   = CoderSkill(context=context, llm=llm)
    return skill.run(plan)


# ── Full pipeline ──────────────────────────────────────────────────────────────

def run_full_pipeline(prompt: str, save_outputs: bool = True) -> dict:
    """
    Run the complete pipeline: Parser → Builder → Coder → (Output Writer).

    Args:
        prompt:       Raw user text.
        save_outputs: If True, persist plan and SimTalk to outputs/ directory.

    Returns:
        {
            "plan":     validated plan dict,
            "simtalk":  generated SimTalk string,
            "metadata": {prompt, schema_version, saved}
        }

    Raises:
        RuntimeError: If Builder or Coder fails after all retries.
    """
    print(f"\n🏭  Pipeline started: '{prompt[:80]}'")

    plan    = run_builder(prompt)
    simtalk = run_coder(plan)

    if save_outputs:
        save_plan(plan)
        save_simtalk(simtalk, prompt=prompt)
        # Update Knowledge Graph as the final step
        update_knowledge_graph(plan)

    print("✅  Pipeline complete.\n")

    return {
        "plan":    plan,
        "simtalk": simtalk,
        "metadata": {
            "prompt":         prompt,
            "schema_version": "1.0",
            "saved":          save_outputs,
        },
    }
