"""
Prediction Engine (Submodule 4)

Generates future signal predictions from observed trends.
Uses rule-based logic with optional LLM refinement.

Usage:
    engine = PredictionEngine()
    predictions = engine.predict(trends, insights)
"""

import json
import logging
import os
import asyncio
from datetime import datetime, UTC
from typing import Dict, List, Optional, Tuple

from backend.analysis.models import (
    Insight,
    TrendPattern,
    Prediction,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Rule-Based Prediction Templates
# ──────────────────────────────────────────────

PREDICTION_RULES: Dict[str, Dict] = {
    "AI adoption": {
        "predictions": [
            {
                "signal": "AI capabilities will become a baseline expectation across all productivity tools within the next 12 months",
                "confidence": 0.85,
                "timeframe": "next 12 months",
            },
            {
                "signal": "Companies without AI features will face significant competitive disadvantage and market share erosion",
                "confidence": 0.75,
                "timeframe": "next 6-12 months",
            },
        ],
        "strength_threshold": 0.2,
    },
    "Pricing strategy": {
        "predictions": [
            {
                "signal": "Industry-wide price increases are likely as companies transition to AI-enhanced tiers with higher COGS",
                "confidence": 0.70,
                "timeframe": "next 6 months",
            },
            {
                "signal": "Expect emergence of new premium AI-powered pricing tiers across competitors",
                "confidence": 0.65,
                "timeframe": "Q3-Q4 2026",
            },
        ],
        "strength_threshold": 0.15,
    },
    "Enterprise expansion": {
        "predictions": [
            {
                "signal": "Enterprise features (SSO, compliance, audit) will become standard even in mid-market products",
                "confidence": 0.80,
                "timeframe": "next 12 months",
            },
            {
                "signal": "Competitors will aggressively pursue enterprise deals with dedicated sales teams and custom SLAs",
                "confidence": 0.70,
                "timeframe": "next 6-9 months",
            },
        ],
        "strength_threshold": 0.15,
    },
    "Platform integration": {
        "predictions": [
            {
                "signal": "API-first architecture and marketplace ecosystems will become key competitive differentiators",
                "confidence": 0.75,
                "timeframe": "next 12 months",
            },
        ],
        "strength_threshold": 0.2,
    },
    "Simplification / UX": {
        "predictions": [
            {
                "signal": "Competitors will invest heavily in onboarding simplification to reduce churn and improve activation rates",
                "confidence": 0.65,
                "timeframe": "next 6 months",
            },
        ],
        "strength_threshold": 0.1,
    },
    "Collaboration focus": {
        "predictions": [
            {
                "signal": "Real-time multiplayer collaboration will become table stakes for productivity tools",
                "confidence": 0.80,
                "timeframe": "next 12 months",
            },
        ],
        "strength_threshold": 0.15,
    },
    "Performance / Speed": {
        "predictions": [
            {
                "signal": "Performance and latency will become a primary marketing differentiator as AI workloads increase",
                "confidence": 0.60,
                "timeframe": "next 12-18 months",
            },
        ],
        "strength_threshold": 0.1,
    },
    "Mobile / Cross-platform": {
        "predictions": [
            {
                "signal": "Mobile-first design will become critical as remote/hybrid work patterns shift towards mobile usage",
                "confidence": 0.55,
                "timeframe": "next 12 months",
            },
        ],
        "strength_threshold": 0.1,
    },
}


# ──────────────────────────────────────────────
#  Prediction Engine
# ──────────────────────────────────────────────

class PredictionEngine:
    """
    Generates strategic predictions from aggregated trend patterns.

    Supports:
      - Rule-based predictions from a template library
      - Optional LLM refinement for more nuanced predictions
    """

    def __init__(self):
        self.rules = PREDICTION_RULES
        self._llm = None  # Lazy init

    # ── Public API ────────────────────────────

    async def predict(
        self,
        trends: List[TrendPattern],
        insights: List[Insight],
        use_llm: bool = False,
    ) -> List[Prediction]:
        """
        Generate predictions from observed trends.

        Args:
            trends:    Aggregated trend patterns from TrendAggregator
            insights:  Original insights (for context in LLM mode)
            use_llm:   Whether to attempt LLM refinement

        Returns:
            List of Prediction objects sorted by confidence (descending)
        """
        if not trends:
            logger.info("No trends to predict from")
            return []

        predictions: List[Prediction] = []

        for trend in trends:
            # Rule-based predictions
            rule_predictions = self._rule_based_predict(trend, insights)
            predictions.extend(rule_predictions)

        # Optional LLM refinement
        if use_llm and predictions:
            predictions = await self._refine_with_llm(predictions, trends, insights)

        # Sort by confidence descending
        predictions.sort(key=lambda p: p.confidence, reverse=True)
        return predictions

    # ── Rule-Based Prediction ─────────────────

    def _rule_based_predict(
        self, trend: TrendPattern, insights: List[Insight]
    ) -> List[Prediction]:
        """Generate predictions using the rule template library."""
        predictions = []

        rule = self.rules.get(trend.pattern)

        if rule:
            # Only generate predictions if trend strength exceeds threshold
            if trend.strength < rule["strength_threshold"]:
                logger.info(
                    "Trend '%s' strength %.2f below threshold %.2f — skipping",
                    trend.pattern, trend.strength, rule["strength_threshold"],
                )
                return []

            for template in rule["predictions"]:
                # Adjust confidence based on trend strength
                adjusted_confidence = round(
                    template["confidence"] * min(trend.strength * 2, 1.0), 2
                )
                adjusted_confidence = min(adjusted_confidence, 0.95)

                pred = Prediction(
                    signal=template["signal"],
                    confidence=adjusted_confidence,
                    based_on_trends=[trend.trend_id],
                    predicted_timeframe=template.get("timeframe"),
                )
                predictions.append(pred)

                logger.info(
                    "Prediction [%.2f]: %s",
                    adjusted_confidence, template["signal"][:70],
                )

        else:
            # Generate a generic prediction for unmatched trends
            pred = self._generic_prediction(trend, insights)
            if pred:
                predictions.append(pred)

        return predictions

    def _generic_prediction(
        self, trend: TrendPattern, insights: List[Insight]
    ) -> Optional[Prediction]:
        """Generate a generic prediction when no rule template matches."""
        # Find companies involved
        companies = set()
        for ins in insights:
            if ins.insight_id in trend.insight_ids:
                companies.add(ins.company)

        company_list = ", ".join(sorted(companies))

        return Prediction(
            signal=(
                f"The '{trend.pattern}' trend observed across {company_list} "
                f"is likely to intensify, potentially becoming an industry standard "
                f"within the next 12 months."
            ),
            confidence=round(trend.strength * 0.6, 2),
            based_on_trends=[trend.trend_id],
            predicted_timeframe="next 12 months",
        )

    # ── LLM Refinement ────────────────────────

    async def _refine_with_llm(
        self,
        predictions: List[Prediction],
        trends: List[TrendPattern],
        insights: List[Insight],
    ) -> List[Prediction]:
        """
        Optionally refine predictions with LLM for more nuanced signals.
        Requires OPENAI_API_KEY or GROQ_API_KEY in environment.
        """
        try:
            from backend.analysis.insight_extractor import LLMClient

            if self._llm is None:
                self._llm = LLMClient()

            if not self._llm.is_available:
                logger.info("No LLM available — returning rule-based predictions as-is")
                return predictions

            # Build context
            trends_summary = "\n".join(
                f"- {t.pattern} (strength: {t.strength}, insights: {len(t.insight_ids)})"
                for t in trends
            )
            predictions_summary = "\n".join(
                f"- [{p.confidence}] {p.signal}" for p in predictions
            )

            prompt = f"""You are a senior market strategist. Review these competitive trends and initial predictions, then refine them.

OBSERVED TRENDS:
{trends_summary}

INITIAL PREDICTIONS:
{predictions_summary}

For each prediction, either:
1. Confirm it and keep the confidence level
2. Refine the wording to be more specific and actionable
3. Adjust the confidence level based on the trend data

Return a JSON array of refined predictions:
[{{"signal": "...", "confidence": 0.XX, "timeframe": "..."}}]

Return ONLY the JSON array. No extra text."""

            raw = self._llm.chat(
                system="You are a market intelligence expert. Return only valid JSON.",
                user=prompt,
                temperature=0.3,
            )

            # Parse and merge
            refined = self._parse_llm_refinements(raw, predictions, trends)
            if refined:
                return refined

        except Exception as e:
            logger.warning("LLM refinement failed: %s — using rule-based predictions", e)

        return predictions

    def _parse_llm_refinements(
        self,
        raw: str,
        original: List[Prediction],
        trends: List[TrendPattern],
    ) -> Optional[List[Prediction]]:
        """Parse LLM-refined predictions."""
        try:
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]

            data = json.loads(cleaned.strip())

            if not isinstance(data, list):
                return None

            trend_ids = [t.trend_id for t in trends]

            refined = []
            for item in data:
                refined.append(Prediction(
                    signal=item.get("signal", "Refined prediction"),
                    confidence=min(float(item.get("confidence", 0.5)), 0.95),
                    based_on_trends=trend_ids,
                    predicted_timeframe=item.get("timeframe"),
                ))
            return refined

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse LLM refinements: %s", e)
            return None


# ──────────────────────────────────────────────
#  Quick Test
# ──────────────────────────────────────────────

async def _test():
    from backend.analysis.models import Evidence, InsightType, SourceType
    from backend.analysis.trend_aggregator import TrendAggregator

    # Step 1: Create sample insights
    insights = [
        Insight(
            company="Notion",
            type=InsightType.POSITIONING_SHIFT,
            insight="Notion is repositioning to an AI-powered workspace for every team",
            evidence=[Evidence(before="Simple workspace", after="AI-powered workspace", url="https://notion.so", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Coda",
            type=InsightType.POSITIONING_SHIFT,
            insight="Coda is pivoting to an AI-first document platform for enterprise teams",
            evidence=[Evidence(before="All-in-one doc", after="AI-first enterprise doc", url="https://coda.io", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="ClickUp",
            type=InsightType.FEATURE_CHANGE,
            insight="ClickUp launched a new AI assistant and Slack integration",
            evidence=[Evidence(before="No AI", after="AI assistant + Slack integration", url="https://clickup.com", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Notion",
            type=InsightType.PRICING_CHANGE,
            insight="Notion raised pricing from $8/month to $10/month per seat",
            evidence=[Evidence(before="$8/month", after="$10/month per seat", url="https://notion.so/pricing", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Monday",
            type=InsightType.FEATURE_CHANGE,
            insight="Monday.com added enterprise SSO and SOC2 compliance features",
            evidence=[Evidence(before="Basic auth", after="SSO + SOC2 compliance", url="https://monday.com", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
    ]

    # Step 2: Aggregate trends
    aggregator = TrendAggregator()
    trends = aggregator.aggregate(insights)

    print("=" * 70)
    print("PREDICTION ENGINE TEST")
    print("=" * 70)
    print(f"\nInput: {len(insights)} insights → {len(trends)} trends")

    # Step 3: Generate predictions
    engine = PredictionEngine()
    predictions = await engine.predict(trends, insights, use_llm=False)

    print(f"Output: {len(predictions)} predictions\n")

    for i, pred in enumerate(predictions, 1):
        print(f"🔮 #{i}  [confidence: {pred.confidence}]")
        print(f"   Signal: {pred.signal}")
        print(f"   Timeframe: {pred.predicted_timeframe}")
        print(f"   Based on: {pred.based_on_trends}")
        print()


if __name__ == "__main__":
    asyncio.run(_test())
