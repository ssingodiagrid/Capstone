"""
test_pipeline.py
──────────────────────────────────────────────────────────
End-to-end test examples for the AI Copilot pipeline.

Usage:
    .venv/bin/python test_pipeline.py
"""

from graphs.orchestrator import run

# ─────────────────────────────────────────
# EXAMPLE 1: OPTIMIZE intent
# ─────────────────────────────────────────
print("=" * 60)
print("EXAMPLE 1: OPTIMIZE")
print("=" * 60)

result = run("Optimize throughput of Station_3")

print("\n── Final State ──")
print(f"Intent          : {result.get('intent')}")
print(f"Target          : {result.get('target')}")
print(f"Candidates      : {len(result.get('optimization_candidates', []))}")
print(f"Best Candidate  : {result.get('best_candidate', {}).get('candidate', {})}")
print(f"Best Score      : {result.get('best_candidate', {}).get('score')}")
print(f"Best KPIs       : {result.get('best_candidate', {}).get('kpis')}")

# ─────────────────────────────────────────
# EXAMPLE 2: BUILD intent
# ─────────────────────────────────────────
print("\n" + "=" * 60)
print("EXAMPLE 2: BUILD")
print("=" * 60)

result2 = run("Build a 3-station linear assembly line with buffers")

print("\n── Final State ──")
print(f"Intent          : {result2.get('intent')}")
print(f"Target          : {result2.get('target')}")
print(f"SimTalk Code    :\n{result2.get('simtalk_code', '')[:300]}...")


# ─────────────────────────────────────────
# EXAMPLE 3: MODIFY intent
# ─────────────────────────────────────────
print("\n" + "=" * 60)
print("EXAMPLE 3: MODIFY")
print("=" * 60)

result3 = run("Reduce the cycle time of Station_3 to 25 seconds")

print("\n── Final State ──")
print(f"Intent          : {result3.get('intent')}")
print(f"Target          : {result3.get('target')}")
print(f"SimTalk Patch   :\n{result3.get('simtalk_code', '')}")
