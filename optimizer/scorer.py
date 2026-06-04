"""
optimizer/scorer.py
──────────────────────────────────────────────────────────
Scores each optimization candidate based on its KPI results.
"""

from __future__ import annotations
from typing import Dict, Any, List


class Scorer:
    """
    Evaluates a list of candidate KPI results and returns scores,
    ranking them to identify the best candidate.

    Default scoring formula:
        score = throughput * 0.6  (positive: more is better)
               - blocking * 0.2  (negative: less is better)
               - wip     * 0.2  (negative: less is better)
    
    Weights can be overridden at instantiation.
    """

    def __init__(
        self,
        throughput_weight: float = 0.6,
        blocking_weight:   float = 0.2,
        wip_weight:        float = 0.2,
    ):
        self.throughput_weight = throughput_weight
        self.blocking_weight   = blocking_weight
        self.wip_weight        = wip_weight

    def score_candidate(self, kpis: Dict[str, Any]) -> float:
        """
        Compute a single score for one candidate's KPI output.

        Args:
            kpis: KPI dict from KPICollector.collect()

        Returns:
            float: The computed score (higher is better).
        """
        throughput = float(kpis.get("throughput", 0))
        blocking   = float(kpis.get("blocking", 0))
        wip        = float(kpis.get("wip", 0))

        score = (
            throughput * self.throughput_weight
            - blocking * self.blocking_weight
            - wip      * self.wip_weight
        )
        return round(score, 4)

    def rank_candidates(
        self, candidate_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Compute scores for all candidates and return them sorted best-first.

        Args:
            candidate_results: List of dicts, each with:
                - 'candidate': the candidate dict (id, action, target, value)
                - 'kpis': the KPI dict from KPICollector

        Returns:
            Sorted list of candidate_results, each enriched with 'score'.
        """
        scored = []
        for entry in candidate_results:
            score = self.score_candidate(entry.get("kpis", {}))
            scored.append({**entry, "score": score})

        return sorted(scored, key=lambda x: x["score"], reverse=True)

    def best_candidate(
        self, candidate_results: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Return the single best candidate from a list of evaluated results.

        Args:
            candidate_results: List of evaluated candidate dicts (with 'kpis').

        Returns:
            The candidate dict with the highest score.
        """
        ranked = self.rank_candidates(candidate_results)
        if not ranked:
            raise ValueError("No candidates to score.")
        return ranked[0]
