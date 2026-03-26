"""
API Sources — Review Fetcher (Trustpilot)

Fetches customer reviews for competitor companies via Trustpilot's public API.
Outputs raw review dicts that the normalizer converts to snapshot-ready format.

Trustpilot Business API uses OAuth, but their public endpoints allow
basic business lookup and review retrieval.

Docs: https://documentation-apidocumentation.trustpilot.com/

NO LLM — Person 1 scope only.
"""

import logging
import requests
from typing import List, Dict, Any, Optional
from datetime import datetime

from backend.ingestion.api_sources.config import (
    TRUSTPILOT_API_KEY,
    TRUSTPILOT_BASE_URL,
    REQUEST_TIMEOUT,
    MAX_RETRIES,
)

logger = logging.getLogger(__name__)


class ReviewFetcher:
    """Fetches customer reviews from Trustpilot public API."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or TRUSTPILOT_API_KEY
        self.headers: Dict[str, str] = {}
        if self.api_key:
            self.headers["apikey"] = self.api_key

    # ── Business Lookup ───────────────────────────────────

    def find_business(self, company_name: str) -> Optional[Dict[str, Any]]:
        """
        Search Trustpilot for a business by name.
        Returns the first matching business unit or None.
        """
        if not self.api_key:
            logger.warning("TRUSTPILOT_API_KEY not set — using mock data")
            return None

        url = f"{TRUSTPILOT_BASE_URL}/business-units/find"
        params = {"name": company_name}

        try:
            response = requests.get(
                url, params=params, headers=self.headers, timeout=REQUEST_TIMEOUT
            )
            response.raise_for_status()
            data = response.json()

            if data.get("id"):
                logger.info(
                    "Found business '%s' on Trustpilot: %s (score: %s)",
                    company_name, data.get("displayName"), data.get("trustScore"),
                )
                return data
            return None

        except requests.exceptions.RequestException as e:
            logger.error("Trustpilot business lookup failed: %s", e)
            return None

    # ── Review Fetching ───────────────────────────────────

    def fetch_reviews(
        self,
        company_name: str,
        business_unit_id: Optional[str] = None,
        max_reviews: int = 20,
    ) -> Dict[str, Any]:
        """
        Fetch reviews for a company from Trustpilot.

        Args:
            company_name:     Company name for lookup
            business_unit_id: If known, skip lookup
            max_reviews:      Max reviews to fetch per call

        Returns:
            {
                "company": str,
                "reviews": List[dict],
                "trust_score": float | None,
                "total_reviews": int,
                "fetched_at": str,
                "source_api": "trustpilot"
            }
        """
        # If no API key, return mock reviews for development
        if not self.api_key:
            logger.info("No Trustpilot API key — returning mock reviews for '%s'", company_name)
            return self._generate_mock_reviews(company_name)

        # Step 1: Find business unit ID
        if not business_unit_id:
            business = self.find_business(company_name)
            if not business:
                logger.warning("Company '%s' not found on Trustpilot", company_name)
                return {
                    "company": company_name,
                    "reviews": [],
                    "trust_score": None,
                    "total_reviews": 0,
                    "fetched_at": datetime.utcnow().isoformat(),
                    "source_api": "trustpilot",
                    "error": f"Company '{company_name}' not found on Trustpilot",
                }
            business_unit_id = business["id"]

        # Step 2: Fetch reviews
        url = f"{TRUSTPILOT_BASE_URL}/business-units/{business_unit_id}/reviews"
        params = {"perPage": min(max_reviews, 100), "orderBy": "createdat.desc"}

        for attempt in range(MAX_RETRIES + 1):
            try:
                response = requests.get(
                    url, params=params, headers=self.headers, timeout=REQUEST_TIMEOUT
                )
                response.raise_for_status()
                data = response.json()

                reviews = data.get("reviews", [])
                logger.info(
                    "Fetched %d reviews for '%s' from Trustpilot",
                    len(reviews), company_name,
                )

                return {
                    "company": company_name,
                    "reviews": reviews,
                    "trust_score": None,  # Would come from business lookup
                    "total_reviews": len(reviews),
                    "fetched_at": datetime.utcnow().isoformat(),
                    "source_api": "trustpilot",
                }

            except requests.exceptions.HTTPError as e:
                status = e.response.status_code if e.response is not None else 0
                if status == 429:
                    logger.warning("Trustpilot rate limit hit")
                    break
                logger.error("Trustpilot HTTP error (attempt %d): %s", attempt + 1, e)

            except requests.exceptions.RequestException as e:
                logger.error("Trustpilot request failed (attempt %d): %s", attempt + 1, e)

        # All retries failed — return mock data as fallback
        logger.warning("Trustpilot API failed — falling back to mock reviews")
        return self._generate_mock_reviews(company_name)

    # ── Mock Data (Development Fallback) ──────────────────

    def _generate_mock_reviews(self, company_name: str) -> Dict[str, Any]:
        """
        Generate realistic mock reviews for development/testing.
        This solves the cold-start problem when Trustpilot API isn't configured.
        """
        mock_reviews = [
            {
                "id": "rev_001",
                "title": f"Great experience with {company_name}",
                "text": f"{company_name} has transformed our workflow. "
                        "The platform is intuitive, onboarding was smooth, "
                        "and the customer support team is responsive.",
                "stars": 5,
                "createdAt": "2026-03-15T10:30:00Z",
                "consumer": {"displayName": "Sarah K."},
            },
            {
                "id": "rev_002",
                "title": "Good product, pricing could be better",
                "text": f"We've been using {company_name} for 6 months. "
                        "Features are solid but the pricing tiers feel steep "
                        "compared to alternatives. Enterprise plan is overpriced.",
                "stars": 3,
                "createdAt": "2026-03-10T14:20:00Z",
                "consumer": {"displayName": "Mike R."},
            },
            {
                "id": "rev_003",
                "title": "Missing key integrations",
                "text": f"{company_name} lacks integrations with Salesforce and HubSpot. "
                        "Had to build custom connectors which cost us time and money. "
                        "Core product is good otherwise.",
                "stars": 3,
                "createdAt": "2026-03-05T09:15:00Z",
                "consumer": {"displayName": "Lisa T."},
            },
            {
                "id": "rev_004",
                "title": "Excellent analytics dashboard",
                "text": f"The analytics in {company_name} are best-in-class. "
                        "Real-time data, customizable reports, and the AI insights "
                        "feature has saved our team hours every week.",
                "stars": 5,
                "createdAt": "2026-02-28T16:45:00Z",
                "consumer": {"displayName": "James P."},
            },
            {
                "id": "rev_005",
                "title": "Switching from competitor — night and day",
                "text": f"Moved to {company_name} from a legacy tool. The migration "
                        "was painless and the UX improvement is massive. API is well "
                        "documented. Would recommend to any growing team.",
                "stars": 5,
                "createdAt": "2026-02-20T11:00:00Z",
                "consumer": {"displayName": "Priya S."},
            },
            {
                "id": "rev_006",
                "title": "Security concerns with data handling",
                "text": f"While {company_name} has good features, their data "
                        "residency options are limited. For EU compliance (GDPR), "
                        "we need more control over where data is stored.",
                "stars": 2,
                "createdAt": "2026-02-15T08:30:00Z",
                "consumer": {"displayName": "Hans M."},
            },
        ]

        avg_score = sum(int(r["stars"]) for r in mock_reviews) / len(mock_reviews)

        return {
            "company": company_name,
            "reviews": mock_reviews,
            "trust_score": round(avg_score, 1),
            "total_reviews": len(mock_reviews),
            "fetched_at": datetime.utcnow().isoformat(),
            "source_api": "trustpilot",
            "mock": True,
        }

    def fetch_multiple_companies(
        self, company_names: List[str], max_reviews: int = 20
    ) -> List[Dict[str, Any]]:
        """Fetch reviews for multiple companies."""
        results = []
        for name in company_names:
            result = self.fetch_reviews(name, max_reviews=max_reviews)
            results.append(result)
        return results
