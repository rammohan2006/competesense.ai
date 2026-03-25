"""
Analysis Pipeline Orchestrator

Runs the full 5-submodule pipeline:
  Scrape → Extract → Score → Aggregate → Predict → Recommend

Returns a unified AnalysisReport for the dashboard.
"""

import logging
from datetime import datetime, UTC
from typing import List

from backend.ingestion.scraper import DetailedCompetitorScraper
from backend.analysis.models import (
    AnalysisReport,
    AnalysisRequest,
    Change,
    ChangeSet,
    CompetitorInput,
    Evidence,
    Insight,
    InsightType,
    PredictionOutput,
    RecommendationOutput,
    ScoredInsight,
    SourceType,
    TrendOutput,
)
from backend.analysis.insight_extractor import InsightExtractor
from backend.analysis.scoring_engine import ScoringEngine
from backend.analysis.trend_aggregator import TrendAggregator
from backend.analysis.prediction_engine import PredictionEngine
from backend.analysis.recommendation_engine import RecommendationEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AnalysisPipeline:
    """Orchestrates all analysis submodules into a single pipeline run."""

    def __init__(self):
        self.scraper = DetailedCompetitorScraper()
        self.extractor = InsightExtractor()
        self.scorer = ScoringEngine()
        self.aggregator = TrendAggregator()
        self.predictor = PredictionEngine()
        self.recommender = RecommendationEngine()

    async def run(self, request: AnalysisRequest) -> AnalysisReport:
        """
        Run the complete analysis pipeline.

        1. Scrape each competitor URL
        2. Build change sets from scraped data
        3. Extract insights
        4. Score insights
        5. Aggregate trends
        6. Generate predictions
        7. Generate recommendations
        """
        logger.info("Pipeline starting for '%s' vs %d competitors",
                     request.my_company, len(request.competitors))

        all_insights: List[Insight] = []

        # ── Step 1 & 2: Scrape and build change sets ──
        for comp in request.competitors:
            logger.info("Scraping competitor: %s (%s)", comp.name, comp.url)
            try:
                scraped = await self.scraper.scrape_detailed(comp.url)

                # Build changes from scraped sections
                changes = self._build_changes(comp, scraped)

                if changes:
                    change_set = ChangeSet(
                        company=comp.name,
                        changes=changes,
                        source_type=SourceType.WEBSITE,
                    )

                    # ── Step 3: Extract insights ──
                    insights = await self.extractor.extract(change_set)
                    all_insights.extend(insights)
                    logger.info("Extracted %d insights for %s", len(insights), comp.name)
                else:
                    logger.warning("No actionable changes found for %s", comp.name)

            except Exception as e:
                logger.error("Failed to process %s: %s", comp.name, str(e))
                continue

        if not all_insights:
            logger.warning("No insights extracted — returning empty report")
            return AnalysisReport(
                my_company=request.my_company,
                competitors_analyzed=[c.name for c in request.competitors],
                insights=[], trends=[], predictions=[],
                recommendations=[], timestamp=datetime.now(UTC),
            )

        # ── Step 4: Score insights ──
        scores = self.scorer.score_batch(all_insights)

        # ── Step 5: Aggregate trends ──
        trends = self.aggregator.aggregate(all_insights)

        # ── Step 6: Generate predictions ──
        predictions = await self.predictor.predict(trends, all_insights)

        # ── Step 7: Generate recommendations ──
        recommendations = await self.recommender.generate(
            all_insights, predictions, scores
        )

        # ── Build report ──
        report = AnalysisReport(
            my_company=request.my_company,
            competitors_analyzed=[c.name for c in request.competitors],
            insights=[
                ScoredInsight(
                    insight_id=ins.insight_id,
                    company=ins.company,
                    type=ins.type.value,
                    insight=ins.insight,
                    evidence=ins.evidence,
                    novelty=sc.novelty,
                    frequency=sc.frequency,
                    impact=sc.impact,
                    source_weight=sc.source_weight,
                    final_score=sc.final_score,
                )
                for ins, sc in zip(all_insights, scores)
            ],
            trends=[
                TrendOutput(
                    trend_id=t.trend_id,
                    pattern=t.pattern,
                    strength=t.strength,
                    companies=self.aggregator.get_companies_for_trend(t, all_insights),
                    insight_count=len(t.insight_ids),
                )
                for t in trends
            ],
            predictions=[
                PredictionOutput(
                    prediction_id=p.prediction_id,
                    signal=p.signal,
                    confidence=p.confidence,
                    timeframe=p.predicted_timeframe,
                )
                for p in predictions
            ],
            recommendations=[
                RecommendationOutput(
                    recommendation_id=r.recommendation_id,
                    recommendation=r.recommendation,
                    reason=r.reason,
                    based_on=r.based_on,
                    priority=r.priority,
                )
                for r in recommendations
            ],
            timestamp=datetime.now(UTC),
        )

        logger.info(
            "Pipeline complete: %d insights, %d trends, %d predictions, %d recommendations",
            len(report.insights), len(report.trends),
            len(report.predictions), len(report.recommendations),
        )
        return report

    async def close(self):
        """Clean up resources."""
        await self.scraper.close_browser()

    def _build_changes(self, comp: CompetitorInput, scraped) -> List[Change]:
        """Convert scraped website data into Change objects for analysis."""
        changes = []
        now = datetime.now(UTC)

        # Headline as a positioning signal
        headlines = scraped.sections.headline if scraped.sections else []
        if headlines:
            changes.append(Change(
                before=f"{comp.name} previous messaging",
                after=headlines[0],
                url=comp.url,
                timestamp=now,
            ))

        # Value props as feature/positioning signals
        value_props = scraped.sections.value_props if scraped.sections else []
        if value_props:
            changes.append(Change(
                before=f"{comp.name} previous value proposition",
                after="; ".join(value_props[:5]),
                url=comp.url,
                timestamp=now,
            ))

        # Features
        features = scraped.sections.features if scraped.sections else []
        if features:
            changes.append(Change(
                before=f"{comp.name} previous feature set",
                after="; ".join(features[:10]),
                url=comp.url,
                timestamp=now,
            ))

        # Pricing
        pricing = scraped.sections.pricing if scraped.sections else []
        if pricing:
            pricing_text = "; ".join(
                f"{p.plan}: {p.price}" for p in pricing[:5]
            )
            changes.append(Change(
                before=f"{comp.name} previous pricing",
                after=pricing_text,
                url=comp.url,
                timestamp=now,
            ))

        return changes
