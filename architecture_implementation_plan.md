# AI Copilot for Plant Simulation - Architecture & Implementation Plan

## 1. Overview
The target architecture establishes a scalable, 3-layered AI Copilot for Plant Simulation:
1. **Layer 1: Intent Layer** (Determining user intent: Build vs. Optimize)
2. **Layer 2: Orchestration** (LangGraph handling state and workflow routing)
3. **Layer 3: Optimization Flow** (Iterative improvement of the simulation model)

This approach ensures modularity, scalable state management, and clear separation between strategy (Optimizer) and execution (Builder/Coder).

## 2. Current Project Structure Gap Analysis

Based on the inspection of the `/Users/ssingodia/Desktop/Team_6` repository, here is the alignment between your plan and the existing structure.

### Existing Components (Ready / Needs Update)
- **`skills/builder_skill.py`**: Exists. Needs to be updated to support a new `mode = MODIFY` (returning modification JSON rather than full generation).
- **`skills/coder_skill.py`**: Exists. Needs to be updated to support SimTalk Patching from modification JSON.
- **`optimizer/`**: Directory exists but is currently empty.
- **`Knowledge Graph/`**: Exists. Needs to be integrated with the Context Reader and LangGraph loops to store/retrieve optimization runs.
- **`app/`, `schemas/`, `context/`**: Present and will serve as the backbone for the API and state definitions.

### Missing Components (To Be Built)
- **`skills/intent_router.py`**: LangChain-based intent router mapping natural language to BUILD/OPTIMIZE targets.
- **`graphs/` directory**: Does not exist yet. Needs to house `build_graph.py`, `optimize_graph.py`, and the shared `WorkflowState`.
- **`skills/optimizer_skill.py`**: The strategy layer to generate improvement ideas (NOT code).
- **`optimizer/candidate_generator.py`**: Logic to expand strategies into actionable targets.
- **`skills/simulation_executor.py`**: Executes the SimTalk via COM and runs the simulation.
- **`skills/kpi_collector.py`**: Retrieves results (Throughput, WIP, etc.) after simulation.
- **`optimizer/scorer.py`**: Logic for evaluating the KPI results to pick the best candidate.

---

## 3. Recommended Implementation Sprints

### Sprint 1: Orchestration Foundation
**Goal**: Establish the state, intent routing, and basic LangGraph skeletons.
- [ ] Create `skills/intent_router.py` with Gemini structured outputs to parse intents (BUILD/OPTIMIZE) and targets.
- [ ] Create `graphs/state.py` to define the centralized `WorkflowState` `TypedDict`.
- [ ] Create `graphs/build_graph.py` and migrate the existing Context -> Builder -> KG -> Coder linear flow.
- [ ] Create `graphs/optimize_graph.py` as a skeleton for Phase 4.

### Sprint 2: Core Optimization Generation
**Goal**: Build the capabilities to suggest and translate model modifications.
- [ ] Create `skills/optimizer_skill.py` to generate strategic candidates based on KPIs.
- [ ] Create `optimizer/candidate_generator.py` to refine strategies into node modifications.
- [ ] Update `skills/builder_skill.py` with `CREATE` vs `MODIFY` modes.
- [ ] Update `skills/coder_skill.py` with JSON -> SimTalk Patch mode.

### Sprint 3: Execution & Evaluation
**Goal**: Execute modifications in the simulation environment and score them.
- [ ] Create `skills/simulation_executor.py` to execute SimTalk via the COM bridge and trigger simulation runs.
- [ ] Create `skills/kpi_collector.py` to extract defined metrics (Throughput, Utilization, Blocking, etc.).
- [ ] Create `optimizer/scorer.py` to calculate candidate scores based on weighted KPIs.

### Sprint 4: LangGraph Loop & Persistence
**Goal**: Wire the optimization loop together and persist history.
- [ ] Complete `graphs/optimize_graph.py` to handle the iterative looping over candidates.
- [ ] Integrate the Scoring Engine into the graph to select the final `Best Candidate`.
- [ ] Update Knowledge Graph integration to store **only the final selected/approved changes** to the main model (do not store rejected candidates or optimization run history).
