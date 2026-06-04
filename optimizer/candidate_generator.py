"""
optimizer/candidate_generator.py
──────────────────────────────────────────────────────────
Takes optimization ideas from the OptimizerSkill and formats them
for the BuilderSkill (Modify Mode) to expand into executable model modifications.
"""

from typing import Dict, Any, List

class CandidateGenerator:
    """
    Manages the queue of optimization candidates and prepares them
    for the BuilderSkill (MODIFY mode).
    """

    def __init__(self):
        pass

    def prepare_candidate(self, candidate: Dict[str, Any]) -> str:
        """
        Formats a candidate strategy into a natural language instruction
        for the BuilderSkill to generate a modification JSON.

        Args:
            candidate: A dictionary with 'action', 'target', and 'value'

        Returns:
            A string prompt instructing the Builder.
        """
        action = candidate.get("action")
        target = candidate.get("target")
        value = candidate.get("value")
        
        instruction = f"Apply action '{action}' to target '{target}'"
        if value is not None:
            instruction += f" with value {value}."
        else:
            instruction += "."
            
        return instruction
