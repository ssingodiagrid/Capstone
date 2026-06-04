import sys
import json
from app.services.pipeline_service import run_full_pipeline

print("--- Testing Context Reader & Modify Pipeline ---")
prompt = "Add an Inspection station after Chassis_Station_2"
result = run_full_pipeline(prompt, save_outputs=False)

print("\n--- JSON Plan Action ---")
print(result["plan"].get("action") or result["plan"].get("meta", {}).get("action"))

print("\n--- Generated SimTalk ---")
print(result["simtalk"])
