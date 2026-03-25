"""
Recommendation Engine (Submodule 5 — Final Output)

Generates actionable, evidence-backed strategic recommendations
from insights and predictions using LLM or rule-based logic.

Usage:
    engine = RecommendationEngine()
    recs = await engine.generate(insights, predictions, scores)
"""

import json
import logging
import asyncio
from datetime import datetime, UTC
from typing import Dict, List, Optional, Tuple

from backend.analysis.models import (
    Insight,
    InsightType,
    Prediction,
    Recommendation,
    Score,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Rule-Based Recommendation Templates
# ──────────────────────────────────────────────

RECOMMENDATION_TEMPLATES: Dict[str, List[Dict]] = {
    InsightType.POSITIONING_SHIFT.value: [
        {
            "template": "Conduct a positioning audit and update your messaging to address {company}'s shift towards {keyword}. Ensure your value proposition clearly differentiates against this new positioning.",
            "reason": "{company} has repositioned from '{before}' to '{after}', signaling a strategic pivot. Failing to respond may cede narrative control in the market.",
            "keywords": ["ai", "enterprise", "platform", "automation"],
        },
        {
            "template": "Launch a targeted content campaign highlighting your {keyword} capabilities to counter {company}'s repositioning. Focus on concrete use cases and customer success stories.",
            "reason": "With {company} moving aggressively into {keyword} positioning, proactive thought leadership is critical to maintaining market perception.",
            "keywords": ["ai", "collaboration", "workspace"],
        },
    ],
    InsightType.PRICING_CHANGE.value: [
        {
            "template": "Review your pricing structure in light of {company}'s change from {before} to {after}. Consider whether to match, undercut, or differentiate on value rather than price.",
            "reason": "{company}'s pricing shift from '{before}' to '{after}' creates a market opportunity — either through competitive pricing or by emphasizing superior value at current rates.",
            "keywords": ["price", "plan", "tier", "month", "seat"],
        },
        {
            "template": "Prepare sales enablement materials highlighting your pricing advantages relative to {company}'s new {after} model. Equip your team with competitive battle cards.",
            "reason": "Price-sensitive prospects evaluating {company}'s new pricing ({after}) may be receptive to competitive alternatives with clearer ROI.",
            "keywords": ["price", "cost", "increase"],
        },
    ],
    InsightType.FEATURE_CHANGE.value: [
        {
            "template": "Accelerate development of your {keyword} capabilities to maintain feature parity with {company}. Prioritize features that directly address customer churn risk.",
            "reason": "{company}'s launch of '{after}' raises the feature baseline in the market. Customers will expect comparable capabilities from all vendors.",
            "keywords": ["ai", "integration", "api", "security", "analytics"],
        },
        {
            "template": "Differentiate by going deeper on {keyword} rather than matching {company}'s breadth. Focus on solving specific pain points that {company}'s feature doesn't address.",
            "reason": "Rather than playing catch-up with {company}'s '{after}', create competitive advantage through depth and quality of implementation.",
            "keywords": ["feature", "launch", "assistant", "tool"],
        },
    ],
}


# ──────────────────────────────────────────────
#  LLM Prompt for Recommendation Generation
# ──────────────────────────────────────────────

LLM_SYSTEM_PROMPT = """You are a world-class competitive strategy advisor.

Given competitive insights and future predictions, generate actionable strategic recommendations.

RULES:
1. Each recommendation must be ACTIONABLE — it should clearly state WHAT to do.
2. Each recommendation must include REASONING — explain WHY this matters strategically.
3. Each recommendation must reference specific EVIDENCE — cite the insight IDs that support it.
4. Be CONCISE and STRATEGIC — avoid vague advice like "monitor the market".
5. Prioritize recommendations by urgency and impact.

OUTPUT FORMAT (strict JSON array, no markdown):
[
  {
    "recommendation": "Clear, actionable recommendation...",
    "reason": "Strategic reasoning with evidence...",
    "based_on": ["ins_xxx", "ins_yyy"]
  }
]

Return ONLY the JSON array. No extra text."""


# ──────────────────────────────────────────────
#  Recommendation Engine
# ──────────────────────────────────────────────

class RecommendationEngine:
    """
    Generates strategic recommendations from insights and predictions.

    Supports:
      - LLM-powered generation (OpenAI / Groq)
      - Rule-based fallback using template library
    """

    def __init__(self):
        self._llm = None  # Lazy init

    # ── Public API ────────────────────────────

    async def generate(
        self,
        insights: List[Insight],
        predictions: List[Prediction],
        scores: Optional[List[Score]] = None,
    ) -> List[Recommendation]:
        """
        Generate recommendations from insights and predictions.

        Args:
            insights:    Extracted insights from competitors
            predictions: Future signals from the prediction engine
            scores:      Optional scores for priority ranking

        Returns:
            List of Recommendation objects sorted by priority
        """
        if not insights:
            logger.info("No insights to generate recommendations from")
            return []

        # Build score lookup
        score_map: Dict[str, float] = {}
        if scores:
            score_map = {s.insight_id: s.final_score for s in scores}

        # Try LLM first, fallback to rules
        recommendations = await self._generate_llm(insights, predictions, score_map)

        if not recommendations:
            logger.info("Using rule-based recommendation generation")
            recommendations = self._generate_rules(insights, predictions, score_map)

        # Sort by priority descending
        recommendations.sort(key=lambda r: r.priority, reverse=True)
        return recommendations

    # ── LLM-Powered Generation ────────────────

    async def _generate_llm(
        self,
        insights: List[Insight],
        predictions: List[Prediction],
        score_map: Dict[str, float],
    ) -> List[Recommendation]:
        """Generate recommendations using LLM."""
        try:
            from backend.analysis.insight_extractor import LLMClient

            if self._llm is None:
                self._llm = LLMClient()

            if not self._llm.is_available:
                return []

            # Build context
            insights_context = "\n".join(
                f"- [{i.insight_id}] {i.company} ({i.type.value}): {i.insight}"
                for i in insights
            )
            predictions_context = "\n".join(
                f"- [{p.confidence}] {p.signal}"
                for p in predictions[:5]  # top 5 predictions
            )

            user_prompt = f"""Generate strategic recommendations based on:

COMPETITIVE INSIGHTS:
{insights_context}

MARKET PREDICTIONS:
{predictions_context}

Generate 3-5 actionable recommendations. Reference specific insight IDs."""

            raw = self._llm.chat(
                system=LLM_SYSTEM_PROMPT,
                user=user_prompt,
                temperature=0.3,
            )

            return self._parse_llm_response(raw, insights, score_map)

        except Exception as e:
            logger.warning("LLM recommendation generation failed: %s", e)
            return []

    def _parse_llm_response(
        self,
        raw: str,
        insights: List[Insight],
        score_map: Dict[str, float],
    ) -> List[Recommendation]:
        """Parse LLM JSON response into Recommendation objects."""
        try:
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]

            data = json.loads(cleaned.strip())
            if not isinstance(data, list):
                return []

            valid_ids = {i.insight_id for i in insights}
            recommendations = []

            for item in data:
                based_on = item.get("based_on", [])
                # Validate insight IDs
                validated_ids = [bid for bid in based_on if bid in valid_ids]
                if not validated_ids:
                    validated_ids = [insights[0].insight_id]

                # Calculate priority from referenced insight scores
                priority = self._calc_priority(validated_ids, score_map)

                recommendations.append(Recommendation(
                    recommendation=item.get("recommendation", ""),
                    reason=item.get("reason", ""),
                    based_on=validated_ids,
                    priority=priority,
                ))

            return recommendations

        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse LLM recommendations: %s", e)
            return []

    # ── Rule-Based Generation ─────────────────

    def _generate_rules(
        self,
        insights: List[Insight],
        predictions: List[Prediction],
        score_map: Dict[str, float],
    ) -> List[Recommendation]:
        """Generate recommendations using template matching."""
        recommendations = []
        seen_templates: set = set()

        # Sort insights by score (highest first)
        sorted_insights = sorted(
            insights,
            key=lambda i: score_map.get(i.insight_id, 0.5),
            reverse=True,
        )

        for insight in sorted_insights:
            templates = RECOMMENDATION_TEMPLATES.get(insight.type.value, [])

            for tmpl in templates:
                # Check if keywords match
                text = insight.insight.lower()
                for ev in insight.evidence:
                    text += f" {ev.before.lower()} {ev.after.lower()}"

                matching_kw = [kw for kw in tmpl["keywords"] if kw in text]
                if not matching_kw:
                    continue

                # Use first matching keyword for template fill
                keyword = matching_kw[0]

                # Get evidence data
                before = insight.evidence[0].before if insight.evidence else "N/A"
                after = insight.evidence[0].after if insight.evidence else "N/A"

                # Build recommendation text
                rec_text = tmpl["template"].format(
                    company=insight.company,
                    keyword=keyword,
                    before=before,
                    after=after,
                )
                reason_text = tmpl["reason"].format(
                    company=insight.company,
                    keyword=keyword,
                    before=before,
                    after=after,
                )

                # Deduplicate by template text
                dedup_key = f"{insight.type.value}_{keyword}_{insight.company}"
                if dedup_key in seen_templates:
                    continue
                seen_templates.add(dedup_key)

                priority = self._calc_priority([insight.insight_id], score_map)

                recommendations.append(Recommendation(
                    recommendation=rec_text,
                    reason=reason_text,
                    based_on=[insight.insight_id],
                    priority=priority,
                ))

        # Add prediction-based recommendations
        for pred in predictions[:3]:  # Top 3 predictions
            if pred.confidence >= 0.7:
                # Find related insights
                related_ids = [ins.insight_id for ins in insights[:2]]

                recommendations.append(Recommendation(
                    recommendation=(
                        f"Prepare a strategic response plan for: {pred.signal}. "
                        f"Timeline: {pred.predicted_timeframe or 'next 6-12 months'}."
                    ),
                    reason=(
                        f"Market prediction with {pred.confidence:.0%} confidence indicates this shift "
                        f"is imminent. Early preparation provides first-mover advantage."
                    ),
                    based_on=related_ids,
                    priority=round(pred.confidence * 0.8, 2),
                ))

        return recommendations

    # ── Helpers ────────────────────────────────

    def _calc_priority(self, insight_ids: List[str], score_map: Dict[str, float]) -> float:
        """Calculate recommendation priority from referenced insight scores."""
        if not insight_ids or not score_map:
            return 0.5

        scores = [score_map.get(iid, 0.5) for iid in insight_ids]
        return round(sum(scores) / len(scores), 2)


# ──────────────────────────────────────────────
#  Full Pipeline Test
# ──────────────────────────────────────────────

async def _test():
    from backend.analysis.models import Evidence, SourceType
    from backend.analysis.insight_extractor import InsightExtractor
    from backend.analysis.scoring_engine import ScoringEngine
    from backend.analysis.trend_aggregator import TrendAggregator
    from backend.analysis.prediction_engine import PredictionEngine
    from backend.analysis.models import ChangeSet, Change

    print("=" * 70)
    print("🚀 FULL PIPELINE TEST — End-to-End")
    print("=" * 70)

    # ── Step 1: Input (from teammates) ────────
    change_set = ChangeSet(
        company="Notion",
        changes=[
            Change(before="Simple workspace for notes", after="AI-powered workspace for every team", url="https://notion.so", timestamp=datetime.now(UTC)),
            Change(before="$8/month per member", after="$10/month per member", url="https://notion.so/pricing", timestamp=datetime.now(UTC)),
        ],
        source_type="website",
    )

    # Competitor data
    competitor_insights = [
        Insight(
            company="Coda",
            type=InsightType.POSITIONING_SHIFT,
            insight="Coda pivoted to AI-first enterprise document platform",
            evidence=[Evidence(before="All-in-one doc", after="AI-first enterprise doc", url="https://coda.io", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Monday",
            type=InsightType.FEATURE_CHANGE,
            insight="Monday.com added enterprise SSO and SOC2 compliance",
            evidence=[Evidence(before="Basic auth", after="Enterprise SSO + SOC2", url="https://monday.com", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
    ]

    # ── Step 2: Insight Extraction ─────────
    print("\n📝 Step 1: Extracting insights...")
    extractor = InsightExtractor()
    extracted = await extractor.extract(change_set)
    all_insights = extracted + competitor_insights
    print(f"   → {len(all_insights)} total insights")

    # ── Step 3: Scoring ────────────────────
    print("\n📊 Step 2: Scoring insights...")
    scorer = ScoringEngine()
    scores = scorer.score_batch(all_insights)
    for ins, sc in zip(all_insights, scores):
        print(f"   → {ins.company} [{ins.type.value}] = {sc.final_score}")

    # ── Step 4: Trend Aggregation ──────────
    print("\n📈 Step 3: Aggregating trends...")
    aggregator = TrendAggregator()
    trends = aggregator.get_dominant_trends(all_insights, top_n=3)
    for t in trends:
        companies = aggregator.get_companies_for_trend(t, all_insights)
        print(f"   → {t.pattern} (strength={t.strength}) — {companies}")

    # ── Step 5: Predictions ────────────────
    print("\n🔮 Step 4: Generating predictions...")
    predictor = PredictionEngine()
    predictions = await predictor.predict(trends, all_insights)
    for p in predictions[:3]:
        print(f"   → [{p.confidence}] {p.signal[:80]}...")

    # ── Step 6: Recommendations ────────────
    print("\n💡 Step 5: Generating recommendations...")
    recommender = RecommendationEngine()
    recs = await recommender.generate(all_insights, predictions, scores)

    print(f"\n{'=' * 70}")
    print(f"📋 FINAL RECOMMENDATIONS ({len(recs)} total)")
    print(f"{'=' * 70}")

    for i, rec in enumerate(recs, 1):
        print(f"\n{'─' * 60}")
        print(f"  #{i}  [Priority: {rec.priority}]")
        print(f"  📌 {rec.recommendation}")
        print(f"  💬 {rec.reason}")
        print(f"  📎 Based on: {rec.based_on}")


if __name__ == "__main__":
    asyncio.run(_test())
