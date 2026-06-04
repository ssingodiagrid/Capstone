"""
skills/coder_skill.py
──────────────────────
Coder Skill: Validated JSON Plan → SimTalk Code

Pipeline position: JSON Plan → [CoderSkill] → SimTalk string

Flow:
  1. Build a structured prompt from coder_context.yaml + JSON plan + few-shot example
  2. Call LLM → raw string
  3. Strip markdown/language fences
  4. Validate with utils/simtalk_validator.py
  5. On failure, append errors to prompt and retry (max_retries times)
  6. Return validated SimTalk string
"""

from __future__ import annotations
import json
import re
import yaml
from utils.simtalk_validator import validate_simtalk, format_simtalk_errors_for_llm


class CoderSkill:
    def __init__(self, context: dict, llm):
        """
        Args:
            context: Loaded coder_context.yaml dict (from yaml_loader)
            llm:     LangChain-compatible LLM instance
        """
        self.context = context
        self.llm = llm
        self._context_str = yaml.dump(context, default_flow_style=False, allow_unicode=True)

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, plan: dict, mode: str = "CREATE", max_retries: int = 2) -> str:
        """
        Generate SimTalk code from a validated simulation plan (CREATE) or modification JSON (MODIFY).

        Args:
            plan:        Validated dict from BuilderSkill
            mode:        'CREATE' or 'MODIFY'
            max_retries: Max LLM retries on SimTalk validation failure (default 2)

        Returns:
            Valid SimTalk code string.

        Raises:
            RuntimeError: If SimTalk is still invalid after all retries.
        """
        if mode == "CREATE":
            return self._run_create(plan, max_retries)
        elif mode == "MODIFY":
            return self._run_modify(plan, max_retries)
        else:
            raise ValueError(f"Unknown CoderSkill mode: {mode}")

    def _run_create(self, plan: dict, max_retries: int) -> str:
        prompt = self._build_prompt(plan)
        last_errors: list[str] = []

        for attempt in range(max_retries + 1):
            if attempt > 0:
                error_note = format_simtalk_errors_for_llm(last_errors)
                prompt = prompt + f"\n\n{error_note}"
                print(f"  ↺ Coder retry {attempt}/{max_retries} — appending {len(last_errors)} error(s)")

            raw  = self._call_llm(prompt)
            code = self._strip_fences(raw)

            is_valid, last_errors = validate_simtalk(code)
            if is_valid:
                print(f"  ✅ Coder: valid SimTalk generated on attempt {attempt + 1}")
                return code

        raise RuntimeError(
            f"CoderSkill failed to produce valid SimTalk after {max_retries + 1} attempt(s).\n"
            f"Last validation errors:\n" + "\n".join(f"  • {e}" for e in last_errors)
        )

    def _run_modify(self, mod_json: dict, max_retries: int) -> str:
        prompt = f"""You are a Siemens Plant Simulation SimTalk expert.
Your task is to generate a SimTalk code patch based on the following modification JSON.

Modification JSON:
{json.dumps(mod_json, indent=2)}

Return ONLY the SimTalk code to apply this patch. No markdown fences.
- If it's a property update, return something like `Buffer_2.capacity := 15;`.
- If the operation is "add", generate the `createObject` statement FIRST (e.g. `var Buf := .Models.Frame.createObject("Buffer"); Buf.name := "Buffer_New";`) before adding connections. Use "Buffer" or "SingleProc" appropriately.
- If there are connections to add, use the `successor` property to create them (e.g., `Station_2.successor := Buffer_New; Buffer_New.successor := Station_3;`).
- Remember that assigning a new `successor` overwrites the old one in basic single-flow SimTalk.
"""
        for attempt in range(max_retries + 1):
            raw = self._call_llm(prompt)
            code = self._strip_fences(raw)
            if code.strip():
                return code
            
        raise RuntimeError("CoderSkill failed to produce SimTalk patch.")

    # ── Internal Helpers ──────────────────────────────────────────────────────

    def _build_prompt(self, plan: dict) -> str:
        plan_str = json.dumps(plan, indent=2)

        return f"""You are a Siemens Plant Simulation SimTalk expert.
Your task is to generate SimTalk code that creates a simulation model from the plan below.

━━━ SIMTALK CONTEXT (coder_context.yaml) ━━━
{self._context_str}

━━━ SIMULATION PLAN (JSON) ━━━
{plan_str}

━━━ OUTPUT RULES ━━━
1. Return ONLY SimTalk code — no prose, no markdown fences, no explanation.
2. Wrap ALL code in a single "method Init" ... "end;" block.
3. Create objects in this order: Source → Stations/Buffers (in connection order) → Drain.
4. Use variable names from naming_conventions in the context (s1, s2, buf1, src, drn, etc.).
5. Set .successor to wire each object to the next according to the connections list.
6. Every name in the connections list MUST appear as a declared variable (var x := ...).
7. Do NOT use string names in .successor — only variable references.

━━━ EXAMPLE OUTPUT (3-station line with buffers) ━━━
method Init
  -- Object Creation
  var src   := .Models.Frame.createObject("Source");
  src.name  := "Source";
  src.interArrivalTime := 30;

  var s1    := .Models.Frame.createObject("SingleProc");
  s1.name   := "Station_1";
  s1.cycleTime := 30;

  var buf1  := .Models.Frame.createObject("Buffer");
  buf1.name := "Buffer_Station_1_Station_2";
  buf1.capacity := 10;

  var s2    := .Models.Frame.createObject("SingleProc");
  s2.name   := "Station_2";
  s2.cycleTime := 30;

  var buf2  := .Models.Frame.createObject("Buffer");
  buf2.name := "Buffer_Station_2_Station_3";
  buf2.capacity := 10;

  var s3    := .Models.Frame.createObject("SingleProc");
  s3.name   := "Station_3";
  s3.cycleTime := 30;

  var drn   := .Models.Frame.createObject("Drain");
  drn.name  := "Drain";

  -- Connections
  src.successor  := s1;
  s1.successor   := buf1;
  buf1.successor := s2;
  s2.successor   := buf2;
  buf2.successor := s3;
  s3.successor   := drn;
end;

Now generate SimTalk for the plan above. Return ONLY the SimTalk code:"""

    def _call_llm(self, prompt: str) -> str:
        response = self.llm.invoke(prompt)
        return response.content

    def _strip_fences(self, raw: str) -> str:
        """Remove markdown code fences (```simtalk, ```pascal, ```) if present."""
        cleaned = re.sub(r"```(?:simtalk|pascal|sim)?\s*", "", raw, flags=re.IGNORECASE)
        return cleaned.strip().rstrip("`").strip()
