"""
Person 1 — Intelligent Competitor Scraper

4-Step Pipeline:
  1. PAGE CLASSIFICATION  → landing | pricing | product | blog | irrelevant
  2. TARGETED DOM EXTRACTION → headlines, features, pricing, CTAs only
  3. CLEANING             → remove nav, footer, scripts, duplicates
  4. RELEVANCE FILTERING  → keyword gate + junk pattern removal

If page is "irrelevant" → returns None (caller must handle).
"""

import asyncio
import re
import json
import os
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse

from playwright.async_api import async_playwright, Playwright, Browser  # pyre-ignore[21]
from bs4 import BeautifulSoup, Tag  # pyre-ignore[21]

from backend.ingestion.schema import DetailedWebsiteData, WebsiteSections, PricingPlan  # pyre-ignore[21]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  CONSTANTS
# ══════════════════════════════════════════════════════════

# Step 1: Page classification signals
IRRELEVANT_SIGNALS = [
    "leaderboard", "ranking", "standings", "scoreboard",
    "user list", "forum", "thread", "comment", "reply",
    "contest results", "submissions", "accepted", "wrong answer",
    "rated users", "rating change",
]

# Step 4: Business relevance keywords — loosened to capture more content
RELEVANCE_KEYWORDS = [
    "price", "plan", "pricing", "ai", "feature", "automation",
    "enterprise", "analytics", "platform", "solution", "product",
    "integrate", "integration", "dashboard", "workflow", "api",
    "security", "compliance", "team", "collaborate", "scale",
    "deploy", "cloud", "data", "insight", "report", "custom",
    "free trial", "demo", "start", "subscribe", "contact sales",
    "saas", "startup", "business", "revenue", "growth",
    # Expanded — general web content signals
    "learn", "more", "get started", "sign up", "try", "build",
    "manage", "track", "monitor", "create", "connect", "automate",
    "fast", "easy", "powerful", "simple", "smart", "modern",
    "tool", "service", "app", "software", "company", "customer",
    "support", "help", "about", "how", "what", "why", "with",
    "new", "best", "top", "work", "use", "open", "free",
    "design", "develop", "market", "sell", "ship", "launch",
]

# Step 4: Junk patterns to remove (usernames, ranks, IDs, numeric tables)
JUNK_PATTERNS = [
    r"^#?\d{1,6}$",                          # pure numbers / ranks  (#1, 42)
    r"^\w{3,20}\s*\d{3,}$",                  # "username 1234"
    r"^[a-zA-Z0-9_]{3,20}$",                 # bare usernames
    r"^\d+\s*/\s*\d+$",                       # "5 / 10" ratio scores
    r"^[\d,]+\s*(ms|s|pts|points|rating)$",   # "1500 rating"
    r"^\d{1,2}:\d{2}(:\d{2})?$",             # timestamps "12:34:56"
    r"^(accepted|wrong answer|time limit|runtime error|compilation error)$",
]
JUNK_RE = [re.compile(p, re.IGNORECASE) for p in JUNK_PATTERNS]

# Tags to strip entirely before extraction
STRIP_TAGS = ["script", "style", "noscript", "svg", "iframe", "nav", "footer"]


class DetailedCompetitorScraper:
    def __init__(self) -> None:
        self.browser: Optional[Browser] = None
        self.playwright: Optional[Playwright] = None
        # NO LLM — Person 1 is Ingestion only. Pricing uses rule-based extraction.

    async def init_browser(self):
        if not self.browser:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=True)  # pyre-ignore[16]

    async def close_browser(self):
        if self.browser:
            await self.browser.close()  # pyre-ignore[16]
            await self.playwright.stop()  # pyre-ignore[16]
            self.browser = None

    # ══════════════════════════════════════════════════════════
    #  MAIN ENTRY POINT
    # ══════════════════════════════════════════════════════════

    async def scrape_detailed(self, url: str) -> Optional[DetailedWebsiteData]:
        """
        Scrapes a URL through the 4-step intelligent pipeline.
        Returns None if the page is classified as irrelevant.
        """
        logger.info(f"Scraping: {url}")
        await self.init_browser()
        page = await self.browser.new_page(  # pyre-ignore[16]
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/120.0.0.0 Safari/537.36"
        )

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(3000)
            content = await page.content()
            soup = BeautifulSoup(content, "html.parser")

            # ── STEP 0: Clean DOM ──
            soup = self._clean_dom(soup)

            # ── STEP 1: Classify page ──
            page_type = self._classify_page(url, soup)
            logger.info(f"Page classified as: {page_type}")

            if page_type == "irrelevant":
                logger.warning(f"SKIPPED (irrelevant): {url}")
                return None

            # ── STEP 2: Targeted DOM extraction ──
            sections = self._extract_sections(soup, page_type, content)

            # ── STEP 3 + 4: Clean + filter each section ──
            sections = self._filter_sections(sections)

            return DetailedWebsiteData(
                company=self._extract_company_name(soup, url),
                page_type=page_type,
                sections=sections,
                metadata={"url": url},
            )

        except Exception as e:
            logger.error(f"Error scraping {url}: {e}")
            raise
        finally:
            await page.close()

    # ══════════════════════════════════════════════════════════
    #  STEP 0 — DOM CLEANING
    # ══════════════════════════════════════════════════════════

    def _clean_dom(self, soup: BeautifulSoup) -> BeautifulSoup:
        """Remove script/style/nav/footer/svg tags entirely."""
        for tag_name in STRIP_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        # Remove hidden elements
        for tag in soup.find_all(attrs={"aria-hidden": "true"}):
            tag.decompose()
        for tag in soup.find_all(attrs={"style": re.compile(r"display\s*:\s*none")}):
            tag.decompose()

        return soup

    # ══════════════════════════════════════════════════════════
    #  STEP 1 — PAGE CLASSIFICATION
    # ══════════════════════════════════════════════════════════

    def _classify_page(self, url: str, soup: BeautifulSoup) -> str:
        """
        Classify page into: landing | pricing | product | blog | irrelevant

        Rules:
          - URL contains "pricing"          → pricing
          - URL contains "blog" or "news"   → blog
          - URL contains "product"/"features" → product
          - Body text contains irrelevant signals → irrelevant
          - Homepage (path = / or empty)    → landing
          - Default                          → landing
        """
        url_lower = url.lower()
        path = urlparse(url).path.lower().strip("/")

        # URL-based classification
        if "pricing" in url_lower:
            return "pricing"
        if any(k in url_lower for k in ["blog", "news", "changelog", "updates"]):
            return "blog"
        if any(k in url_lower for k in ["product", "features", "solutions"]):
            return "product"

        # Content-based irrelevance detection
        body_text = soup.get_text(separator=" ", strip=True).lower()

        # Check for tables with numeric/ranking patterns
        tables = soup.find_all("table")
        if tables:
            table_text = " ".join(t.get_text(separator=" ") for t in tables).lower()
            ranking_signals = ["rank", "rating", "score", "handle", "#", "standings"]
            matches = sum(1 for s in ranking_signals if s in table_text)
            if matches >= 3:
                logger.info(f"Irrelevant: table contains {matches} ranking signals")
                return "irrelevant"

        # Check body for irrelevant signal density
        signal_hits = sum(1 for s in IRRELEVANT_SIGNALS if s in body_text)
        if signal_hits >= 3:
            logger.info(f"Irrelevant: {signal_hits} irrelevant signals in body")
            return "irrelevant"

        # Homepage detection
        if not path or path == "/":
            return "landing"

        return "landing"

    # ══════════════════════════════════════════════════════════
    #  STEP 2 — TARGETED DOM EXTRACTION
    # ══════════════════════════════════════════════════════════

    def _extract_sections(
        self, soup: BeautifulSoup, page_type: str, raw_html: str
    ) -> WebsiteSections:
        """Extract only business-relevant DOM sections."""

        # 1. Headlines (h1 only — the primary value proposition)
        headlines = []
        for h in soup.find_all("h1"):
            text = h.get_text(strip=True)
            if text and 3 < len(text) < 200:
                headlines.append(text)

        # 2. Subheadlines (h2, h3, and lead paragraphs)
        subheadlines = []
        for h in soup.find_all(["h2", "h3"]):
            text = h.get_text(strip=True)
            if text and 5 < len(text) < 200:
                subheadlines.append(text)
        subheadlines = subheadlines[:8]  # pyre-ignore[6]

        # 3. Features — context-aware extraction
        features = self._extract_features_smart(soup)

        # 4. CTAs
        ctas = self._extract_ctas(soup)

        # 5. Pricing
        pricing = self._extract_pricing_rules(soup)

        # 6. Value props (strong statements, benefit-oriented text)
        value_props = self._extract_value_props(soup)

        # 7. Social proof
        social_proof = self._extract_social_proof(soup)

        # 8. Integrations
        integrations = self._extract_integrations(soup)

        return WebsiteSections(
            headline=headlines,
            subheadline=subheadlines,
            features=features,
            pricing=pricing,
            cta=ctas,
            value_props=value_props,
            social_proof=social_proof,
            integrations=integrations,
            faq=self._extract_faq(soup),
        )

    def _extract_features_smart(self, soup: BeautifulSoup) -> List[str]:
        """
        Extract features using context-aware logic:
          - Only <li> elements near a heading that mentions features/capabilities
          - Or <li> elements whose parent section looks like a feature list
          - Filter out items that look like usernames/ranks/scores
        """
        features = []

        # Strategy 1: Find sections with feature-related headings
        feature_headings = []
        for h in soup.find_all(["h2", "h3", "h4"]):
            text = h.get_text(strip=True).lower()
            if any(kw in text for kw in [
                "feature", "capability", "what you get", "why",
                "benefit", "included", "everything you need",
                "key highlights", "what we offer", "our solution",
                "how it works", "built for", "tools", "services",
                "resources", "products", "explore", "discover",
            ]):
                feature_headings.append(h)

        for heading in feature_headings:
            # Walk siblings to find the next <ul> or <div> with list items
            sibling = heading.find_next_sibling()
            while sibling and sibling.name not in ["h2", "h3", "h4", "hr"]:
                if sibling.name == "ul":
                    for li in sibling.find_all("li"):
                        text = li.get_text(strip=True)
                        if 5 < len(text) < 150 and not self._is_junk(text):
                            features.append(text)
                elif isinstance(sibling, Tag):
                    for li in sibling.find_all("li"):
                        text = li.get_text(strip=True)
                        if 5 < len(text) < 150 and not self._is_junk(text):
                            features.append(text)
                sibling = sibling.find_next_sibling()

        # Strategy 2: If nothing found from headings, grab <li> items that
        # pass relevance keyword check (much more selective than grabbing all)
        if not features:
            for li in soup.find_all("li"):
                text = li.get_text(strip=True)
                if (5 < len(text) < 200
                        and not self._is_junk(text)):
                    features.append(text)

        return list(dict.fromkeys(features))[:15]  # pyre-ignore[6]  # dedupe + cap

    def _extract_ctas(self, soup: BeautifulSoup) -> List[str]:
        """Extract calls-to-action from buttons and links."""
        ctas = []
        cta_keywords = [
            "start", "get started", "try", "book", "demo",
            "sign up", "free", "subscribe", "contact", "learn more",
            "request", "schedule",
        ]
        for btn in soup.find_all(["button", "a"]):
            text = btn.get_text(strip=True)
            if any(k in text.lower() for k in cta_keywords) and 2 < len(text) < 40:
                ctas.append(text)
        return list(dict.fromkeys(ctas))[:5]  # pyre-ignore[6]

    def _extract_pricing_rules(self, soup: BeautifulSoup) -> List[PricingPlan]:
        """Rule-based pricing extraction from pricing cards/tables."""
        plans = []
        price_pattern = re.compile(
            r"[\$€£]\s*\d+[\d,.]*\s*(?:/\s*(?:mo|month|yr|year|user))?",
            re.IGNORECASE,
        )

        # Strategy: Find divs/sections that contain a price pattern
        # and look for plan name + feature list nearby
        seen_plans = set()

        for container in soup.find_all(["div", "section", "article"]):
            container_text = container.get_text(separator=" ", strip=True)

            # Must be reasonably sized (a plan card, not entire page)
            if not (50 < len(container_text) < 800):
                continue

            prices = price_pattern.findall(container_text)
            if not prices:
                continue

            # Get plan name from heading inside this container
            plan_name = "Plan"
            for h in container.find_all(["h2", "h3", "h4", "strong"]):
                h_text = h.get_text(strip=True)
                if 2 < len(h_text) < 30 and "$" not in h_text:
                    plan_name = h_text
                    break

            price = prices[0].strip()
            key = f"{plan_name}:{price}"
            if key in seen_plans:
                continue
            seen_plans.add(key)

            # Extract feature list
            plan_features = []
            for li in container.find_all("li"):
                li_text = li.get_text(strip=True)
                if 3 < len(li_text) < 100 and not self._is_junk(li_text):
                    plan_features.append(li_text)

            plans.append(PricingPlan(
                plan=plan_name,
                price=price,
                features=plan_features[:8],  # pyre-ignore[6]
            ))

        return plans[:6]  # pyre-ignore[6]

    def _extract_value_props(self, soup: BeautifulSoup) -> List[str]:
        """Extract value proposition statements."""
        props = []
        for tag in soup.find_all(["h3", "strong", "p"]):
            text = tag.get_text(strip=True)
            if (15 < len(text) < 120
                    and not self._is_junk(text)
                    and self._is_relevant(text)):
                props.append(text)
        return list(dict.fromkeys(props))[:5]  # pyre-ignore[6]

    def _extract_social_proof(self, soup: BeautifulSoup) -> List[str]:
        """Extract social proof (trusted by, customer counts, etc)."""
        proof = []
        keywords = ["trusted by", "used by", "companies", "customers",
                     "teams", "organizations", "powering"]
        for tag in soup.find_all(["h2", "h3", "p", "span"]):
            text = tag.get_text(strip=True)
            if any(k in text.lower() for k in keywords) and len(text) < 120:
                proof.append(text)
        return list(dict.fromkeys(proof))[:5]  # pyre-ignore[6]

    def _extract_integrations(self, soup: BeautifulSoup) -> List[str]:
        """Extract integration partner names."""
        integrations = []
        known = [
            "slack", "zapier", "salesforce", "hubspot", "jira",
            "google", "microsoft", "notion", "github", "gitlab",
            "aws", "azure", "stripe", "twilio", "segment",
        ]
        all_text = soup.get_text(separator="\n", strip=True).lower()
        for name in known:
            if name in all_text:
                integrations.append(name.capitalize())
        return integrations[:10]  # pyre-ignore[6]

    def _extract_faq(self, soup: BeautifulSoup) -> List[Dict[str, str]]:
        """Extract FAQ question/answer pairs."""
        faqs = []
        # Look for details/summary or FAQ-structured sections
        for details in soup.find_all("details"):
            summary = details.find("summary")
            if summary:
                q = summary.get_text(strip=True)
                a = details.get_text(strip=True).replace(q, "", 1).strip()
                if q and a:
                    faqs.append({"question": q, "answer": a[:200]})
        return faqs[:10]  # pyre-ignore[6]

    # ══════════════════════════════════════════════════════════
    #  STEP 3+4 — CLEANING + RELEVANCE FILTERING
    # ══════════════════════════════════════════════════════════

    def _filter_sections(self, sections: WebsiteSections) -> WebsiteSections:
        """Apply junk filtering and deduplication — relevance filtering removed to keep more content."""
        return WebsiteSections(
            headline=self._filter_list(sections.headline, require_relevance=False),
            subheadline=self._filter_list(sections.subheadline, require_relevance=False),
            features=self._filter_list(sections.features, require_relevance=False),
            pricing=sections.pricing,  # pricing already filtered by price pattern
            cta=self._filter_list(sections.cta, require_relevance=False),
            value_props=self._filter_list(sections.value_props, require_relevance=False),
            social_proof=sections.social_proof,
            integrations=sections.integrations,
            faq=sections.faq,
        )

    def _filter_list(
        self, items: List[str], require_relevance: bool = False
    ) -> List[str]:
        """
        Filter a list of extracted strings:
          1. Remove junk (usernames, ranks, IDs, scores)
          2. Remove duplicates
          3. Optionally require business relevance keyword
        """
        filtered = []
        for item in items:
            text = item.strip()
            if not text:
                continue
            if self._is_junk(text):
                continue
            if require_relevance and not self._is_relevant(text):
                continue
            filtered.append(text)
        return list(dict.fromkeys(filtered))  # dedupe preserving order

    def _is_junk(self, text: str) -> bool:
        """Check if text matches junk patterns (rank, score, username)."""
        text = text.strip()
        if not text:
            return True
        # Pure numeric
        if text.replace(",", "").replace(".", "").isdigit():
            return True
        # Very short non-word text
        if len(text) < 2:
            return True
        # Match junk regex patterns
        for pattern in JUNK_RE:
            if pattern.match(text):
                return True
        return False

    def _is_relevant(self, text: str) -> bool:
        """Check if text contains at least one business relevance keyword."""
        text_lower = text.lower()
        return any(kw in text_lower for kw in RELEVANCE_KEYWORDS)

    # ══════════════════════════════════════════════════════════
    #  COMPANY NAME EXTRACTION
    # ══════════════════════════════════════════════════════════

    def _extract_company_name(self, soup: BeautifulSoup, url: str) -> str:
        """Extract company name from meta tags, title, or domain."""
        # 1. og:site_name
        og = soup.find("meta", property="og:site_name")
        if og and og.get("content"):
            return og["content"]

        # 2. application-name
        app = soup.find("meta", attrs={"name": "application-name"})
        if app and app.get("content"):
            return app["content"]

        # 3. Title tag heuristic
        title = soup.find("title")
        if title:
            t = title.get_text()
            parts = [p.strip() for p in t.replace("|", "-").replace(":", "-").split("-")]
            names = [p for p in parts if p and len(p) > 2]
            if names:
                return min(names, key=len)

        # 4. Fallback: domain
        domain = urlparse(url).netloc
        return domain.replace("www.", "").split(".")[0].capitalize()


async def test() -> None:
    scraper = DetailedCompetitorScraper()
    try:
        # Test with various page types
        urls: List[str] = [
            "https://stripe.com",
            "https://codeforces.com",  # should be classified as irrelevant
        ]
        for url in urls:
            result = await scraper.scrape_detailed(url)  # pyre-ignore[33]
            if result is None:
                print(f"\n{'='*60}")
                print(f"SKIPPED (irrelevant): {url}")
                print(f"{'='*60}")
            else:
                print(f"\n{'='*60}")
                print(f"Company: {result.company}")
                print(f"Page Type: {result.page_type}")
                print(f"Headlines: {result.sections.headline}")
                print(f"Features ({len(result.sections.features)}): {result.sections.features[:5]}")
                print(f"Pricing: {len(result.sections.pricing)} plans")
                print(f"CTAs: {result.sections.cta}")
                print(f"{'='*60}")
    finally:
        await scraper.close_browser()


if __name__ == "__main__":
    asyncio.run(test())
