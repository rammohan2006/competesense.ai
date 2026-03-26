"""
API Sources — News Fetcher (GNews)

Fetches competitor-related news articles via GNews API.
Outputs raw article dicts that the normalizer converts to snapshot-ready format.

Free tier: 100 requests/day, max 10 articles/request.
Docs: https://gnews.io/docs/v4

NO LLM — Person 1 scope only.
"""

import logging
import requests
from typing import List, Dict, Any, Optional
from datetime import datetime

from backend.ingestion.api_sources.config import (
    GNEWS_API_KEY,
    GNEWS_BASE_URL,
    GNEWS_MAX_ARTICLES,
    GNEWS_LANGUAGE,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
)

logger = logging.getLogger(__name__)


class NewsFetcher:
    """Fetches news articles about a company from GNews API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or GNEWS_API_KEY
        if not self.api_key:
            logger.warning("GNEWS_API_KEY not set — news fetching will fail")

    def fetch_company_news(
        self,
        company_name: str,
        max_articles: int = GNEWS_MAX_ARTICLES,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Fetch news articles mentioning a company.

        Args:
            company_name: Company to search for
            max_articles:  Max results (default 10, GNews free tier limit)
            from_date:     ISO date string (e.g. "2026-01-01T00:00:00Z")
            to_date:       ISO date string

        Returns:
            {
                "company": str,
                "articles": List[dict],
                "total_found": int,
                "fetched_at": str,
                "source_api": "gnews"
            }
        """
        if not self.api_key:
            logger.error("Cannot fetch news — GNEWS_API_KEY not configured")
            return {
                "company": company_name,
                "articles": [],
                "total_found": 0,
                "fetched_at": datetime.utcnow().isoformat(),
                "source_api": "gnews",
                "error": "GNEWS_API_KEY not configured",
            }

        params: Dict[str, Any] = {
            "q": company_name,
            "lang": GNEWS_LANGUAGE,
            "max": min(max_articles, GNEWS_MAX_ARTICLES),
            "sortby": "publishedAt",
            "apikey": self.api_key,
        }

        # Optional date range filters
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date

        url = f"{GNEWS_BASE_URL}/search"
        logger.info("Fetching news for '%s' from GNews", company_name)

        for attempt in range(MAX_RETRIES + 1):
            try:
                response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
                response.raise_for_status()
                data = response.json()

                articles = data.get("articles", [])
                total = data.get("totalArticles", len(articles))

                logger.info(
                    "GNews returned %d articles for '%s' (total available: %d)",
                    len(articles), company_name, total,
                )

                return {
                    "company": company_name,
                    "articles": articles,
                    "total_found": total,
                    "fetched_at": datetime.utcnow().isoformat(),
                    "source_api": "gnews",
                }

            except requests.exceptions.HTTPError as e:
                status = e.response.status_code if e.response is not None else 0
                if status == 429:
                    logger.warning("GNews rate limit hit — try again later")
                    return {
                        "company": company_name,
                        "articles": [],
                        "total_found": 0,
                        "fetched_at": datetime.utcnow().isoformat(),
                        "source_api": "gnews",
                        "error": "Rate limit exceeded (100 requests/day on free tier)",
                    }
                elif status == 403:
                    logger.error("GNews API key invalid or expired")
                    return {
                        "company": company_name,
                        "articles": [],
                        "total_found": 0,
                        "fetched_at": datetime.utcnow().isoformat(),
                        "source_api": "gnews",
                        "error": "Invalid API key",
                    }
                logger.error("GNews HTTP error (attempt %d): %s", attempt + 1, e)

            except requests.exceptions.RequestException as e:
                logger.error("GNews request failed (attempt %d): %s", attempt + 1, e)

        # All retries exhausted
        return {
            "company": company_name,
            "articles": [],
            "total_found": 0,
            "fetched_at": datetime.utcnow().isoformat(),
            "source_api": "gnews",
            "error": f"Failed after {MAX_RETRIES + 1} attempts",
        }

    def fetch_multiple_companies(
        self, company_names: List[str], max_articles: int = GNEWS_MAX_ARTICLES
    ) -> List[Dict[str, Any]]:
        """Fetch news for multiple companies. Returns list of results."""
        results = []
        for name in company_names:
            result = self.fetch_company_news(name, max_articles)
            results.append(result)
        return results
