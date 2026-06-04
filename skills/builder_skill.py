"""
skills/builder_skill.py
────────────────────────
Builder Skill: Natural Language (ParsedIntent) → Validated JSON Plan

Pipeline position: ParsedIntent → [BuilderSkill] → Validated JSON dict

Flow:
  1. Build a structured prompt from YAML context + ParsedIntent + few-shot example
  2. Call LLM → raw string
  3. Strip markdown fences → json.loads()
  4. Validate against simulation_schema.json
  5. On failure, append errors to prompt and retry (max_retries times)
  6. Inject meta block and return
"""

from __future__ import annotations
import json
import re
import yaml
from datetime import datetime, timezone
from utils.parser import ParsedIntent
from utils.json_validator import validate_plan, format_errors_for_llm
from typing import Any


class BuilderSkill:
    def __init__(self, context: dict, llm):
        """
        Args:
            context: Loaded builder_context.yaml dict (from yaml_loader)
            llm:     LangChain-compatible LLM instance (e.g. ChatGoogleGenerativeAI)
        """
        self.context = context
        self.llm = llm
        self._context_str = yaml.dump(context, default_flow_style=False, allow_unicode=True)

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, input_data: Any, mode: str = "CREATE", max_retries: int = 2) -> dict:
        """
        Convert a ParsedIntent into a validated simulation plan dict (CREATE mode),
        or a natural language instruction into a modification JSON (MODIFY mode).

        Args:
            input_data:  ParsedIntent for CREATE mode, or string instruction for MODIFY mode.
            mode:        'CREATE' or 'MODIFY'.
            max_retries: Max LLM retries on schema validation failure (default 2)

        Returns:
            Validated plan dict matching simulation_schema.json

        Raises:
            RuntimeError: If plan is still invalid after all retries
        """
        if mode == "CREATE":
            return self._run_create(input_data, max_retries)
        elif mode == "MODIFY":
            return self._run_modify(input_data, max_retries)
        else:
            raise ValueError(f"Unknown BuilderSkill mode: {mode}")

    def _run_create(self, intent: ParsedIntent, max_retries: int) -> dict:
        prompt = self._build_prompt(intent)
        last_errors: list[str] = []

        for attempt in range(max_retries + 1):
            if attempt > 0:
                # Append validation errors from previous attempt
                error_note = format_errors_for_llm(last_errors)
                prompt = prompt + f"\n\n{error_note}"
                print(f"  ↺ Builder retry {attempt}/{max_retries} — appending {len(last_errors)} error(s)")

            raw = self._call_llm(prompt)
            plan = self._parse_json(raw)

            if plan is None:
                last_errors = ["LLM did not return parseable JSON. Raw output was not valid JSON."]
                continue

            is_valid, last_errors = validate_plan(plan)
            if is_valid:
                plan = self._inject_meta(plan, intent)
                print(f"  ✅ Builder: valid plan generated on attempt {attempt + 1}")
                return plan

        raise RuntimeError(
            f"BuilderSkill failed to produce a valid plan after {max_retries + 1} attempt(s).\n"
            f"Last schema errors:\n" + "\n".join(f"  • {e}" for e in last_errors)
        )

    def _run_modify(self, instruction: str, max_retries: int) -> dict:
        prompt = f"""You are an expert Siemens Plant Simulation architect.
Your task is to convert a modification instruction into a structured JSON.

Instruction: {instruction}

Return ONLY valid JSON with exactly this structure, no markdown:
{{
  "operation": "update|add|delete",
  "target": "object_name",
  "new_capacity": <int_if_applicable>,
  "new_cycle_time": <int_if_applicable>,
  "connections_to_add": [{{"from": "x", "to": "y"}}],
  "connections_to_remove": [{{"from": "x", "to": "y"}}]
}}

Rules:
- If inserting a new object between existing ones, `operation` must be "add", `target` must be the new object's name. Include both the new incoming and outgoing connections in `connections_to_add`, and the old connection to remove in `connections_to_remove`.
"""
        for attempt in range(max_retries + 1):
            raw = self._call_llm(prompt)
            mod_json = self._parse_json(raw)
            if mod_json is not None and "operation" in mod_json and "target" in mod_json:
                return mod_json
            
        raise RuntimeError(f"BuilderSkill failed to produce a valid modification JSON after {max_retries + 1} attempt(s).")

    # ── Internal Helpers ──────────────────────────────────────────────────────

    def _build_prompt(self, intent: ParsedIntent) -> str:
        example_str = json.dumps(_FEW_SHOT_EXAMPLE, indent=2)

        num_stations_note = (
            str(intent.num_stations)
            if intent.num_stations is not None
            else "infer from the prompt — use a sensible default (e.g. 3)"
        )
        cycle_time_note = (
            f"{intent.cycle_time} seconds"
            if intent.cycle_time is not None
            else "use default 30 seconds"
        )
        buffer_cap_note = (
            str(intent.buffer_capacity)
            if intent.buffer_capacity is not None
            else "use default 10"
        )

        return f"""You are an expert Siemens Plant Simulation architect.
Your task is to convert a factory description into a structured JSON simulation plan.

━━━ DOMAIN CONTEXT (builder_context.yaml) ━━━
{self._context_str}

━━━ USER INTENT ━━━
Original prompt:    {intent.raw_prompt}
Number of stations: {num_stations_note}
Topology:           {intent.topology}
Has buffers:        {intent.has_buffers}
Has AGVs:           {intent.has_agvs}
Has QC station:     {intent.has_qc}
Cycle time:         {cycle_time_note}
Buffer capacity:    {buffer_cap_note}

━━━ OUTPUT RULES ━━━
1. Return ONLY valid JSON — no prose, no markdown fences (```), no explanation.
2. Always include exactly one Source node and one Drain node.
3. Use naming conventions from the domain context exactly.
4. Every "from" and "to" in connections must exactly match a name in stations or buffers.
5. Buffers go in the "buffers" array — NOT inside the "stations" array.
6. Station names must match pattern: ^[A-Za-z][A-Za-z0-9_]*$ (no spaces).
7. Station "type" must be one of: SingleProc, ParallelProc, Buffer, Source, Drain, AGV, Fork, Merge.

━━━ EXAMPLE OUTPUT ━━━
{example_str}

Now generate the JSON plan for the user intent above. Return ONLY the JSON object:"""

    def _call_llm(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def _parse_json(self, raw: str) -> dict | None:
        """Strip markdown fences and parse JSON. Returns None on failure."""
        # Remove ```json ... ``` or ``` ... ```
        cleaned = re.sub(r"```(?:json)?\s*", "", raw)
        cleaned = cleaned.strip().rstrip("`").strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None

    def _inject_meta(self, plan: dict, intent: ParsedIntent) -> dict:
        """Inject metadata into the plan's meta block."""
        plan.setdefault("meta", {})
        plan["meta"]["generated_at"]   = datetime.now(timezone.utc).isoformat()
        plan["meta"]["prompt"]          = intent.raw_prompt
        plan["meta"]["topology"]        = intent.topology
        plan["meta"]["schema_version"]  = "1.0"
        return plan


# ── Few-Shot Example ───────────────────────────────────────────────────────────
# Embedded in every Builder prompt to anchor the output format.
# This example is itself validated by test_builder_skill.py.

_FEW_SHOT_EXAMPLE = {
    "meta": {
        "description": "3-station linear assembly line with buffers",
        "topology": "linear"
    },
    "stations": [
        {"name": "Source",    "type": "Source",     "inter_arrival_time": 30},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Station_2", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Station_3", "type": "SingleProc", "cycle_time": 30, "role": "assembly"},
        {"name": "Drain",     "type": "Drain"}
    ],
    "buffers": [
        {"name": "Buffer_Station_1_Station_2", "capacity": 10, "strategy": "FIFO"},
        {"name": "Buffer_Station_2_Station_3", "capacity": 10, "strategy": "FIFO"}
    ],
    "connections": [
        {"from": "Source",                     "to": "Station_1"},
        {"from": "Station_1",                  "to": "Buffer_Station_1_Station_2"},
        {"from": "Buffer_Station_1_Station_2", "to": "Station_2"},
        {"from": "Station_2",                  "to": "Buffer_Station_2_Station_3"},
        {"from": "Buffer_Station_2_Station_3", "to": "Station_3"},
        {"from": "Station_3",                  "to": "Drain"}
    ]
}
