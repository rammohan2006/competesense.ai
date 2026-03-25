"""
Person 3/4 — Database Writer

Saves analysis pipeline outputs to Supabase tables:
  - insights
  - scored_insights
  - predictions
  - recommendations

Uses company_id FK for insights.
"""

import logging
from typing import List, Dict, Any, Optional

from backend.storage.supabase_client import get_supabase_client, get_or_create_company

logger = logging.getLogger(__name__)


def save_insight(
    company_name: str, insight_text: str, insight_type: str, evidence: Any
) -> Optional[str]:
    """Save an insight to the `insights` table. Returns insight UUID."""
    client = get_supabase_client()
    if not client:
        return None

    company_id = get_or_create_company(company_name)
    if not company_id:
        return None

    try:
        result = client.table("insights").insert({
            "company_id": company_id,
            "insight": insight_text,
            "type": insight_type,
            "evidence": evidence if isinstance(evidence, dict) else {"data": evidence},
        }).execute()
        insight_id = result.data[0]["id"] if result.data else None
        logger.info("Saved insight for %s: %s", company_name, insight_id)
        return insight_id
    except Exception as e:
        logger.error("Failed to save insight: %s", e)
        return None


def save_scored_insight(
    insight_id: str,
    score: float,
    priority: str,
    novelty: float,
    frequency: float,
    impact: float,
    source_weight: float,
) -> None:
    """Save a scored insight to `scored_insights` table."""
    client = get_supabase_client()
    if not client:
        return

    try:
        client.table("scored_insights").insert({
            "insight_id": insight_id,
            "score": score,
            "priority": priority,
            "novelty": novelty,
            "frequency": frequency,
            "impact": impact,
            "source_weight": source_weight,
        }).execute()
        logger.info("Saved scored insight: %s (score=%.2f)", insight_id, score)
    except Exception as e:
        logger.error("Failed to save scored insight: %s", e)


def save_prediction(
    prediction_text: str, confidence: float, based_on: Any
) -> Optional[str]:
    """Save a prediction to `predictions` table. Returns prediction UUID."""
    client = get_supabase_client()
    if not client:
        return None

    try:
        result = client.table("predictions").insert({
            "prediction": prediction_text,
            "confidence": confidence,
            "based_on": based_on if isinstance(based_on, dict) else {"data": based_on},
        }).execute()
        pred_id = result.data[0]["id"] if result.data else None
        logger.info("Saved prediction (confidence=%.2f)", confidence)
        return pred_id
    except Exception as e:
        logger.error("Failed to save prediction: %s", e)
        return None


def save_recommendation(
    recommendation_text: str, reason: str, based_on: Any
) -> Optional[str]:
    """Save a recommendation to `recommendations` table."""
    client = get_supabase_client()
    if not client:
        return None

    try:
        result = client.table("recommendations").insert({
            "recommendation": recommendation_text,
            "reason": reason,
            "based_on": based_on if isinstance(based_on, dict) else {"data": based_on},
        }).execute()
        rec_id = result.data[0]["id"] if result.data else None
        logger.info("Saved recommendation: %s", rec_id)
        return rec_id
    except Exception as e:
        logger.error("Failed to save recommendation: %s", e)
        return None


def save_full_report(report_data: Dict[str, Any]) -> Dict[str, int]:
    """
    Save an entire AnalysisReport to all tables.
    Returns counts of saved records.
    """
    counts = {"insights": 0, "scored_insights": 0, "predictions": 0, "recommendations": 0}

    # Save insights + scores
    for ins in report_data.get("insights", []):
        insight_id = save_insight(
            company_name=ins.get("company", "Unknown"),
            insight_text=ins.get("insight", ""),
            insight_type=ins.get("type", ""),
            evidence=ins.get("evidence", []),
        )
        if insight_id:
            counts["insights"] += 1

            # Save score
            priority = "HIGH" if ins.get("final_score", 0) >= 0.7 else (
                "MEDIUM" if ins.get("final_score", 0) >= 0.4 else "LOW"
            )
            save_scored_insight(
                insight_id=insight_id,
                score=ins.get("final_score", 0),
                priority=priority,
                novelty=ins.get("novelty", 0),
                frequency=ins.get("frequency", 0),
                impact=ins.get("impact", 0),
                source_weight=ins.get("source_weight", 0),
            )
            counts["scored_insights"] += 1

    # Save predictions
    for pred in report_data.get("predictions", []):
        pred_id = save_prediction(
            prediction_text=pred.get("signal", ""),
            confidence=pred.get("confidence", 0),
            based_on=pred.get("based_on_trends", []),
        )
        if pred_id:
            counts["predictions"] += 1

    # Save recommendations
    for rec in report_data.get("recommendations", []):
        rec_id = save_recommendation(
            recommendation_text=rec.get("recommendation", ""),
            reason=rec.get("reason", ""),
            based_on=rec.get("based_on", []),
        )
        if rec_id:
            counts["recommendations"] += 1

    logger.info("Saved full report: %s", counts)
    return counts
