"""
skills/optimizer_skill.py
──────────────────────────────────────────────────────────
Generates optimization strategies (candidates) without writing SimTalk.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from llm.gemini import llm

class OptimizationCandidate(BaseModel):
    id: str = Field(
        description="Unique ID for this candidate (e.g., 'cand_1', 'cand_2')"
    )
    action: str = Field(
        description="Action to perform (e.g., 'increase_buffer', 'add_parallel_station', 'reduce_cycle_time')"
    )
    target: str = Field(
        description="Target object name (e.g., 'Buffer_2', 'Station_3')"
    )
    value: Optional[int] = Field(
        default=None, 
        description="Numeric value for the action if applicable (e.g., 15 for buffer capacity)"
    )

class OptimizerOutput(BaseModel):
    candidates: List[OptimizationCandidate] = Field(
        description="List of optimization candidates to evaluate."
    )

class OptimizerSkill:
    def __init__(self, llm_instance=llm):
        self.llm = llm_instance

    def run(self, user_query: str, target: str, kpi_context: Dict[str, Any]) -> dict:
        """
        Generates improvement strategies based on the query and current KPIs.

        Args:
            user_query (str): The natural language intent.
            target (str): The target object to optimize.
            kpi_context (dict): Current KPIs related to the target or model.

        Returns:
            dict: A dictionary containing a list of candidates.
        """
        prompt = f"""
        You are an expert Plant Simulation optimizer.
        The user wants to optimize the simulation model.
        
        User Query: "{user_query}"
        Target Object: {target}
        Current KPI Context: {kpi_context}
        
        Generate exactly 3 different optimization strategies (candidates) that could improve the model based on the user's query.
        DO NOT write any SimTalk code. Only provide the conceptual actions.
        Valid actions could be: 'increase_buffer', 'add_parallel_station', 'reduce_cycle_time', 'add_agv', etc.
        """
        
        structured_llm = self.llm.with_structured_output(OptimizerOutput)
        result = structured_llm.invoke(prompt)
        
        return result.model_dump()
