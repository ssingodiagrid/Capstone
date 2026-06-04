"""
utils/simtalk_validator.py
───────────────────────────
Lightweight static validator for generated SimTalk code.

Does NOT execute SimTalk — performs symbol table and structural analysis only.

Checks performed:
  1. Output is not empty
  2. Every createObject() assigns to a variable (symbol collection)
  3. Every .successor LHS is a declared variable
  4. Every .successor RHS is a declared variable
  5. method / end; blocks are balanced

Used by CoderSkill retry loop (same pattern as BuilderSkill + validate_plan).
"""

from __future__ import annotations
import re


# ── Regex Patterns ─────────────────────────────────────────────────────────────

# Matches:  var src := .Models.Frame.createObject("Source");
_CREATE_ASSIGN = re.compile(
    r"\bvar\s+(\w+)\s*:=\s*.+?\.createObject\s*\(", re.IGNORECASE
)

# Matches:  src.successor := s1;
_SUCCESSOR_LINE = re.compile(
    r"(\w+)\.successor\s*:=\s*(\w+)\s*;", re.IGNORECASE
)

_METHOD_OPEN  = re.compile(r"\bmethod\b",  re.IGNORECASE)
_METHOD_CLOSE = re.compile(r"\bend\s*;",   re.IGNORECASE)


# ── Public API ─────────────────────────────────────────────────────────────────

def validate_simtalk(code: str) -> tuple[bool, list[str]]:
    """
    Validate SimTalk code structure.

    Args:
        code: Generated SimTalk string from CoderSkill.

    Returns:
        (is_valid, errors)
        - is_valid: True when no issues found
        - errors:   List of human-readable error strings (empty when valid)
    """
    errors: list[str] = []

    # 1. Empty check
    if not code or not code.strip():
        return False, ["SimTalk output is empty."]

    # 2. Collect declared variables from createObject() lines
    declared_vars: set[str] = set(_CREATE_ASSIGN.findall(code))

    # 3. Validate every .successor assignment
    for match in _SUCCESSOR_LINE.finditer(code):
        lhs = match.group(1)
        rhs = match.group(2)

        if lhs not in declared_vars:
            errors.append(
                f"Undeclared variable '{lhs}' used as LHS in .successor assignment."
            )
        if rhs not in declared_vars:
            errors.append(
                f"Undeclared variable '{rhs}' used as RHS (successor target) — not declared via createObject()."
            )

    # 4. Check method / end; balance
    open_count  = len(_METHOD_OPEN.findall(code))
    close_count = len(_METHOD_CLOSE.findall(code))
    if open_count != close_count:
        errors.append(
            f"Unbalanced method blocks: found {open_count} 'method' keyword(s) "
            f"but {close_count} 'end;' terminator(s)."
        )

    # 5. At least one createObject call expected
    if not declared_vars:
        errors.append(
            "No createObject() calls found. SimTalk must create at least one object."
        )

    return (len(errors) == 0, errors)


def format_simtalk_errors_for_llm(errors: list[str]) -> str:
    """
    Format SimTalk validation errors for appending to an LLM retry prompt.

    Args:
        errors: List from validate_simtalk()

    Returns:
        Formatted string ready to append to the next LLM prompt.
    """
    lines = [
        "The previous SimTalk output had the following structural issues:",
        "Fix ALL of the following before returning:",
    ]
    for e in errors:
        lines.append(f"  - {e}")
    lines.append(
        "\nReturn ONLY valid SimTalk code in a single 'method Init ... end;' block. No markdown, no prose."
    )
    return "\n".join(lines)
