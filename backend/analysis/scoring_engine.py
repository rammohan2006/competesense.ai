"""
Scoring Engine (Submodule 2)

Scores insights based on four dimensions:
  - Novelty:       Is this the first time we're seeing this type of change? (1 if first, decays)
  - Frequency:     How many competitors exhibit similar changes? (normalized count)
  - Impact:        Business impact based on keyword analysis (AI/enterprise → high, UI/wording → low)
  - Source Weight:  Reliability of the data source (website=1.0, social=0.4)

Final formula:
  score = 0.3 * novelty + 0.3 * frequency + 0.2 * impact + 0.2 * source_weight

Usage:
    engine = ScoringEngine()
    scored = engine.score(insight, all_insights)
"""

import logging
from typing import Dict, List
from collections import Counter

from backend.analysis.models import (
    Insight,
    InsightType,
    Score,
    SourceType,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Constants
# ──────────────────────────────────────────────

SOURCE_WEIGHTS: Dict[str, float] = {
    "website": 1.0,
    "pricing": 1.0,
    "product_page": 0.9,
    "blog": 0.6,
    "review": 0.5,
    "social": 0.4,
    # Fallbacks for existing SourceType enum values
    "reddit": 0.5,
    "trends": 0.6,
}

HIGH_IMPACT_KEYWORDS = [
    "ai", "artificial intelligence", "machine learning", "enterprise",
    "acquisition", "funding", "ipo", "merger", "platform",
    "strategic", "partnership", "revenue", "billion", "million",
    "expansion", "global", "market leader", "disruption", "automation",
]

MEDIUM_IMPACT_KEYWORDS = [
    "integration", "api", "security", "compliance", "performance",
    "analytics", "dashboard", "mobile", "cloud", "data",
    "saas", "workflow", "collaboration", "pricing", "tier",
]

LOW_IMPACT_KEYWORDS = [
    "ui", "ux", "minor", "wording", "typo", "color", "font",
    "layout", "icon", "button", "tooltip", "css", "style",
    "cosmetic", "visual", "redesign",
]


# ──────────────────────────────────────────────
#  Scoring Engine
# ──────────────────────────────────────────────

class ScoringEngine:
    """
    Scores Insight objects across four dimensions and produces a composite Score.

    Tracks previously seen insight types per company to compute novelty.
    """

    def __init__(self):
        # Memory of previously seen insight types per company
        # Format: { "CompanyName": { InsightType.FEATURE_CHANGE: count, ... } }
        self._history: Dict[str, Counter] = {}

    # ── Public API ────────────────────────────

    def score(self, insight: Insight, all_insights: List[Insight]) -> Score:
        """
        Score a single insight in the context of all available insights.

        Args:
            insight:       The insight to score
            all_insights:  All insights across competitors (for frequency calculation)

        Returns:
            Score object with all four dimensions + final composite score
        """
        novelty = self._compute_novelty(insight)
        frequency = self._compute_frequency(insight, all_insights)
        impact = self._compute_impact(insight)
        source_weight = self._compute_source_weight(insight)

        final = Score.compute(
            insight_id=insight.insight_id,
            novelty=novelty,
            frequency=frequency,
            impact=impact,
            source_weight=source_weight,
            weights={
                "novelty": 0.30,
                "frequency": 0.30,
                "impact": 0.20,
                "source_weight": 0.20,
            },
        )

        logger.info(
            "Scored %s: novelty=%.2f freq=%.2f impact=%.2f src=%.2f → final=%.4f",
            insight.insight_id, novelty, frequency, impact, source_weight, final.final_score,
        )
        return final

    def score_batch(self, insights: List[Insight]) -> List[Score]:
        """Score all insights in a batch, using the batch itself as context."""
        return [self.score(ins, insights) for ins in insights]

    # ── Novelty ───────────────────────────────

    def _compute_novelty(self, insight: Insight) -> float:
        """
        Novelty = 1.0 if this is the first time we see this change type
        for this company. Decays with each subsequent occurrence.

        Formula: 1.0 / occurrence_count
        """
        company = insight.company.lower()

        if company not in self._history:
            self._history[company] = Counter()

        self._history[company][insight.type] += 1
        count = self._history[company][insight.type]

        if count == 1:
            return 1.0
        else:
            # Decay: 1/count, but floor at 0.1
            return max(round(1.0 / count, 2), 0.1)

    # ── Frequency ─────────────────────────────

    def _compute_frequency(self, insight: Insight, all_insights: List[Insight]) -> float:
        """
        Frequency = how many distinct competitors have the same change type.
        Normalized: competitor_count / total_unique_competitors.

        Higher frequency → more competitors are making similar moves → bigger trend signal.
        """
        if not all_insights:
            return 0.0

        # Unique competitors across all insights
        all_companies = set(i.company.lower() for i in all_insights)
        total_companies = len(all_companies)

        if total_companies <= 1:
            return 0.0

        # Companies with the same type of change
        matching_companies = set(
            i.company.lower()
            for i in all_insights
            if i.type == insight.type and i.company.lower() != insight.company.lower()
        )

        # Normalize: how many OTHER companies have this pattern
        return round(len(matching_companies) / (total_companies - 1), 2) if total_companies > 1 else 0.0

    # ── Impact ────────────────────────────────

    def _compute_impact(self, insight: Insight) -> float:
        """
        Impact is keyword-based:
          - HIGH keywords (AI, enterprise, etc.)    → 0.8 - 1.0
          - MEDIUM keywords (API, security, etc.)   → 0.5 - 0.7
          - LOW keywords (UI, minor, wording, etc.) → 0.1 - 0.3
          - No match                                → 0.5 (neutral)
        """
        text = insight.insight.lower()

        # Also consider the evidence text
        for ev in insight.evidence:
            text += f" {ev.before.lower()} {ev.after.lower()}"

        high_hits = sum(1 for kw in HIGH_IMPACT_KEYWORDS if kw in text)
        medium_hits = sum(1 for kw in MEDIUM_IMPACT_KEYWORDS if kw in text)
        low_hits = sum(1 for kw in LOW_IMPACT_KEYWORDS if kw in text)

        total_hits = high_hits + medium_hits + low_hits

        if total_hits == 0:
            return 0.5  # neutral

        # Weighted average of keyword categories
        weighted = (high_hits * 0.9 + medium_hits * 0.6 + low_hits * 0.2) / total_hits
        return round(min(weighted, 1.0), 2)

    # ── Source Weight ─────────────────────────

    def _compute_source_weight(self, insight: Insight) -> float:
        """
        Uses the SOURCE_WEIGHTS mapping to assign a reliability score.
        Falls back to 0.5 for unknown source types.
        """
        source_key = insight.source_type.value.lower()
        weight = SOURCE_WEIGHTS.get(source_key, 0.5)
        return weight

    # ── Reset ─────────────────────────────────

    def reset_history(self):
        """Clear the novelty tracking history."""
        self._history.clear()
        logger.info("Scoring history cleared")


# ──────────────────────────────────────────────
#  Quick Test
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import json
    from datetime import datetime, UTC
    from backend.analysis.models import Evidence

    engine = ScoringEngine()

    # Simulate multiple insights across competitors
    insights = [
        Insight(
            company="Notion",
            type=InsightType.POSITIONING_SHIFT,
            insight="Notion is repositioning from a simple workspace to an AI-powered workspace for every team",
            evidence=[Evidence(
                before="Simple workspace for notes and docs",
                after="AI-powered workspace for every team",
                url="https://notion.so",
                timestamp=datetime.now(UTC),
            )],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Notion",
            type=InsightType.PRICING_CHANGE,
            insight="Notion increased pricing from $8/month to $10/month per member",
            evidence=[Evidence(
                before="$8/month per member",
                after="$10/month per member",
                url="https://notion.so/pricing",
                timestamp=datetime.now(UTC),
            )],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Coda",
            type=InsightType.POSITIONING_SHIFT,
            insight="Coda is pivoting to an AI-first document platform for enterprise teams",
            evidence=[Evidence(
                before="All-in-one doc",
                after="AI-first doc platform for enterprise",
                url="https://coda.io",
                timestamp=datetime.now(UTC),
            )],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="ClickUp",
            type=InsightType.FEATURE_CHANGE,
            insight="ClickUp added minor UI polish and button wording updates",
            evidence=[Evidence(
                before="View tasks",
                after="View all tasks",
                url="https://clickup.com",
                timestamp=datetime.now(UTC),
            )],
            source_type=SourceType.REDDIT,
        ),
    ]

    print("=" * 70)
    print("SCORING ENGINE TEST — 4 insights across 3 competitors")
    print("=" * 70)

    scores = engine.score_batch(insights)

    for ins, score in zip(insights, scores):
        print(f"\n📊 {ins.company} | {ins.type.value}")
        print(f"   Insight: {ins.insight[:70]}...")
        print(f"   Novelty:       {score.novelty}")
        print(f"   Frequency:     {score.frequency}")
        print(f"   Impact:        {score.impact}")
        print(f"   Source Weight:  {score.source_weight}")
        print(f"   ✨ FINAL SCORE: {score.final_score}")

    print("\n" + "=" * 70)
    print("RANKING (highest score first):")
    print("=" * 70)
    ranked = sorted(zip(insights, scores), key=lambda x: x[1].final_score, reverse=True)
    for rank, (ins, score) in enumerate(ranked, 1):
        print(f"  #{rank}  [{score.final_score:.4f}]  {ins.company} — {ins.type.value}")
