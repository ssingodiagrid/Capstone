"""
skills/kpi_collector.py
──────────────────────────────────────────────────────────
Extracts and normalises KPI metrics from raw simulation outputs
returned by SimulationExecutor.
"""

from __future__ import annotations
from typing import Dict, Any


class KPICollector:
    """
    Takes raw simulation output and extracts the standardised
    KPI dictionary used by the Scoring Engine.
    """

    # Keys expected from SimulationExecutor._collect_raw_outputs()
    REQUIRED_KEYS = ["throughput", "utilization", "wip", "blocking", "waiting_time"]

    def collect(self, raw_output: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse and return a clean KPI dict from raw simulation output.

        Args:
            raw_output: Dict returned by SimulationExecutor.execute()

        Returns:
            Normalised KPI dict with float values for every metric.
        """
        kpis: Dict[str, Any] = {}

        for key in self.REQUIRED_KEYS:
            value = raw_output.get(key, 0.0)
            try:
                kpis[key] = float(value)
            except (ValueError, TypeError):
                kpis[key] = 0.0

        # Derived metrics
        kpis["efficiency"] = round(
            (kpis["throughput"] / max(kpis["utilization"], 1.0)) * 100, 2
        )

        return kpis
