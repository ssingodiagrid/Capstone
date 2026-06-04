"""
graphs/orchestrator.py
──────────────────────────────────────────────────────────
Top-level LangGraph orchestrator.

Wires Intent Router → Build Graph or Optimize Graph.

Flow:
  START
    → intent_router
    → (BUILD)    → build_graph  → END
    → (OPTIMIZE) → optimize_graph → END
"""

from __future__ import annotations
from typing import Dict, Any, Literal

from langgraph.graph import StateGraph, START, END

from graphs.state import WorkflowState
from skills.intent_router import route_intent
from graphs.build_graph import create_build_graph
from graphs.modify_graph import create_modify_graph
from graphs.optimize_graph import create_optimize_graph

# ── Compiled sub-graphs ───────────────────────────────────────────────────────
_build_graph    = create_build_graph()
_modify_graph   = create_modify_graph()
_optimize_graph = create_optimize_graph()


# ── Nodes ─────────────────────────────────────────────────────────────────────

def intent_router_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Parse the user query and populate intent + target into state.
    """
    result = route_intent(state["user_query"])
    intent = result.get("intent", "BUILD").upper()
    target = result.get("target") or ""
    print(f"\n🧭  Intent Router: intent={intent}, target='{target}'")
    return {"intent": intent, "target": target}


def build_subgraph_node(state: WorkflowState) -> Dict[str, Any]:
    """Run the full BUILD pipeline as a sub-graph."""
    print("\n🏗️   Dispatching to BUILD graph...")
    result = _build_graph.invoke(state)
    return {
        "model_json":   result.get("model_json", {}),
        "simtalk_code": result.get("simtalk_code", ""),
    }


def modify_subgraph_node(state: WorkflowState) -> Dict[str, Any]:
    """Run the targeted MODIFY pipeline as a sub-graph."""
    print("\n🔧  Dispatching to MODIFY graph...")
    result = _modify_graph.invoke(state)
    return {
        "model_json":   result.get("model_json", {}),
        "simtalk_code": result.get("simtalk_code", ""),
    }


def optimize_subgraph_node(state: WorkflowState) -> Dict[str, Any]:
    """Run the full OPTIMIZE pipeline as a sub-graph."""
    print("\n⚡   Dispatching to OPTIMIZE graph...")
    result = _optimize_graph.invoke(state)
    return {
        "optimization_candidates": result.get("optimization_candidates", []),
        "candidate_results":       result.get("candidate_results", []),
        "best_candidate":          result.get("best_candidate", {}),
    }


# ── Routing logic ─────────────────────────────────────────────────────────────

def route_by_intent(state: WorkflowState) -> Literal["build_subgraph", "modify_subgraph", "optimize_subgraph"]:
    """Conditional edge: route to BUILD, MODIFY, or OPTIMIZE sub-graph."""
    intent = state.get("intent", "BUILD")
    if intent == "MODIFY":
        return "modify_subgraph"
    elif intent == "OPTIMIZE":
        return "optimize_subgraph"
    else:
        return "build_subgraph"


# ── Graph Assembly ────────────────────────────────────────────────────────────

def create_orchestrator():
    """Builds and returns the top-level orchestrator graph."""
    graph = StateGraph(WorkflowState)

    graph.add_node("intent_router",       intent_router_node)
    graph.add_node("build_subgraph",      build_subgraph_node)
    graph.add_node("modify_subgraph",     modify_subgraph_node)
    graph.add_node("optimize_subgraph",   optimize_subgraph_node)

    graph.add_edge(START, "intent_router")

    graph.add_conditional_edges(
        "intent_router",
        route_by_intent,
        {
            "build_subgraph":    "build_subgraph",
            "modify_subgraph":   "modify_subgraph",
            "optimize_subgraph": "optimize_subgraph",
        },
    )

    graph.add_edge("build_subgraph",    END)
    graph.add_edge("modify_subgraph",   END)
    graph.add_edge("optimize_subgraph", END)

    return graph.compile()


# ── Convenience runner ────────────────────────────────────────────────────────

def run(user_query: str) -> WorkflowState:
    """
    Entry point: run the full pipeline for a user query.

    Args:
        user_query: Natural language string, e.g.
                    "Optimize throughput of Station_3"
                    "Build a 4-station linear line with buffers"

    Returns:
        Final WorkflowState dict after graph execution.
    """
    orchestrator = create_orchestrator()
    initial_state: WorkflowState = {"user_query": user_query}
    return orchestrator.invoke(initial_state)
