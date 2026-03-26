"""
Pydantic models for the Analysis & Intelligence layer.

These models define the data contracts between the 5 submodules:
  1. Insight Extraction (LLM)
  2. Scoring Engine
  3. Trend Aggregation
  4. Prediction Engine
  5. Recommendation Engine
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────
#  Enums
# ──────────────────────────────────────────────

class InsightType(str, Enum):
    POSITIONING_SHIFT = "positioning_shift"
    PRICING_CHANGE = "pricing_change"
    FEATURE_CHANGE = "feature_change"


class SourceType(str, Enum):
    WEBSITE = "website"
    REDDIT = "reddit"
    TRENDS = "trends"


# ──────────────────────────────────────────────
#  Input Models  (what you receive from teammates)
# ──────────────────────────────────────────────

class Change(BaseModel):
    """A single before/after change detected on a competitor asset."""
    before: str
    after: str
    url: str
    timestamp: datetime


class ChangeSet(BaseModel):
    """Top-level input payload from ingestion / other team members."""
    company: str
    changes: List[Change]
    source_type: SourceType


# ──────────────────────────────────────────────
#  1. Insight Model
# ──────────────────────────────────────────────

class Evidence(BaseModel):
    """One piece of evidence supporting an insight."""
    before: str
    after: str
    url: str
    timestamp: datetime


class Insight(BaseModel):
    """
    A structured insight extracted from raw competitor changes.
    Produced by the Insight Extraction (LLM) submodule.
    """
    insight_id: str = Field(default_factory=lambda: f"ins_{uuid4().hex[:8]}")
    company: str
    type: InsightType
    insight: str = Field(..., description="Human-readable insight summary")
    evidence: List[Evidence] = Field(
        ..., min_length=1,
        description="Supporting before/after evidence"
    )
    source_type: SourceType = SourceType.WEBSITE
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ──────────────────────────────────────────────
#  2. Score Model
# ──────────────────────────────────────────────

class Score(BaseModel):
    """
    Quantified importance score for an insight.
    Produced by the Scoring Engine submodule.
    """
    insight_id: str = Field(..., description="FK to the Insight being scored")
    novelty: float = Field(..., ge=0, le=1, description="How novel is this change? (0‑1)")
    frequency: float = Field(..., ge=0, le=1, description="How often does this pattern repeat? (0‑1)")
    impact: float = Field(..., ge=0, le=1, description="Estimated market impact (0‑1)")
    source_weight: float = Field(
        ..., ge=0, le=1,
        description="Reliability weight of the data source (0‑1)"
    )
    final_score: float = Field(
        ..., ge=0, le=1,
        description="Weighted composite score (0‑1)"
    )

    @classmethod
    def compute(
        cls,
        insight_id: str,
        novelty: float,
        frequency: float,
        impact: float,
        source_weight: float,
        weights: Optional[dict] = None,
    ) -> "Score":
        """
        Factory that auto-calculates final_score from the 4 dimensions.
        Default weights: novelty=0.3, frequency=0.3, impact=0.2, source_weight=0.2
        """
        w = weights or {
            "novelty": 0.30,
            "frequency": 0.30,
            "impact": 0.20,
            "source_weight": 0.20,
        }
        final = (
            novelty * w["novelty"]
            + frequency * w["frequency"]
            + impact * w["impact"]
            + source_weight * w["source_weight"]
        )
        return cls(
            insight_id=insight_id,
            novelty=novelty,
            frequency=frequency,
            impact=impact,
            source_weight=source_weight,
            final_score=round(min(final, 1.0), 4),
        )


# ──────────────────────────────────────────────
#  3. Recommendation Model
# ──────────────────────────────────────────────

class Recommendation(BaseModel):
    """
    An actionable recommendation derived from insights and predictions.
    Produced by the Recommendation Engine submodule.
    """
    recommendation_id: str = Field(default_factory=lambda: f"rec_{uuid4().hex[:8]}")
    recommendation: str = Field(..., description="Actionable recommendation text")
    reason: str = Field(..., description="Why this recommendation matters")
    based_on: List[str] = Field(
        ..., min_length=1,
        description="List of insight_ids this recommendation is derived from"
    )
    priority: float = Field(
        default=0.0, ge=0, le=1,
        description="Priority score (0‑1), derived from associated insight scores"
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ──────────────────────────────────────────────
#  Trend & Prediction Models  (for upcoming modules)
# ──────────────────────────────────────────────

class TrendPattern(BaseModel):
    """Aggregated trend observed across multiple insights."""
    trend_id: str = Field(default_factory=lambda: f"trn_{uuid4().hex[:8]}")
    pattern: str = Field(..., description="Observed trend description")
    insight_ids: List[str] = Field(
        ..., description="Insights contributing to this trend"
    )
    strength: float = Field(..., ge=0, le=1, description="Trend strength (0‑1)")
    first_seen: datetime
    last_seen: datetime


class Prediction(BaseModel):
    """Future signal predicted from observed trends."""
    prediction_id: str = Field(default_factory=lambda: f"prd_{uuid4().hex[:8]}")
    signal: str = Field(..., description="Predicted future event or shift")
    confidence: float = Field(..., ge=0, le=1, description="Confidence level (0‑1)")
    based_on_trends: List[str] = Field(
        ..., description="Trend IDs this prediction is based on"
    )
    predicted_timeframe: Optional[str] = Field(
        None, description="e.g. 'Q2 2026', 'next 30 days'"
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ──────────────────────────────────────────────
#  API Input Models
# ──────────────────────────────────────────────

class CompetitorInput(BaseModel):
    """A competitor to analyze."""
    name: str
    url: str


class AnalysisRequest(BaseModel):
    """Request body for the /api/analyze endpoint."""
    my_company: str = Field(..., description="Your company name")
    competitors: List[CompetitorInput] = Field(
        ..., min_length=1, description="List of competitors to analyze"
    )


# ──────────────────────────────────────────────
#  Pipeline Output Model
# ──────────────────────────────────────────────

class ScoredInsight(BaseModel):
    """An insight bundled with its score for display."""
    insight_id: str
    company: str
    type: str
    insight: str
    evidence: List[Evidence]
    novelty: float
    frequency: float
    impact: float
    source_weight: float
    final_score: float


class TrendOutput(BaseModel):
    """Trend with companies for display."""
    trend_id: str
    pattern: str
    strength: float
    companies: List[str]
    insight_count: int


class PredictionOutput(BaseModel):
    """Prediction for display."""
    prediction_id: str
    signal: str
    confidence: float
    timeframe: Optional[str]


class RecommendationOutput(BaseModel):
    """Recommendation for display."""
    recommendation_id: str
    recommendation: str
    reason: str
    based_on: List[str]
    priority: float


class AnalysisReport(BaseModel):
    """Complete analysis pipeline output for the dashboard."""
    my_company: str
    competitors_analyzed: List[str]
    insights: List[ScoredInsight]
    trends: List[TrendOutput] = []       # kept for backwards compat but not used
    predictions: List[PredictionOutput] = []  # kept for backwards compat but not used
    recommendations: List[RecommendationOutput]
    timestamp: datetime = Field(default_factory=datetime.utcnow)

