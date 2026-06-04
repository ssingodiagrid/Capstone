"""
skills/simulation_executor.py
──────────────────────────────────────────────────────────
Executes SimTalk code via the Plant Simulation COM bridge and
returns raw simulation output data.

Note: This is a COM-based skill. When running on a machine without
Plant Simulation (e.g. CI/macOS dev), it runs in MOCK mode and
returns simulated results so the rest of the pipeline can be tested.
"""

from __future__ import annotations
import os
from typing import Dict, Any

# Detect if we are running in mock mode (e.g. no Windows COM available)
_MOCK_MODE = os.getenv("SIMULATION_MOCK", "true").lower() in ("1", "true", "yes")


class SimulationExecutor:
    """
    Loads the Plant Simulation model, injects SimTalk, runs it,
    and returns raw output values.
    """

    def __init__(self, model_path: str = None, mock: bool = _MOCK_MODE):
        """
        Args:
            model_path: Path to the .spp Plant Simulation model file.
            mock:       If True, skip COM and return mock results (default env-based).
        """
        self.model_path = model_path
        self.mock = mock

        if not self.mock:
            self._init_com()

    def _init_com(self):
        """Initialize Plant Simulation COM object."""
        try:
            import win32com.client  # type: ignore
            self._app = win32com.client.Dispatch("Tecnomatix.PlantSimulation.RemoteControl.18")
            self._app.setVisible(False)
            if self.model_path:
                self._app.loadModel(self.model_path)
            print("✅ Plant Simulation COM initialized.")
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Plant Simulation COM: {e}")

    def execute(self, simtalk_code: str) -> Dict[str, Any]:
        """
        Execute SimTalk code in Plant Simulation and return the raw result.

        Args:
            simtalk_code: A SimTalk string (patch or full init method).

        Returns:
            dict: Raw output values from the simulation.
        """
        if self.mock:
            return self._mock_execute(simtalk_code)
        
        try:
            self._app.execSimTalk(simtalk_code)
            self._app.startSimulation(".Models.Model")
            # Wait for simulation to complete
            while self._app.isSimulationRunning():
                pass
            return self._collect_raw_outputs()
        except Exception as e:
            raise RuntimeError(f"Simulation execution failed: {e}")

    def _collect_raw_outputs(self) -> Dict[str, Any]:
        """
        Collect raw simulation output values from Plant Simulation.
        Override this to add model-specific result paths.
        """
        # Example: retrieve from a result table object
        try:
            throughput   = self._app.getValue(".Models.Model.Statistics.Throughput")
            utilization  = self._app.getValue(".Models.Model.Statistics.Utilization")
            wip          = self._app.getValue(".Models.Model.Statistics.WIP")
            blocking     = self._app.getValue(".Models.Model.Statistics.Blocking")
            waiting_time = self._app.getValue(".Models.Model.Statistics.WaitingTime")
        except Exception:
            throughput = utilization = wip = blocking = waiting_time = 0.0

        return {
            "throughput":   throughput,
            "utilization":  utilization,
            "wip":          wip,
            "blocking":     blocking,
            "waiting_time": waiting_time,
        }

    def _mock_execute(self, simtalk_code: str) -> Dict[str, Any]:
        """
        Return deterministic mock simulation results for dev/test environments.
        Slightly varies output based on simtalk content to simulate real variation.
        """
        import hashlib
        seed = int(hashlib.md5(simtalk_code.encode()).hexdigest(), 16) % 1000
        return {
            "throughput":   650 + seed % 300,
            "utilization":  70.0 + (seed % 25),
            "wip":          10 + seed % 15,
            "blocking":     5.0 + (seed % 10),
            "waiting_time": 20.0 + (seed % 30),
        }
