"""
graphs/build_graph.py
──────────────────────────────────────────────────────────
LangGraph orchestrator for the BUILD intent pipeline.
Migrates the existing linear flow: Context -> Builder -> KG -> Coder.
"""

from typing import Dict, Any
from langgraph.graph import StateGraph, START, END

from graphs.state import WorkflowState
from utils.parser import parse_intent_with_llm
from utils.yaml_loader import get_builder_context, get_coder_context
from utils.kg_updater import update_knowledge_graph
from skills.builder_skill import BuilderSkill
from skills.coder_skill import CoderSkill
from llm.gemini import llm

def context_reader_node(state: WorkflowState) -> Dict[str, Any]:
    """Reads context for the builder phase."""
    context = get_builder_context()
    return {"context": context}

def builder_node(state: WorkflowState) -> Dict[str, Any]:
    """Generates the JSON plan using BuilderSkill."""
    intent = parse_intent_with_llm(state["user_query"], llm)
    skill = BuilderSkill(context=state["context"], llm=llm)
    plan = skill.run(intent, mode="CREATE")
    return {"model_json": plan}

def coder_node(state: WorkflowState) -> Dict[str, Any]:
    """Generates SimTalk from the JSON plan."""
    context = get_coder_context()
    skill = CoderSkill(context=context, llm=llm)
    simtalk = skill.run(state["model_json"], mode="CREATE")
    return {"simtalk_code": simtalk}

def kg_update_node(state: WorkflowState) -> Dict[str, Any]:
    """Updates Knowledge Graph with the generated plan."""
    update_knowledge_graph(state["model_json"])
    return {}

def create_build_graph():
    """Constructs and returns the BUILD StateGraph."""
    graph = StateGraph(WorkflowState)
    
    # Add nodes
    graph.add_node("context_reader", context_reader_node)
    graph.add_node("builder", builder_node)
    graph.add_node("coder", coder_node)
    graph.add_node("kg_update", kg_update_node)
    
    # Define edges (Linear pipeline)
    graph.add_edge(START, "context_reader")
    graph.add_edge("context_reader", "builder")
    graph.add_edge("builder", "coder")
    graph.add_edge("coder", "kg_update")
    graph.add_edge("kg_update", END)
    
    return graph.compile()
