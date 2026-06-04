"""
utils/kg_updater.py
────────────────────
Transforms the generated simulation plan into the Knowledge Graph format,
writes it to dummy_factory.json, and runs the Neo4j database setup script.
"""

import json
import subprocess
from pathlib import Path

# Paths relative to the main project directory
PROJECT_ROOT = Path(__file__).parent.parent
KG_DIR = PROJECT_ROOT / "Knowledge Graph"
DUMMY_FACTORY_JSON = KG_DIR / "data" / "dummy_factory.json"
KG_PYTHON_VENV = KG_DIR / ".venv" / "bin" / "python"

def transform_plan_to_kg(plan: dict) -> dict:
    """
    Transforms the simulation plan to the Neo4j Knowledge Graph format.
    """
    nodes = []
    relationships = []

    # Map Stations
    for station in plan.get("stations", []):
        node = {"name": station["name"]}
        node_type = station.get("type", "")
        
        if node_type == "Source":
            node["label"] = "Source"
        elif node_type == "Drain":
            node["label"] = "Sink"
        elif node_type == "AGV":
            node["label"] = "AGV"
        else:
            node["label"] = "Station"
            
        # Copy other optional fields (cycle_time, etc.)
        for key, value in station.items():
            if key not in ["name", "type"]:
                node[key] = value
                
        nodes.append(node)

    # Map Buffers
    for buffer in plan.get("buffers", []):
        node = {"name": buffer["name"], "label": "Buffer"}
        for key, value in buffer.items():
            if key != "name":
                node[key] = value
        nodes.append(node)

    # Map Connections
    for conn in plan.get("connections", []):
        relationships.append({
            "from": conn["from"],
            "to": conn["to"],
            "type": "CONNECTED_TO"
        })

    return {
        "nodes": nodes,
        "relationships": relationships
    }

def update_knowledge_graph(plan: dict) -> bool:
    """
    Transforms the plan, overwrites dummy_factory.json, and triggers neo4j_setup.
    Returns True if successful, False otherwise.
    """
    try:
        # 1. Transform data
        kg_data = transform_plan_to_kg(plan)
        
        # 2. Write to dummy_factory.json
        DUMMY_FACTORY_JSON.parent.mkdir(parents=True, exist_ok=True)
        with open(DUMMY_FACTORY_JSON, "w") as f:
            json.dump(kg_data, f, indent=2)
        print(f"📄  Knowledge Graph data saved  → {DUMMY_FACTORY_JSON}")
        
        # 3. Trigger Neo4j setup script using the KG's virtual environment
        if KG_PYTHON_VENV.exists():
            print("🚀  Triggering Neo4j database update...")
            # We run neo4j_setup as a module, with cwd as the KG directory
            result = subprocess.run(
                [str(KG_PYTHON_VENV), "-m", "graph.neo4j_setup", "--wipe"],
                cwd=str(KG_DIR),
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                print(f"❌  Neo4j setup failed:\n{result.stderr}")
                return False
            else:
                print("✅  Neo4j database updated successfully.")
        else:
            print(f"⚠️  Knowledge Graph venv not found at {KG_PYTHON_VENV}. Skipping DB update.")
            return False
            
        return True
    except Exception as e:
        print(f"❌  Knowledge Graph update failed: {e}")
        return False


def read_knowledge_graph() -> dict:
    """
    Reads the current model from dummy_factory.json.
    Returns empty nodes/relationships structure if file missing or empty.
    """
    if DUMMY_FACTORY_JSON.exists():
        with open(DUMMY_FACTORY_JSON) as f:
            data = json.load(f)
        if data.get("nodes"):
            return data
    return {"nodes": [], "relationships": []}


def patch_knowledge_graph(mod_json: dict) -> bool:
    """
    Applies a targeted patch to the EXISTING model in dummy_factory.json.
    Does NOT overwrite the full model — only updates the matching node's properties.

    Args:
        mod_json: Modification JSON from BuilderSkill (MODIFY mode).
                  Expected keys: 'operation', 'target', 'new_capacity', 'new_cycle_time'

    Returns:
        True if successful, False otherwise.
    """
    try:
        operation  = mod_json.get("operation", "update")
        target     = mod_json.get("target", "")
        new_cap    = mod_json.get("new_capacity")
        new_cycle  = mod_json.get("new_cycle_time")

        # 1. Load existing model
        existing = read_knowledge_graph()
        nodes         = existing.get("nodes", [])
        relationships = existing.get("relationships", [])

        if operation in ("update", "modify"):
            # Find the matching node and patch its properties
            patched = False
            for node in nodes:
                if node.get("name") == target:
                    if new_cap is not None:
                        node["capacity"] = new_cap
                        print(f"   ✏️  Patched {target}: capacity → {new_cap}")
                    if new_cycle is not None:
                        node["cycle_time"] = new_cycle
                        print(f"   ✏️  Patched {target}: cycle_time → {new_cycle}")
                    patched = True
                    break
            if not patched:
                print(f"   ⚠️  Target '{target}' not found in existing model — no patch applied.")

        elif operation == "add":
            # Add a new node if it doesn't already exist
            names = {n["name"] for n in nodes}
            if target not in names:
                new_node = {"name": target, "label": mod_json.get("label", "Station")}
                if new_cap is not None:
                    new_node["capacity"] = new_cap
                if new_cycle is not None:
                    new_node["cycle_time"] = new_cycle
                nodes.append(new_node)
                print(f"   ➕  Added new node: {target}")
            else:
                print(f"   ⚠️  Node '{target}' already exists — skipping add.")

        elif operation == "delete":
            before = len(nodes)
            nodes = [n for n in nodes if n.get("name") != target]
            relationships = [r for r in relationships
                             if r.get("from") != target and r.get("to") != target]
            print(f"   🗑️  Deleted node '{target}' ({before - len(nodes)} removed)")

        # Handle connections
        conns_remove = mod_json.get("connections_to_remove", [])
        conns_add = mod_json.get("connections_to_add", [])

        for rm in conns_remove:
            original_len = len(relationships)
            relationships = [r for r in relationships if not (r.get("from") == rm.get("from") and r.get("to") == rm.get("to"))]
            if len(relationships) < original_len:
                print(f"   ✂️  Removed connection: {rm.get('from')} -> {rm.get('to')}")

        for add in conns_add:
            if not any(r.get("from") == add.get("from") and r.get("to") == add.get("to") for r in relationships):
                relationships.append({"from": add.get("from"), "to": add.get("to"), "type": "CONNECTED_TO"})
                print(f"   🔗  Added connection: {add.get('from')} -> {add.get('to')}")

        # 2. Write patched model back
        patched_model = {"nodes": nodes, "relationships": relationships}
        DUMMY_FACTORY_JSON.parent.mkdir(parents=True, exist_ok=True)
        with open(DUMMY_FACTORY_JSON, "w") as f:
            json.dump(patched_model, f, indent=2)
        print(f"📄  Knowledge Graph patched → {DUMMY_FACTORY_JSON}")

        # 3. Sync to Neo4j
        if KG_PYTHON_VENV.exists():
            print("🚀  Triggering Neo4j database update...")
            result = subprocess.run(
                [str(KG_PYTHON_VENV), "-m", "graph.neo4j_setup", "--wipe"],
                cwd=str(KG_DIR),
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                print(f"❌  Neo4j setup failed:\n{result.stderr}")
                return False
            print("✅  Neo4j database updated successfully.")
        else:
            print(f"⚠️  KG venv not found — skipping Neo4j sync.")

        return True

    except Exception as e:
        print(f"❌  Knowledge Graph patch failed: {e}")
        return False
