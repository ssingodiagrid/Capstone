# Team 6 — AI Harness Project: Architecture & Data Flow

## System Overview

**AI Harness** is an agentic pipeline that converts **natural language factory descriptions** into executable **Siemens Plant Simulation SimTalk code**. It is built on Google Gemini (via LangChain) and LangGraph, exposed through a **FastAPI** REST API.

The system has three core intents it handles automatically:
- **BUILD** — Create a brand-new simulation model from scratch
- **MODIFY** — Surgically patch a specific property of an existing model object
- **OPTIMIZE** — Autonomously generate & evaluate multiple improvement strategies, then commit the best one

---

## 🗺️ High-Level Architecture Diagram

```mermaid
graph TB
    subgraph CLIENT["👤 Client / API Consumer"]
        HTTP["HTTP Client\n(curl / Postman / frontend)"]
    end

    subgraph FASTAPI["⚡ FastAPI Layer · app/"]
        MAIN["app/main.py\nFastAPI entry point\nuvicorn :8000"]
        ROUTER["app/routes/generate.py\nRoutes:\n  POST /api/v1/parse\n  POST /api/v1/build\n  POST /api/v1/code\n  POST /api/v1/generate\n  POST /api/v1/copilot\n  GET  /api/v1/outputs"]
        SVC["app/services/pipeline_service.py\nStateless per-request orchestrator"]
        MODELS["app/models.py\nPydantic request/response schemas"]
    end

    subgraph LANGGRAPH["🧠 LangGraph Orchestrator · graphs/"]
        ORCH["graphs/orchestrator.py\ncreate_orchestrator()\nSTART → intent_router → BUILD|MODIFY|OPTIMIZE"]
        BGRAPH["graphs/build_graph.py\ncreate_build_graph()\ncontext_reader → builder → coder → kg_update"]
        MGRAPH["graphs/modify_graph.py\ncreate_modify_graph()\ncontext_reader → builder_modify → coder_modify → kg_patch"]
        OGRAPH["graphs/optimize_graph.py\ncreate_optimize_graph()\ncontext_reader → optimizer → evaluate_candidates → scorer → kg_commit"]
        STATE["graphs/state.py\nWorkflowState TypedDict\nshared across all nodes"]
    end

    subgraph SKILLS["🔧 Skill Layer · skills/"]
        IR["skills/intent_router.py\nroute_intent()\nGemini structured output\nBUILD / MODIFY / OPTIMIZE"]
        BS["skills/builder_skill.py\nBuilderSkill.run()\nNL / ParsedIntent → JSON plan\nw/ JSON schema validation + retry"]
        CS["skills/coder_skill.py\nCoderSkill.run()\nJSON plan → SimTalk code\nw/ SimTalk validation + retry"]
        OS["skills/optimizer_skill.py\nOptimizerSkill.run()\nGenerates 3 candidate strategies"]
        SE["skills/simulation_executor.py\nSimulationExecutor.execute()\nCOM bridge OR mock mode"]
        KPI["skills/kpi_collector.py\nKPICollector.collect()\nthroughput, utilization, WIP"]
    end

    subgraph UTILS["🛠️ Utilities · utils/"]
        PARSER["utils/parser.py\nparse_intent()\nNL → ParsedIntent dataclass"]
        YL["utils/yaml_loader.py\nget_builder_context()\nget_coder_context()"]
        KGU["utils/kg_updater.py\nupdate_knowledge_graph()\npatch_knowledge_graph()\nread_knowledge_graph()"]
        JV["utils/json_validator.py\nvalidate_plan()"]
        STV["utils/simtalk_validator.py\nvalidate_simtalk()"]
        OW["utils/output_writer.py\nsave_plan() / save_simtalk()"]
    end

    subgraph OPTIMIZER["📊 Optimizer · optimizer/"]
        CG["optimizer/candidate_generator.py\nCandidateGenerator.prepare_candidate()"]
        SC["optimizer/scorer.py\nScorer.best_candidate()\nweighted KPI scoring"]
    end

    subgraph LLM_LAYER["🤖 LLM · llm/"]
        GEM["llm/gemini.py\nChatGoogleGenerativeAI singleton\ngemini-2.0-flash"]
    end

    subgraph CONTEXT_LAYER["📋 Context · context/"]
        BC["context/builder_context.yaml\nDomain knowledge for Builder"]
        CC["context/coder_context.yaml\nSimTalk syntax reference for Coder"]
    end

    subgraph KG_LAYER["🗄️ Knowledge Graph · Knowledge Graph/"]
        NEO["Knowledge Graph/graph/\nNeo4j setup scripts"]
        KGDATA["Knowledge Graph/data/\ndummy_factory.json\npersisted model state"]
    end

    subgraph SCHEMA_LAYER["📐 Schema · schemas/"]
        SCHEMA["schemas/simulation_schema.json\nJSON Schema for plan validation"]
    end

    subgraph OUTPUTS_LAYER["💾 Outputs · outputs/"]
        OJSON["outputs/generated_json/\n*.json plan files"]
        OSIM["outputs/generated_simtalk/\n*.simtalk files"]
    end

    %% Request flow
    HTTP -->|"REST request"| MAIN
    MAIN -->|"routes"| ROUTER
    ROUTER --> MODELS
    ROUTER -->|"/generate, /build, /code"| SVC
    ROUTER -->|"/copilot"| ORCH

    %% Pipeline service → Skills
    SVC --> PARSER
    SVC --> BS
    SVC --> CS
    SVC --> KGU
    SVC --> OW

    %% LangGraph orchestrator → sub-graphs
    ORCH --> IR
    ORCH -->|"BUILD"| BGRAPH
    ORCH -->|"MODIFY"| MGRAPH
    ORCH -->|"OPTIMIZE"| OGRAPH

    %% Build sub-graph
    BGRAPH --> YL
    BGRAPH --> BS
    BGRAPH --> CS
    BGRAPH --> KGU

    %% Modify sub-graph
    MGRAPH --> KGU
    MGRAPH --> BS
    MGRAPH --> CS

    %% Optimize sub-graph
    OGRAPH --> OS
    OGRAPH --> CG
    OGRAPH --> BS
    OGRAPH --> CS
    OGRAPH --> SE
    OGRAPH --> KPI
    OGRAPH --> SC
    OGRAPH --> KGU

    %% Skill validation dependencies
    BS --> JV
    BS --> YL
    CS --> STV
    CS --> YL

    %% LLM used everywhere
    GEM -.->|"LLM calls"| IR
    GEM -.->|"LLM calls"| BS
    GEM -.->|"LLM calls"| CS
    GEM -.->|"LLM calls"| OS
    GEM -.->|"LLM calls"| PARSER

    %% Context
    YL --> BC
    YL --> CC

    %% KG persistence
    KGU --> KGDATA
    KGDATA --> NEO

    %% Outputs
    OW --> OJSON
    OW --> OSIM

    %% Schema
    JV --> SCHEMA
    STATE -.->|"shared state"| ORCH
```

---

## 🔄 Full Request Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI<br/>app/main.py
    participant Router as Router<br/>app/routes/generate.py
    participant Orch as Orchestrator<br/>graphs/orchestrator.py
    participant IR as IntentRouter<br/>skills/intent_router.py
    participant Gemini as Google Gemini<br/>llm/gemini.py
    participant BGraph as BuildGraph<br/>graphs/build_graph.py
    participant MGraph as ModifyGraph<br/>graphs/modify_graph.py
    participant OGraph as OptimizeGraph<br/>graphs/optimize_graph.py
    participant Builder as BuilderSkill<br/>skills/builder_skill.py
    participant Coder as CoderSkill<br/>skills/coder_skill.py
    participant KGU as KGUpdater<br/>utils/kg_updater.py
    participant Neo4j as Neo4j DB<br/>Knowledge Graph/

    User->>API: POST /api/v1/copilot {"query": "..."}
    API->>Router: copilot_endpoint(request)
    Router->>Orch: run(user_query)

    Orch->>IR: route_intent(user_query)
    IR->>Gemini: structured_output(IntentOutput)
    Gemini-->>IR: {intent: BUILD|MODIFY|OPTIMIZE, target: ...}
    IR-->>Orch: intent + target written to WorkflowState

    alt intent = BUILD
        Orch->>BGraph: invoke(state)
        BGraph->>Builder: parse_intent_with_llm → BuilderSkill.run(CREATE)
        Builder->>Gemini: LLM call → raw JSON
        Builder->>Builder: json_validator.validate_plan() [retry if invalid]
        Builder-->>BGraph: validated model_json
        BGraph->>Coder: CoderSkill.run(CREATE)
        Coder->>Gemini: LLM call → raw SimTalk
        Coder->>Coder: simtalk_validator.validate_simtalk() [retry if invalid]
        Coder-->>BGraph: simtalk_code
        BGraph->>KGU: update_knowledge_graph(model_json)
        KGU->>Neo4j: neo4j_setup --wipe
        BGraph-->>Orch: {model_json, simtalk_code}

    else intent = MODIFY
        Orch->>MGraph: invoke(state)
        MGraph->>KGU: read_knowledge_graph()
        KGU-->>MGraph: existing_model (nodes + edges from dummy_factory.json)
        MGraph->>Builder: BuilderSkill.run(MODIFY)
        Builder->>Gemini: LLM call → mod_json
        Builder-->>MGraph: {operation, target, new_capacity, connections...}
        MGraph->>Coder: CoderSkill.run(MODIFY)
        Coder->>Gemini: LLM call → SimTalk patch
        Coder-->>MGraph: simtalk_code
        MGraph->>KGU: patch_knowledge_graph(mod_json)
        KGU->>Neo4j: sync patch only
        MGraph-->>Orch: {model_json, simtalk_code}

    else intent = OPTIMIZE
        Orch->>OGraph: invoke(state)
        OGraph->>OGraph: context_reader — load KPI context
        OGraph->>OGraph: OptimizerSkill.run() → 3 candidate strategies
        loop For each candidate
            OGraph->>Builder: BuilderSkill.run(MODIFY)
            Builder->>Gemini: LLM call → mod_json
            OGraph->>Coder: CoderSkill.run(MODIFY)
            Coder->>Gemini: LLM call → SimTalk patch
            OGraph->>OGraph: SimulationExecutor.execute() [COM or mock]
            OGraph->>OGraph: KPICollector.collect() → {throughput, WIP, ...}
        end
        OGraph->>OGraph: Scorer.best_candidate() — weighted scoring
        OGraph->>KGU: update_knowledge_graph(best mod_json only)
        KGU->>Neo4j: sync best candidate
        OGraph-->>Orch: {best_candidate, simtalk_patch}
    end

    Orch-->>Router: final WorkflowState
    Router-->>User: CopilotResponse {simtalk_code}
```

---

## 📊 LangGraph Sub-Graph Flow

```mermaid
graph LR
    subgraph TOP["Orchestrator · graphs/orchestrator.py"]
        S([START]) --> IR_NODE["intent_router_node\nskills/intent_router.py"]
        IR_NODE -->|"BUILD"| BN["build_subgraph_node"]
        IR_NODE -->|"MODIFY"| MN["modify_subgraph_node"]
        IR_NODE -->|"OPTIMIZE"| ON["optimize_subgraph_node"]
        BN --> E([END])
        MN --> E
        ON --> E
    end

    subgraph BUILD["Build Graph · graphs/build_graph.py"]
        B1["context_reader\nutils/yaml_loader.py"] --> B2["builder\nskills/builder_skill.py\nutils/parser.py\nutils/json_validator.py"]
        B2 --> B3["coder\nskills/coder_skill.py\nutils/simtalk_validator.py"]
        B3 --> B4["kg_update\nutils/kg_updater.py → Neo4j"]
    end

    subgraph MODIFY["Modify Graph · graphs/modify_graph.py"]
        M1["context_reader\nkg_updater.read_knowledge_graph()"] --> M2["builder_modify\nskills/builder_skill.py MODIFY mode"]
        M2 --> M3["coder_modify\nskills/coder_skill.py MODIFY mode"]
        M3 --> M4["kg_patch\nkg_updater.patch_knowledge_graph()"]
    end

    subgraph OPTIMIZE["Optimize Graph · graphs/optimize_graph.py"]
        O1["context_reader\nload KPI context"] --> O2["optimizer\nskills/optimizer_skill.py\n3 candidates"]
        O2 --> O3["evaluate_candidates\nBuilder MODIFY\nCoder MODIFY\nSimulationExecutor\nKPICollector\nPER CANDIDATE"]
        O3 --> O4["scorer\noptimizer/scorer.py\nbest_candidate()"]
        O4 --> O5["kg_commit\nkg_updater.update_knowledge_graph()\nbest candidate only"]
    end

    BN -.->|"invokes"| BUILD
    MN -.->|"invokes"| MODIFY
    ON -.->|"invokes"| OPTIMIZE
```

---

## 📁 Complete File Reference Map

### Entry Point

| File | Role |
|------|------|
| `app/main.py` | FastAPI app — startup YAML validation, mounts `/api/v1` router, exposes `/health` |

---

### API Layer · `app/`

| File | Role |
|------|------|
| `app/routes/generate.py` | All REST endpoints: `/parse`, `/build`, `/code`, `/generate`, `/copilot`, `/outputs` |
| `app/models.py` | Pydantic request/response schemas (`GenerateRequest`, `CopilotRequest`, `BuildResponse`, etc.) |
| `app/services/pipeline_service.py` | Stateless per-request orchestrator: `run_parser()`, `run_builder()`, `run_coder()`, `run_full_pipeline()` |

---

### LangGraph Orchestration · `graphs/`

| File | Nodes | Intent |
|------|-------|--------|
| `graphs/orchestrator.py` | `intent_router`, `build_subgraph`, `modify_subgraph`, `optimize_subgraph` | Top-level router — dispatches to the correct sub-graph |
| `graphs/build_graph.py` | `context_reader`, `builder`, `coder`, `kg_update` | **BUILD**: NL → JSON plan → SimTalk → KG |
| `graphs/modify_graph.py` | `context_reader`, `builder_modify`, `coder_modify`, `kg_patch` | **MODIFY**: Read existing model → patch it → sync KG |
| `graphs/optimize_graph.py` | `context_reader`, `optimizer`, `evaluate_candidates`, `scorer`, `kg_commit` | **OPTIMIZE**: Generate 3 candidates → evaluate each → pick & commit best |
| `graphs/state.py` | — | `WorkflowState` TypedDict shared across all LangGraph nodes |

---

### Skill Layer · `skills/`

| File | Class / Function | Role |
|------|-----------------|------|
| `skills/intent_router.py` | `route_intent()` | Classifies query → BUILD / MODIFY / OPTIMIZE using Gemini structured output (`IntentOutput` Pydantic model) |
| `skills/builder_skill.py` | `BuilderSkill.run()` | **CREATE mode**: ParsedIntent → validated JSON plan (schema-checked, with retry). **MODIFY mode**: NL instruction → modification JSON |
| `skills/coder_skill.py` | `CoderSkill.run()` | **CREATE mode**: JSON plan → SimTalk `method Init` block (validated, with retry). **MODIFY mode**: mod JSON → SimTalk patch |
| `skills/optimizer_skill.py` | `OptimizerSkill.run()` | Generates 3 ranked optimization candidate strategies via LLM |
| `skills/simulation_executor.py` | `SimulationExecutor.execute()` | Executes SimTalk via Plant Simulation COM bridge (Windows) or returns deterministic mock KPIs |
| `skills/kpi_collector.py` | `KPICollector.collect()` | Extracts throughput, utilization, WIP, blocking, waiting_time from simulation output |

---

### Utility Layer · `utils/`

| File | Key Functions | Role |
|------|--------------|------|
| `utils/parser.py` | `parse_intent()`, `parse_intent_with_llm()` | NL → `ParsedIntent` dataclass (num_stations, topology, has_buffers, has_agvs, cycle_time, etc.) |
| `utils/yaml_loader.py` | `get_builder_context()`, `get_coder_context()`, `validate_contexts()` | Loads `context/*.yaml` files; validates at startup via `lifespan` hook |
| `utils/kg_updater.py` | `update_knowledge_graph()`, `patch_knowledge_graph()`, `read_knowledge_graph()` | Transforms plan → Neo4j format, persists to `dummy_factory.json`, triggers `neo4j_setup` subprocess |
| `utils/json_validator.py` | `validate_plan()`, `format_errors_for_llm()` | Validates generated JSON plans against `schemas/simulation_schema.json`; formats errors for retry prompts |
| `utils/simtalk_validator.py` | `validate_simtalk()`, `format_simtalk_errors_for_llm()` | SimTalk syntax checks; formats errors for retry prompts |
| `utils/output_writer.py` | `save_plan()`, `save_simtalk()`, `list_outputs()` | Persists artifacts to `outputs/generated_json/` and `outputs/generated_simtalk/` |

---

### Optimizer Module · `optimizer/`

| File | Class | Role |
|------|-------|------|
| `optimizer/candidate_generator.py` | `CandidateGenerator.prepare_candidate()` | Converts candidate strategy dicts into NL instruction strings for BuilderSkill |
| `optimizer/scorer.py` | `Scorer.best_candidate()` | Weighted KPI scoring (throughput ↑, blocking ↓, WIP ↓) to select the winning candidate |

---

### LLM Layer · `llm/`

| File | Role |
|------|------|
| `llm/gemini.py` | Singleton `ChatGoogleGenerativeAI` instance (gemini-2.0-flash) — imported once, shared by all skills |

---

### Context & Schema

| File | Role |
|------|------|
| `context/builder_context.yaml` | Domain knowledge injected into every Builder prompt (station types, naming conventions, topology rules) |
| `context/coder_context.yaml` | SimTalk syntax reference injected into every Coder prompt (`createObject`, `successor`, variable naming) |
| `schemas/simulation_schema.json` | JSON Schema — used by `json_validator.py` to enforce plan structure (stations, buffers, connections) |

---

### Knowledge Graph · `Knowledge Graph/`

| File / Directory | Role |
|-----------------|------|
| `Knowledge Graph/data/dummy_factory.json` | **Persisted model state** — nodes + relationships written by `kg_updater.py` after every successful BUILD/MODIFY/OPTIMIZE |
| `Knowledge Graph/graph/neo4j_setup.py` | Neo4j setup script — triggered via subprocess by `kg_updater.py` to sync the database |

---

### Outputs & Infrastructure

| File | Role |
|------|------|
| `outputs/generated_json/` | JSON simulation plans saved after each successful pipeline run |
| `outputs/generated_simtalk/` | SimTalk files saved after each successful pipeline run |
| `.env` / `.env.example` | Google Gemini API key, Neo4j credentials |
| `requirements.txt` | Main project Python dependencies |
| `pytest.ini` | Test runner configuration |
| `tests/` | Unit and integration tests |

---

## 🔑 Key Design Decisions

| Decision | Implementation |
|----------|---------------|
| **Intent-first routing** | `skills/intent_router.py` classifies BUILD / MODIFY / OPTIMIZE with Gemini structured output before any pipeline runs — prevents wrong graph from firing |
| **LangGraph sub-graphs** | Each intent has its own compiled `StateGraph` (build, modify, optimize) invoked as a sub-graph node inside the top-level orchestrator |
| **Skill reuse across intents** | `BuilderSkill` and `CoderSkill` are reused by Build, Modify, and Optimize graphs — same classes, different `mode` parameter (`CREATE` vs `MODIFY`) |
| **LLM retry loops with error injection** | Both Builder and Coder validate output (JSON Schema / SimTalk syntax) and feed formatted error messages back into the prompt for up to 2 retries before raising |
| **Surgical KG patching** | MODIFY / OPTIMIZE use `patch_knowledge_graph()` to update only the changed node — `update_knowledge_graph()` (full overwrite) is only called on CREATE |
| **COM bridge with mock fallback** | `SimulationExecutor` reads `SIMULATION_MOCK` env var — returns deterministic mock KPIs on non-Windows / CI environments without breaking the Optimize pipeline |
| **Shared Gemini singleton** | `llm/gemini.py` is imported once at module load and reused everywhere — avoids redundant client initialization across requests |
| **YAML-injected domain context** | Builder and Coder prompts are enriched with context YAML files at runtime, decoupling domain knowledge from code and making it easy to update without code changes |
