"""
graphs/state.py
──────────────────────────────────────────────────────────
Defines the shared state for the LangGraph orchestrator.
"""

from typing import TypedDict, Dict, Any, List

class WorkflowState(TypedDict, total=False):
    # Input
    user_query: str

    # Intent Router Outputs
    intent: str
    target: str

    # Context & Build phase outputs
    context: Dict[str, Any]
    model_json: Dict[str, Any]
    simtalk_code: str

    # Optimization phase outputs
    optimization_candidates: List[Dict[str, Any]]
    candidate_results: List[Dict[str, Any]]
    best_candidate: Dict[str, Any]
    
    # Simulation & KPI results
    kpis: Dict[str, Any]
    simulation_result: Dict[str, Any]
