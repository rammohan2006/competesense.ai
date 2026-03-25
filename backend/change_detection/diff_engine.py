"""
Person 2 — Diff Engine (Semantic Change Detection)

Uses company_id FK for all operations.

Thresholds:
  < 0.85  -> SIGNIFICANT
  < 0.95  -> MINOR
  >= 0.95 -> NO_CHANGE

NO LLM. Deterministic only.
"""

import re
import json
import logging
from typing import List, Dict, Any, Optional

from sklearn.metrics.pairwise import cosine_similarity
from backend.storage.supabase_client import get_supabase_client
from backend.change_detection.embedding_engine import get_embedding

logger = logging.getLogger(__name__)


def extract_keywords(text: str) -> List[str]:
    """Extract keywords (4+ char words). No LLM."""
    return list(set(re.findall(r'\b[A-Za-z]{4,}\b', text)))


def compute_change_type(similarity_score: float) -> str:
    """< 0.85 SIGNIFICANT, < 0.95 MINOR, else NO_CHANGE."""
    if similarity_score < 0.85:
        return "SIGNIFICANT"
    elif similarity_score < 0.95:
        return "MINOR"
    else:
        return "NO_CHANGE"


def detect_change(
    company_id: str,
    company_name: str,
    previous: Dict[str, Any],
    current: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Compare a previous snapshot row against a current one.

    Args:
        company_id:   UUID from companies table
        company_name: Human-readable name
        previous:     Previous snapshot row from Supabase
        current:      Current row dict (not yet stored, or just stored)

    Returns Change Object or None.
    """
    # Parse previous embedding
    emb_old = previous.get("embedding")
    if not emb_old:
        logger.warning("Previous snapshot has no embedding -- skipping")
        return None

    if isinstance(emb_old, str):
        try:
            emb_old = json.loads(emb_old)
        except json.JSONDecodeError:
            logger.warning("Could not parse previous embedding")
            return None
    elif isinstance(emb_old, list):
        pass  # already a list

    # Generate embedding for current content
    emb_new = get_embedding(current["content"])

    # Cosine similarity
    sim_score = float(cosine_similarity([emb_old], [emb_new])[0][0])
    sim_score = round(sim_score, 4)

    # Classify
    change_type = compute_change_type(sim_score)

    if change_type == "NO_CHANGE":
        logger.info(
            "No change for %s / %s (sim: %s)", company_name, current["content_type"], sim_score
        )
        return None

    # Keywords
    old_kw = extract_keywords(previous["content"])
    new_kw = extract_keywords(current["content"])
    keywords_added = list(set(new_kw) - set(old_kw))

    # Build change object (mandatory spec format)
    change_object = {
        "company": company_name,
        "section": current["content_type"],
        "before": previous["content"],
        "after": current["content"],
        "similarity": sim_score,
        "change_type": change_type,
        "keywords_added": keywords_added,
        "timestamp": current.get("timestamp", ""),
        "source": current.get("metadata", {}),
    }

    # Persist to `changes` table with company_id FK
    _save_change(company_id, change_object)

    logger.info(
        "Detected %s change for %s / %s (sim: %s)",
        change_type, company_name, current["content_type"], sim_score
    )
    return change_object


def _save_change(company_id: str, change_object: Dict[str, Any]) -> None:
    """Save to `changes` table using company_id FK."""
    client = get_supabase_client()
    if not client:
        logger.warning("Supabase unavailable -- change not persisted")
        return

    try:
        row = {
            "company_id": company_id,
            "content_type": change_object["section"],
            "before": change_object["before"],
            "after": change_object["after"],
            "similarity": change_object["similarity"],
            "change_type": change_object["change_type"],
            "keywords_added": change_object["keywords_added"],
            "timestamp": change_object["timestamp"],
            "source": change_object["source"],
        }
        client.table("changes").insert(row).execute()
        logger.info("Change saved to DB")
    except Exception as e:
        logger.error("Failed to save change: %s", e)
