from graphs.orchestrator import run

print("Testing adding a buffer and reconnecting:")
result = run("Add a new buffer called Buffer_New between Station_2 and Station_3")
print("\nJSON:", result.get("model_json"))
print("SimTalk:", result.get("simtalk_code"))
