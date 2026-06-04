"""
graph/neo4j_setup.py
────────────────────
Seeds the Neo4j database from data/dummy_factory.json.

This script is called automatically when main.py starts.
You can also run it manually:

    python -m graph.neo4j_setup           # merge (safe to re-run)
    python -m graph.neo4j_setup --wipe    # wipe first, then re-seed

HOW IT WORKS:
  1. Reads data/dummy_factory.json
  2. For every node  → runs MERGE so duplicates are never created
  3. For every edge  → runs MERGE on the relationship
  4. All property writes use parameterized Cypher (no injection risk)
"""

import os
import json
import sys
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

URI      = os.getenv("NEO4J_URI",      "bolt://localhost:7687")
USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

DATA_FILE = Path(__file__).parent.parent / "data" / "dummy_factory.json"


# ── helpers ───────────────────────────────────────────────────────────────────

def wipe_graph(tx):
    tx.run("MATCH (n) DETACH DELETE n")


def merge_node(tx, label: str, props: dict):
    """
    MERGE on the 'name' property, then SET all other props.
    Label is embedded in the query string (labels can't be parameterized).
    """
    name = props.get("name")
    if not name:
        raise ValueError(f"Every node must have a 'name' field. Got: {props}")

    query = (
        f"MERGE (n:{label} {{name: $name}}) "
        "SET n += $props"
    )
    tx.run(query, name=name, props=props)


def merge_relationship(tx, from_name: str, to_name: str, rel_type: str):
    """
    MERGE a relationship between two nodes matched by name.
    rel_type is embedded in the query string (relationship types can't be parameterized).
    """
    query = (
        f"MATCH (a {{name: $from_name}}), (b {{name: $to_name}}) "
        f"MERGE (a)-[:{rel_type}]->(b)"
    )
    tx.run(query, from_name=from_name, to_name=to_name)


# ── main seeder ───────────────────────────────────────────────────────────────

def seed(wipe_first: bool = False):
    if not DATA_FILE.exists():
        print(f"❌  Data file not found: {DATA_FILE}")
        sys.exit(1)

    with DATA_FILE.open() as f:
        data = json.load(f)

    nodes         = data.get("nodes", [])
    relationships = data.get("relationships", [])

    driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))

    try:
        with driver.session() as session:

            # Optional wipe
            if wipe_first:
                session.execute_write(wipe_graph)
                print("⚠️   Existing graph wiped.")

            # Insert nodes
            node_count = 0
            for node in nodes:
                label = node.pop("label")          # remove 'label' key from props
                session.execute_write(merge_node, label, node)
                node["label"] = label              # restore it (non-destructive)
                node_count += 1
            print(f"✅  {node_count} nodes merged.")

            # Insert relationships
            rel_count = 0
            for rel in relationships:
                session.execute_write(
                    merge_relationship,
                    rel["from"], rel["to"], rel["type"]
                )
                rel_count += 1
            print(f"✅  {rel_count} relationships merged.")

        print("🏭  Factory graph ready in Neo4j.")

    except Exception as e:
        print(f"❌  Failed to seed graph: {e}")
        raise
    finally:
        driver.close()


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    wipe = "--wipe" in sys.argv
    seed(wipe_first=wipe)
