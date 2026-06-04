from graphs.orchestrator import run

print("Testing adding a buffer and reconnecting:")
result = run("add a buffer bw station 2 and 3")
print("\nJSON:", result.get("model_json"))
print("SimTalk:", result.get("simtalk_code"))
