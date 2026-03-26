"""
API Sources — Configuration

Centralizes API keys and settings for all external data sources.
All keys are read from environment variables (.env file).
"""

import os
from dotenv import load_dotenv

load_dotenv()


# ── GNews API ──────────────────────────────────────────────
GNEWS_API_KEY = os.getenv("GNEWS_API_KEY", "")
GNEWS_BASE_URL = "https://gnews.io/api/v4"
GNEWS_MAX_ARTICLES = 10  # free tier allows max 10 per request
GNEWS_LANGUAGE = "en"

# ── Trustpilot (Reviews) ──────────────────────────────────
# Trustpilot Business API requires OAuth — we use their public
# widget API as a fallback for basic review data.
TRUSTPILOT_API_KEY = os.getenv("TRUSTPILOT_API_KEY", "")
TRUSTPILOT_BASE_URL = "https://api.trustpilot.com/v1"

# ── Rate Limiting ─────────────────────────────────────────
# GNews free tier: 100 requests/day
# Trustpilot: varies by plan
REQUEST_TIMEOUT = 15  # seconds
MAX_RETRIES = 2
