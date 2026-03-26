"""
API Sources — Normalizer

Converts raw API responses (news articles, reviews) into the unified
snapshot-ready format that feeds directly into Person 2's storage layer.

Each raw API response gets flattened into multiple normalized records,
one per article/review. This ensures the diff engine can track changes
at the individual content level.

Output schema (matches snapshot table):
{
    "company": str,
    "source_type": "news" | "review",
    "content_type": "headline" | "news_summary" | "review_text" | "review_sentiment",
    "content": str,
    "metadata": dict,
    "timestamp": str (ISO)
}
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class APISourceNormalizer:
    """Normalizes raw API responses into snapshot-ready records."""

    # ── News Article Normalization ─────────────────────────

    def normalize_news(self, raw_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Convert GNews API response into normalized snapshot records.

        Each article produces TWO records:
          1. headline  → title (for change detection on messaging)
          2. news_summary → title + description (for richer semantic analysis)

        Args:
            raw_result: Output from NewsFetcher.fetch_company_news()

        Returns:
            List of snapshot-ready dicts
        """
        records: List[Dict[str, Any]] = []
        company = raw_result.get("company", "Unknown")
        articles = raw_result.get("articles", [])

        if raw_result.get("error"):
            logger.warning(
                "Skipping news normalization for '%s': %s",
                company, raw_result["error"],
            )
            return records

        for article in articles:
            title = article.get("title", "").strip()
            description = article.get("description", "").strip()
            published_at = article.get("publishedAt", datetime.utcnow().isoformat())
            article_url = article.get("url", "")
            source_name = article.get("source", {}).get("name", "")

            if not title:
                continue

            # Record 1: Headline (for change detection)
            records.append({
                "company": company,
                "source_type": "news",
                "content_type": "headline",
                "content": title,
                "metadata": {
                    "url": article_url,
                    "source_name": source_name,
                    "published_at": published_at,
                },
                "timestamp": published_at,
            })

            # Record 2: Full summary (title + description for richer embeddings)
            if description:
                full_content = f"{title}. {description}"
                records.append({
                    "company": company,
                    "source_type": "news",
                    "content_type": "news_summary",
                    "content": full_content,
                    "metadata": {
                        "url": article_url,
                        "source_name": source_name,
                        "published_at": published_at,
                    },
                    "timestamp": published_at,
                })

        logger.info(
            "Normalized %d news articles into %d records for '%s'",
            len(articles), len(records), company,
        )
        return records

    # ── Review Normalization ──────────────────────────────

    def normalize_reviews(self, raw_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Convert Trustpilot API response into normalized snapshot records.

        Each review produces TWO records:
          1. review_text → full review content (for semantic diff)
          2. review_sentiment → star rating + title (for scoring trends)

        Args:
            raw_result: Output from ReviewFetcher.fetch_reviews()

        Returns:
            List of snapshot-ready dicts
        """
        records: List[Dict[str, Any]] = []
        company = raw_result.get("company", "Unknown")
        reviews = raw_result.get("reviews", [])
        trust_score = raw_result.get("trust_score")

        if raw_result.get("error"):
            logger.warning(
                "Skipping review normalization for '%s': %s",
                company, raw_result["error"],
            )
            return records

        for review in reviews:
            title = review.get("title", "").strip()
            text = review.get("text", "").strip()
            stars = review.get("stars", 0)
            created_at = review.get("createdAt", datetime.utcnow().isoformat())
            consumer = review.get("consumer", {})
            reviewer = consumer.get("displayName", "Anonymous")
            review_id = review.get("id", "")

            if not text and not title:
                continue

            # Record 1: Full review text (for semantic change detection)
            review_content = f"{title}: {text}" if title and text else (text or title)
            records.append({
                "company": company,
                "source_type": "review",
                "content_type": "review_text",
                "content": review_content,
                "metadata": {
                    "review_id": review_id,
                    "reviewer": reviewer,
                    "stars": stars,
                    "trust_score": trust_score,
                    "is_mock": raw_result.get("mock", False),
                },
                "timestamp": created_at,
            })

            # Record 2: Sentiment signal (star + title for trend tracking)
            sentiment_content = f"[{stars}/5 stars] {title}" if title else f"[{stars}/5 stars]"
            records.append({
                "company": company,
                "source_type": "review",
                "content_type": "review_sentiment",
                "content": sentiment_content,
                "metadata": {
                    "review_id": review_id,
                    "stars": stars,
                    "trust_score": trust_score,
                },
                "timestamp": created_at,
            })

        logger.info(
            "Normalized %d reviews into %d records for '%s'",
            len(reviews), len(records), company,
        )
        return records

    # ── Batch Normalization ───────────────────────────────

    def normalize_all(
        self,
        news_results: Optional[List[Dict[str, Any]]] = None,
        review_results: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Normalize all API source results into a single list of records.
        Ready to be fed into SnapshotStore.save_snapshot_row().
        """
        all_records: List[Dict[str, Any]] = []

        if news_results:
            for result in news_results:
                all_records.extend(self.normalize_news(result))

        if review_results:
            for result in review_results:
                all_records.extend(self.normalize_reviews(result))

        logger.info("Total normalized API records: %d", len(all_records))
        return all_records
