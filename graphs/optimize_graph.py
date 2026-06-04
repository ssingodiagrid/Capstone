"""
graphs/optimize_graph.py
──────────────────────────────────────────────────────────
LangGraph orchestrator for the OPTIMIZE intent pipeline.

Flow:
  START
    → context_reader          (load KPI context from KG)
    → optimizer               (generate candidate strategies)
    → evaluate_candidates     (loop: Builder MODIFY → Coder → Executor → KPI Collector per candidate)
    → scorer                  (pick best candidate)
    → kg_commit               (write ONLY the approved best candidate to the KG)
  END
"""

from __future__ import annotations
from typing import Dict, Any, List

from langgraph.graph import StateGraph, START, END

from graphs.state import WorkflowState
from skills.optimizer_skill import OptimizerSkill
from skills.builder_skill import BuilderSkill
from skills.coder_skill import CoderSkill
from skills.simulation_executor import SimulationExecutor
from skills.kpi_collector import KPICollector
from optimizer.candidate_generator import CandidateGenerator
from optimizer.scorer import Scorer
from utils.yaml_loader import get_builder_context, get_coder_context
from utils.kg_updater import update_knowledge_graph
from llm.gemini import llm


# ── Shared instances (stateless, safe to reuse) ───────────────────────────────
_executor  = SimulationExecutor()   # mock by default
_collector = KPICollector()
_scorer    = Scorer()
_gen       = CandidateGenerator()


# ── Graph Nodes ───────────────────────────────────────────────────────────────

def context_reader_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Load KPI context for the target from the Knowledge Graph.
    Falls back to empty dict if not available (e.g., first run).
    """
    # Placeholder: in a full integration, query Neo4j for current KPIs
    # of state["target"]. For now, return a sensible default context.
    kpi_context = {
        "throughput":  650,
        "utilization": 94,
        "wip":         12,
        "blocking":    8,
        "waiting_time": 25,
    }
    return {"kpis": kpi_context}


def optimizer_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Use OptimizerSkill to generate 3 improvement strategy candidates.
    """
    skill = OptimizerSkill(llm_instance=llm)
    result = skill.run(
        user_query=state["user_query"],
        target=state.get("target", ""),
        kpi_context=state.get("kpis", {}),
    )
    candidates = result.get("candidates", [])
    print(f"  🔍 Optimizer: generated {len(candidates)} candidates.")
    return {"optimization_candidates": candidates}


def evaluate_candidates_node(state: WorkflowState) -> Dict[str, Any]:
    """
    For each candidate, run the full MODIFY pipeline:
      CandidateGenerator → Builder (MODIFY) → Coder (MODIFY) → Executor → KPICollector
    Collect all results for the scorer.
    """
    builder_context = get_builder_context()
    coder_context   = get_coder_context()
    builder = BuilderSkill(context=builder_context, llm=llm)
    coder   = CoderSkill(context=coder_context, llm=llm)

    candidate_results: List[Dict[str, Any]] = []

    for candidate in state.get("optimization_candidates", []):
        cid = candidate.get("id", "?")
        print(f"\n  ⚙️  Evaluating candidate: {cid} — action={candidate.get('action')}, target={candidate.get('target')}")

        try:
            # Step 1: Translate candidate to NL instruction
            instruction = _gen.prepare_candidate(candidate)

            # Step 2: Builder in MODIFY mode → modification JSON
            mod_json = builder.run(instruction, mode="MODIFY")

            # Step 3: Coder in MODIFY mode → SimTalk patch
            simtalk_patch = coder.run(mod_json, mode="MODIFY")

            # Step 4: Execute SimTalk and collect outputs
            raw_output = _executor.execute(simtalk_patch)

            # Step 5: Extract KPIs
            kpis = _collector.collect(raw_output)

            candidate_results.append({
                "candidate":      candidate,
                "mod_json":       mod_json,
                "simtalk_patch":  simtalk_patch,
                "kpis":           kpis,
            })
            print(f"     ✅ KPIs: throughput={kpis['throughput']}, blocking={kpis['blocking']}, wip={kpis['wip']}")

        except Exception as e:
            print(f"     ❌ Candidate {cid} failed: {e}")
            candidate_results.append({
                "candidate": candidate,
                "error":     str(e),
                "kpis":      {"throughput": 0, "blocking": 999, "wip": 999},
            })

    return {"candidate_results": candidate_results}


def scorer_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Score all candidates and select the best one.
    """
    best = _scorer.best_candidate(state.get("candidate_results", []))
    print(f"\n  🏆 Best candidate: {best['candidate'].get('id')} — score={best.get('score')}")
    return {"best_candidate": best}


def kg_commit_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Commit ONLY the winning candidate's modification JSON to the Knowledge Graph.
    Rejected candidates are NOT stored.
    """
    best = state.get("best_candidate", {})
    mod_json = best.get("mod_json")

    if mod_json:
        print(f"  💾 Committing approved change to Knowledge Graph: {mod_json}")
        update_knowledge_graph(mod_json)
    else:
        print("  ⚠️  No modification JSON to commit.")

    return {}


# ── Graph Assembly ────────────────────────────────────────────────────────────

def create_optimize_graph():
    """Constructs and returns the fully wired OPTIMIZE StateGraph."""
    graph = StateGraph(WorkflowState)

    graph.add_node("context_reader",       context_reader_node)
    graph.add_node("optimizer",            optimizer_node)
    graph.add_node("evaluate_candidates",  evaluate_candidates_node)
    graph.add_node("scorer",               scorer_node)
    graph.add_node("kg_commit",            kg_commit_node)

    graph.add_edge(START,               "context_reader")
    graph.add_edge("context_reader",    "optimizer")
    graph.add_edge("optimizer",         "evaluate_candidates")
    graph.add_edge("evaluate_candidates", "scorer")
    graph.add_edge("scorer",            "kg_commit")
    graph.add_edge("kg_commit",         END)

    return graph.compile()
