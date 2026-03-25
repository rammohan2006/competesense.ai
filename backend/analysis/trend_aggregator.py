"""
Trend Aggregation Module (Submodule 3)

Groups insights by thematic clusters using keyword matching,
counts frequency across competitors, and identifies dominant trends.

Usage:
    aggregator = TrendAggregator()
    trends = aggregator.aggregate(insights)
"""

import logging
from datetime import datetime, UTC
from typing import Dict, List, Set, Tuple
from collections import defaultdict

from backend.analysis.models import (
    Insight,
    TrendPattern,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Theme Keyword Clusters
# ──────────────────────────────────────────────

THEME_CLUSTERS: Dict[str, List[str]] = {
    "AI adoption": [
        "ai", "artificial intelligence", "machine learning", "ml",
        "gpt", "llm", "copilot", "ai-powered", "ai-first",
        "generative", "neural", "deep learning", "automation",
    ],
    "Pricing strategy": [
        "price", "pricing", "cost", "plan", "tier", "free",
        "discount", "annual", "monthly", "subscription",
        "freemium", "billing", "revenue", "per seat", "per member",
    ],
    "Enterprise expansion": [
        "enterprise", "sso", "soc2", "compliance", "admin",
        "governance", "audit", "roles", "permissions",
        "security", "on-premise", "self-hosted", "sla",
    ],
    "Platform integration": [
        "integration", "api", "plugin", "marketplace",
        "webhook", "connector", "ecosystem", "zapier",
        "slack", "github", "jira", "oauth", "sdk",
    ],
    "Simplification / UX": [
        "simple", "simplicity", "easy", "intuitive",
        "user-friendly", "minimal", "clean", "onboarding",
        "ui", "ux", "redesign", "streamline",
    ],
    "Collaboration focus": [
        "team", "collaboration", "workspace", "real-time",
        "multiplayer", "share", "comment", "co-edit",
        "together", "social", "community",
    ],
    "Performance / Speed": [
        "fast", "speed", "performance", "latency",
        "scalable", "scale", "uptime", "reliable",
        "infrastructure", "edge", "cdn", "optimize",
    ],
    "Mobile / Cross-platform": [
        "mobile", "ios", "android", "app", "tablet",
        "responsive", "cross-platform", "pwa", "native",
    ],
}


# ──────────────────────────────────────────────
#  Trend Aggregator
# ──────────────────────────────────────────────

class TrendAggregator:
    """
    Groups insights into thematic trends using keyword clustering.
    No ML required — uses a configurable keyword-to-theme mapping.
    """

    def __init__(self, theme_clusters: Dict[str, List[str]] = None):
        self.themes = theme_clusters or THEME_CLUSTERS

    # ── Public API ────────────────────────────

    def aggregate(self, insights: List[Insight]) -> List[TrendPattern]:
        """
        Aggregate insights into trend patterns.

        Args:
            insights: List of Insight objects from the extraction layer

        Returns:
            List of TrendPattern objects sorted by strength (descending)
        """
        if not insights:
            return []

        # Step 1: Classify each insight into themes
        theme_map: Dict[str, List[Insight]] = defaultdict(list)

        for insight in insights:
            matched_themes = self._classify(insight)
            for theme in matched_themes:
                theme_map[theme].append(insight)

        # Step 2: Build TrendPattern objects
        trends = []
        total_insights = len(insights)

        for theme_name, matched_insights in theme_map.items():
            # Unique companies in this trend
            companies: Set[str] = set(i.company for i in matched_insights)
            insight_ids = list(set(i.insight_id for i in matched_insights))

            # Timestamps
            timestamps = [
                ev.timestamp
                for i in matched_insights
                for ev in i.evidence
            ]
            first_seen = min(timestamps) if timestamps else datetime.now(UTC)
            last_seen = max(timestamps) if timestamps else datetime.now(UTC)

            # Strength = normalized frequency (how many insights match / total)
            strength = round(len(matched_insights) / total_insights, 2)

            trend = TrendPattern(
                pattern=theme_name,
                insight_ids=insight_ids,
                strength=min(strength, 1.0),
                first_seen=first_seen,
                last_seen=last_seen,
            )
            trends.append(trend)

            logger.info(
                "Trend '%s': %d insights, %d companies, strength=%.2f",
                theme_name, len(matched_insights), len(companies), strength,
            )

        # Sort by strength descending
        trends.sort(key=lambda t: t.strength, reverse=True)
        return trends

    def get_dominant_trends(
        self, insights: List[Insight], top_n: int = 3
    ) -> List[TrendPattern]:
        """Return only the top N strongest trends."""
        all_trends = self.aggregate(insights)
        return all_trends[:top_n]

    def get_companies_for_trend(
        self, trend: TrendPattern, insights: List[Insight]
    ) -> List[str]:
        """Return the list of unique companies contributing to a trend."""
        return list(set(
            i.company for i in insights if i.insight_id in trend.insight_ids
        ))

    # ── Classification ────────────────────────

    def _classify(self, insight: Insight) -> List[str]:
        """Match an insight to one or more theme clusters via keyword hits."""
        # Build searchable text from insight + evidence
        text = insight.insight.lower()
        for ev in insight.evidence:
            text += f" {ev.before.lower()} {ev.after.lower()}"

        matched: List[Tuple[str, int]] = []

        for theme_name, keywords in self.themes.items():
            hits = sum(1 for kw in keywords if kw in text)
            if hits > 0:
                matched.append((theme_name, hits))

        if not matched:
            # Fallback: classify under a generic theme based on insight type
            fallback = insight.type.value.replace("_", " ").title()
            return [fallback]

        # Return themes sorted by hit count (strongest first)
        matched.sort(key=lambda x: x[1], reverse=True)
        return [name for name, _ in matched]


# ──────────────────────────────────────────────
#  Quick Test
# ──────────────────────────────────────────────

if __name__ == "__main__":
    import json
    from backend.analysis.models import Evidence, InsightType, SourceType

    aggregator = TrendAggregator()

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
            insight="ClickUp launched a new AI assistant and Slack integration for collaboration",
            evidence=[Evidence(before="No AI features", after="AI assistant + Slack integration", url="https://clickup.com", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Notion",
            type=InsightType.PRICING_CHANGE,
            insight="Notion raised their pricing tier from $8/month to $10/month per seat",
            evidence=[Evidence(before="$8/month", after="$10/month per seat", url="https://notion.so/pricing", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
        Insight(
            company="Monday",
            type=InsightType.FEATURE_CHANGE,
            insight="Monday.com added enterprise SSO and compliance (SOC2) features",
            evidence=[Evidence(before="Basic auth", after="SSO + SOC2 compliance", url="https://monday.com", timestamp=datetime.now(UTC))],
            source_type=SourceType.WEBSITE,
        ),
    ]

    print("=" * 70)
    print("TREND AGGREGATION TEST — 5 insights across 4 competitors")
    print("=" * 70)

    trends = aggregator.aggregate(insights)

    for trend in trends:
        companies = aggregator.get_companies_for_trend(trend, insights)
        print(f"\n📈 Trend: {trend.pattern}")
        print(f"   Frequency: {len(trend.insight_ids)} insights")
        print(f"   Companies: {companies}")
        print(f"   Strength:  {trend.strength}")

    print("\n" + "=" * 70)
    print("TOP 3 DOMINANT TRENDS:")
    print("=" * 70)
    for i, t in enumerate(aggregator.get_dominant_trends(insights, top_n=3), 1):
        companies = aggregator.get_companies_for_trend(t, insights)
        print(f"  #{i}  [{t.strength}]  {t.pattern} → {companies}")
