"""
skills/intent_router.py
──────────────────────────────────────────────────────────
Determines the user intent (BUILD / MODIFY / OPTIMIZE) and extracts target objects.

  BUILD    — create a new simulation model from scratch
  MODIFY   — change a specific property on an existing object (capacity, cycle time, add/remove)
  OPTIMIZE — run the AI optimization loop to improve KPIs on an existing model
"""

from typing import Optional
from pydantic import BaseModel, Field
from llm.gemini import llm

class IntentOutput(BaseModel):
    intent: str = Field(
        description=(
            "The intent of the user. Must be exactly one of: 'BUILD', 'MODIFY', or 'OPTIMIZE'.\n"
            "  BUILD    = user wants to create a brand-new simulation model.\n"
            "  MODIFY   = user wants to change a specific property of an existing object "
            "(e.g., increase buffer capacity, reduce cycle time, add a station).\n"
            "  OPTIMIZE = user wants the AI to autonomously find the best improvement strategy "
            "for a KPI (throughput, utilization, WIP, etc.)."
        )
    )
    target: Optional[str] = Field(
        default=None,
        description="The target object mentioned, if any. Example: 'Station_3', 'Buffer_2'."
    )

def route_intent(user_query: str) -> dict:
    """
    Parses the user query to determine the intent and target object.

    Returns:
        dict with 'intent' (BUILD | MODIFY | OPTIMIZE) and 'target'.
    """
    prompt = f"""
    You are the intent router for a Plant Simulation AI Copilot.
    Classify the user query into EXACTLY one of three intents:

    BUILD    — The user wants to CREATE a brand-new simulation model from scratch.
               Example: "Build a 3-station line", "Create a factory with AGVs"

    MODIFY   — The user wants to CHANGE a specific property of an EXISTING object in the model.
               Example: "Reduce cycle time of Station_3 to 25", "Increase Buffer_2 capacity to 20",
               "Add a parallel station next to Station_2", "Change the inter-arrival time"

    OPTIMIZE — The user wants the AI to AUTOMATICALLY find and apply the best improvement
               strategy by evaluating multiple options.
               Example: "Optimize throughput of Station_3", "Improve utilization", "Reduce bottleneck"

    Important:
    - If the user gives a SPECIFIC value or a SPECIFIC named change → it is MODIFY, not OPTIMIZE.
    - If the user wants the AI to decide what to change → it is OPTIMIZE.
    - If the user says "build", "create", "generate a new model" → it is BUILD.

    User Query: "{user_query}"

    Extract the target object name if present (e.g., Station_3, Buffer_2).
    """

    structured_llm = llm.with_structured_output(IntentOutput)
    result = structured_llm.invoke(prompt)
    return result.model_dump()
