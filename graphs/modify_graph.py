"""
graphs/modify_graph.py
──────────────────────────────────────────────────────────
LangGraph orchestrator for the MODIFY intent pipeline.

Flow:
  START
    → context_reader   (read existing model from KG so Builder knows what exists)
    → builder          (MODIFY mode → generates targeted modification JSON)
    → coder            (MODIFY mode → generates SimTalk patch)
    → kg_patch         (patch ONLY the affected node in the KG — no overwrite)
  END
"""

from __future__ import annotations
from typing import Dict, Any

from langgraph.graph import StateGraph, START, END

from graphs.state import WorkflowState
from skills.builder_skill import BuilderSkill
from skills.coder_skill import CoderSkill
from optimizer.candidate_generator import CandidateGenerator
from utils.yaml_loader import get_builder_context, get_coder_context
from utils.kg_updater import read_knowledge_graph, patch_knowledge_graph
from llm.gemini import llm


_gen = CandidateGenerator()


# ── Nodes ─────────────────────────────────────────────────────────────────────

def context_reader_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Read the existing model from the KG so the Builder can reference
    what's already there instead of generating from scratch.
    """
    existing_model = read_knowledge_graph()
    existing_nodes = [n["name"] for n in existing_model.get("nodes", [])]
    print(f"  📖 Existing model nodes: {existing_nodes or '(empty)'}")
    return {"context": {"existing_model": existing_model, "existing_nodes": existing_nodes}}


def builder_modify_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Run BuilderSkill in MODIFY mode.
    Passes the existing model context into the instruction so the LLM
    knows what objects already exist.
    """
    existing_nodes = state.get("context", {}).get("existing_nodes", [])
    user_query     = state["user_query"]

    # Build a rich instruction that includes existing model context
    instruction = (
        f"{user_query}. "
        f"The existing model has these objects: {', '.join(existing_nodes) if existing_nodes else 'none yet'}. "
        f"Generate a modification JSON targeting an existing object."
    )

    builder_context = get_builder_context()
    skill = BuilderSkill(context=builder_context, llm=llm)
    mod_json = skill.run(instruction, mode="MODIFY")
    print(f"  🔧 Modification JSON: {mod_json}")
    return {"model_json": mod_json}


def coder_modify_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Run CoderSkill in MODIFY mode to produce a SimTalk patch.
    """
    coder_context = get_coder_context()
    skill = CoderSkill(context=coder_context, llm=llm)
    simtalk_patch = skill.run(state["model_json"], mode="MODIFY")
    print(f"  📝 SimTalk patch: {simtalk_patch.strip()}")
    return {"simtalk_code": simtalk_patch}


def kg_patch_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Apply targeted patch to the existing KG model.
    DOES NOT overwrite the full model.
    """
    mod_json = state.get("model_json", {})
    patch_knowledge_graph(mod_json)
    return {}


# ── Graph Assembly ────────────────────────────────────────────────────────────

def create_modify_graph():
    """Constructs and returns the MODIFY StateGraph."""
    graph = StateGraph(WorkflowState)

    graph.add_node("context_reader",   context_reader_node)
    graph.add_node("builder_modify",   builder_modify_node)
    graph.add_node("coder_modify",     coder_modify_node)
    graph.add_node("kg_patch",         kg_patch_node)

    graph.add_edge(START,             "context_reader")
    graph.add_edge("context_reader",  "builder_modify")
    graph.add_edge("builder_modify",  "coder_modify")
    graph.add_edge("coder_modify",    "kg_patch")
    graph.add_edge("kg_patch",        END)

    return graph.compile()
