"""
tests/test_kg_updater.py
─────────────────────────
Unit tests for utils/kg_updater.py
"""

from utils.kg_updater import transform_plan_to_kg

SAMPLE_PLAN = {
    "stations": [
        {"name": "Source_1", "type": "Source", "inter_arrival_time": 30},
        {"name": "Station_1", "type": "SingleProc", "cycle_time": 45},
        {"name": "Drain_1", "type": "Drain"}
    ],
    "buffers": [
        {"name": "Buffer_1", "capacity": 10, "strategy": "FIFO"}
    ],
    "connections": [
        {"from": "Source_1", "to": "Station_1"},
        {"from": "Station_1", "to": "Buffer_1"},
        {"from": "Buffer_1", "to": "Drain_1"}
    ]
}

def test_transform_stations():
    kg_data = transform_plan_to_kg(SAMPLE_PLAN)
    nodes = kg_data["nodes"]
    
    # Check node labels
    source_node = next(n for n in nodes if n["name"] == "Source_1")
    assert source_node["label"] == "Source"
    assert source_node["inter_arrival_time"] == 30
    
    station_node = next(n for n in nodes if n["name"] == "Station_1")
    assert station_node["label"] == "Station"
    assert station_node["cycle_time"] == 45
    
    drain_node = next(n for n in nodes if n["name"] == "Drain_1")
    assert drain_node["label"] == "Sink"

def test_transform_buffers():
    kg_data = transform_plan_to_kg(SAMPLE_PLAN)
    nodes = kg_data["nodes"]
    
    buffer_node = next(n for n in nodes if n["name"] == "Buffer_1")
    assert buffer_node["label"] == "Buffer"
    assert buffer_node["capacity"] == 10
    assert buffer_node["strategy"] == "FIFO"

def test_transform_relationships():
    kg_data = transform_plan_to_kg(SAMPLE_PLAN)
    rels = kg_data["relationships"]
    
    assert len(rels) == 3
    assert all(r["type"] == "CONNECTED_TO" for r in rels)
    
    first_rel = rels[0]
    assert first_rel["from"] == "Source_1"
    assert first_rel["to"] == "Station_1"

def test_transform_empty_plan():
    kg_data = transform_plan_to_kg({})
    assert kg_data["nodes"] == []
    assert kg_data["relationships"] == []
