"""
Analysis Pipeline Orchestrator

2-call Gemini pipeline with smart fallback:
  1. Scrape competitor + Fetch GNews → Gemini Call 1 → Insights
  2. Insights → Gemini Call 2 → Recommendations

When Gemini is unavailable (rate limit, key issue), generates
data-driven insights from the actual scraped content + news.
"""

import json
import logging
import os
import time
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional
from uuid import uuid4

from dotenv import load_dotenv  # pyre-ignore[21]

from backend.ingestion.scraper import DetailedCompetitorScraper  # pyre-ignore[21]
from backend.ingestion.api_sources.news_fetcher import NewsFetcher  # pyre-ignore[21]
from backend.analysis.models import (  # pyre-ignore[21]
    AnalysisReport,
    AnalysisRequest,
    CompetitorInput,
    RecommendationOutput,
    ScoredInsight,
)

load_dotenv()

# Import Gemini
try:
    from google import genai  # pyre-ignore[21]
    HAS_GEMINI = True
except ImportError:
    HAS_GEMINI = False

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════
#  GEMINI CLIENT
# ══════════════════════════════════════════════════════════

class GeminiClient:
    """Direct Gemini API client with retry logic."""

    def __init__(self):
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.client = None

        if self.api_key and HAS_GEMINI:
            self.client = genai.Client(api_key=self.api_key)
            logger.info("GeminiClient: Ready (%s)", self.model)
        else:
            logger.warning("GeminiClient: Not configured")

    @property
    def is_available(self) -> bool:
        return self.client is not None

    def generate(self, prompt: str, temperature: float = 0.3) -> Optional[str]:
        """
        Call Gemini with retry on rate limit.
        Returns the text response, or None if all retries fail.
        """
        if not self.client:
            return None

        max_retries = 2
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config={
                        "temperature": temperature,
                        "max_output_tokens": 4096,
                    },
                )
                return response.text.strip()
            except Exception as e:
                error_str = str(e).lower()
                if "429" in error_str or "resource_exhausted" in error_str or "rate" in error_str:
                    wait = 5 * (2 ** attempt)  # 5s, 10s
                    logger.warning(
                        "Gemini rate limited (attempt %d/%d), retrying in %ds...",
                        attempt + 1, max_retries, wait,
                    )
                    time.sleep(wait)
                else:
                    logger.error("Gemini error: %s", e)
                    return None

        logger.warning("Gemini API exhausted after %d retries — using fallback", max_retries)
        return None


# ══════════════════════════════════════════════════════════
#  PROMPTS
# ══════════════════════════════════════════════════════════

INSIGHT_PROMPT = """You are a senior competitive intelligence analyst.

You have two data sources about a competitor company:

1. RECENT NEWS (from news APIs — represents market perception and recent events)
2. CURRENT WEBSITE (scraped today — represents how the company positions itself)

Your job: Compare these two sources and extract 3-5 strategic insights about what the company is doing, how they're positioning themselves, and what signals this sends to the market.

COMPANY: {company_name}

═══ RECENT NEWS ARTICLES ═══
{news_data}

═══ CURRENT WEBSITE DATA ═══
Headline: {headlines}
Subheadlines: {subheadlines}
Features: {features}
Value Propositions: {value_props}
Pricing: {pricing}
CTAs: {ctas}
Social Proof: {social_proof}

═══ INSTRUCTIONS ═══
For each insight:
- Identify a specific strategic signal (not generic observations)
- Explain what the data ACTUALLY reveals about their strategy
- Rate the insight type as: "positioning_shift", "pricing_change", or "feature_change"
- Rate impact from 0.0 to 1.0

OUTPUT FORMAT (strict JSON array, no markdown fences):
[
  {{
    "type": "positioning_shift | pricing_change | feature_change",
    "insight": "Detailed, specific strategic insight (2-3 sentences)...",
    "impact": 0.85
  }}
]

Return ONLY the JSON array. No extra text, no code fences, no explanation."""


RECOMMENDATION_PROMPT = """You are a senior competitive strategy advisor.

Based on the competitive insights below about {company_name}'s competitors, generate 3-5 actionable strategic recommendations for {my_company}.

Each recommendation should be specific, actionable, and directly tied to the insights.

═══ COMPETITIVE INSIGHTS ═══
{insights_text}

═══ INSTRUCTIONS ═══
For each recommendation:
- Be specific and actionable (not generic advice like "monitor competitors")
- Explain WHY this action matters based on the evidence
- Rate priority from 0.0 to 1.0

OUTPUT FORMAT (strict JSON array, no markdown fences):
[
  {{
    "recommendation": "Specific actionable recommendation...",
    "reason": "Why this matters based on the competitive intelligence...",
    "priority": 0.85
  }}
]

Return ONLY the JSON array. No extra text, no code fences, no explanation."""


# ══════════════════════════════════════════════════════════
#  ANALYSIS PIPELINE
# ══════════════════════════════════════════════════════════

class AnalysisPipeline:
    """
    2-call Gemini pipeline with data-driven fallback:
      Step 1: Scrape + News → Gemini → Insights (or fallback)
      Step 2: Insights → Gemini → Recommendations (or fallback)
    """

    def __init__(self):
        self.scraper = DetailedCompetitorScraper()
        self.news_fetcher = NewsFetcher()
        self.gemini = GeminiClient()

    async def run(self, request: AnalysisRequest) -> AnalysisReport:
        """Run the analysis pipeline."""
        logger.info(
            "Pipeline starting for '%s' vs %d competitors",
            request.my_company, len(request.competitors),
        )

        all_insights: List[ScoredInsight] = []

        for comp in request.competitors:
            logger.info("Processing competitor: %s (%s)", comp.name, comp.url)
            try:
                # 1. Scrape current website
                scraped = await self.scraper.scrape_detailed(comp.url)

                # 2. Fetch news articles
                news_data = self._fetch_news(comp.name)

                # 3. Extract website sections
                website_data = self._extract_website_data(scraped)

                # 4. Generate insights (Gemini or fallback)
                insights = self._generate_insights(comp.name, news_data, website_data)
                all_insights.extend(insights)
                logger.info("Generated %d insights for %s", len(insights), comp.name)

            except Exception as e:
                logger.error("Failed to process %s: %s", comp.name, str(e), exc_info=True)
                continue

        if not all_insights:
            logger.warning("No insights generated — returning empty report")
            return AnalysisReport(
                my_company=request.my_company,
                competitors_analyzed=[c.name for c in request.competitors],
                insights=[],
                recommendations=[],
                timestamp=datetime.now(UTC),
            )

        # 5. Generate recommendations (Gemini or fallback)
        recommendations = self._generate_recommendations(
            request.my_company, all_insights
        )

        report = AnalysisReport(
            my_company=request.my_company,
            competitors_analyzed=[c.name for c in request.competitors],
            insights=all_insights,
            recommendations=recommendations,
            timestamp=datetime.now(UTC),
        )

        logger.info(
            "Pipeline complete: %d insights, %d recommendations",
            len(report.insights), len(report.recommendations),
        )
        return report

    async def close(self):
        """Clean up resources."""
        await self.scraper.close_browser()

    # ══════════════════════════════════════════════════════════
    #  DATA EXTRACTION
    # ══════════════════════════════════════════════════════════

    def _fetch_news(self, company_name: str) -> str:
        """Fetch news articles and format as text."""
        logger.info("Fetching news for '%s'", company_name)
        raw = self.news_fetcher.fetch_company_news(company_name, max_articles=10)
        articles = raw.get("articles", [])

        if not articles:
            return f"No recent news articles found for {company_name}."

        lines = []
        for i, article in enumerate(articles, 1):
            title = article.get("title", "").strip()
            desc = article.get("description", "").strip()
            published = article.get("publishedAt", "")
            lines.append(f"{i}. [{published}] {title}")
            if desc:
                lines.append(f"   {desc}")
        return "\n".join(lines)

    def _extract_website_data(self, scraped: Any) -> Dict[str, str]:
        """Extract website sections into a dict."""
        if not scraped or not scraped.sections:
            return {k: "None found" for k in [
                "headlines", "subheadlines", "features",
                "value_props", "pricing", "ctas", "social_proof",
            ]}

        s = scraped.sections
        pricing_text = "None found"
        if s.pricing:
            pricing_text = "; ".join(f"{p.plan}: {p.price}" for p in s.pricing[:5])

        return {
            "headlines": "; ".join(s.headline[:3]) if s.headline else "None found",
            "subheadlines": "; ".join(s.subheadline[:5]) if s.subheadline else "None found",
            "features": "; ".join(s.features[:10]) if s.features else "None found",
            "value_props": "; ".join(s.value_props[:5]) if s.value_props else "None found",
            "pricing": pricing_text,
            "ctas": "; ".join(s.cta[:5]) if s.cta else "None found",
            "social_proof": "; ".join(s.social_proof[:3]) if s.social_proof else "None found",
        }

    # ══════════════════════════════════════════════════════════
    #  INSIGHT GENERATION (Gemini → fallback)
    # ══════════════════════════════════════════════════════════

    def _generate_insights(
        self, company_name: str, news_data: str, website_data: Dict[str, str]
    ) -> List[ScoredInsight]:
        """Try Gemini first, fall back to data-driven insights if it fails."""

        # Try Gemini
        if self.gemini.is_available:
            gemini_insights = self._gemini_insights(company_name, news_data, website_data)
            if gemini_insights:
                return gemini_insights
            logger.warning("Gemini failed for insights — using data-driven fallback")

        # Fallback: generate insights directly from the scraped data
        return self._data_driven_insights(company_name, news_data, website_data)

    def _gemini_insights(
        self, company_name: str, news_data: str, website_data: Dict[str, str]
    ) -> List[ScoredInsight]:
        """Call Gemini for insights."""
        prompt = INSIGHT_PROMPT.format(
            company_name=company_name,
            news_data=news_data,
            **website_data,
        )

        raw = self.gemini.generate(prompt)
        if not raw:
            return []

        logger.info("Gemini insights response: %d chars", len(raw))
        parsed = self._parse_json(raw)
        if not parsed or not isinstance(parsed, list):
            return []

        results = []
        valid_types = {"positioning_shift", "pricing_change", "feature_change"}
        for item in parsed:
            itype = item.get("type", "feature_change")
            if itype not in valid_types:
                itype = "feature_change"
            impact = min(max(float(item.get("impact", 0.7)), 0.0), 1.0)
            results.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type=itype,
                insight=item.get("insight", ""),
                evidence=[],
                novelty=impact,
                frequency=0.0,
                impact=impact,
                source_weight=0.9,
                final_score=impact,
            ))
        return results

    def _data_driven_insights(
        self, company_name: str, news_data: str, website_data: Dict[str, str]
    ) -> List[ScoredInsight]:
        """
        Generate insights directly from data when Gemini is unavailable.
        Analyzes the actual scraped content to produce meaningful observations.
        """
        insights: List[ScoredInsight] = []

        # Insight 1: Positioning from headline + subheadlines
        headline = website_data.get("headlines", "")
        if headline and headline != "None found":
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="positioning_shift",
                insight=f"{company_name} positions itself with the headline: \"{headline}\". "
                        f"Their subheadlines emphasize: {website_data.get('subheadlines', 'N/A')}. "
                        f"This messaging focuses on their core value proposition to prospective customers.",
                evidence=[],
                novelty=0.8, frequency=0.0, impact=0.8,
                source_weight=0.7, final_score=0.75,
            ))

        # Insight 2: Feature landscape
        features = website_data.get("features", "")
        if features and features != "None found":
            feature_count = len(features.split(";"))
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="feature_change",
                insight=f"{company_name} currently highlights {feature_count} key features on their website: "
                        f"{features[:200]}. These capabilities define their competitive positioning in the market.",
                evidence=[],
                novelty=0.7, frequency=0.0, impact=0.7,
                source_weight=0.7, final_score=0.7,
            ))

        # Insight 3: Pricing signals
        pricing = website_data.get("pricing", "")
        if pricing and pricing != "None found":
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="pricing_change",
                insight=f"{company_name}'s current pricing structure: {pricing}. "
                        f"Their CTAs ({website_data.get('ctas', 'N/A')}) suggest their conversion strategy and target customer segment.",
                evidence=[],
                novelty=0.8, frequency=0.0, impact=0.85,
                source_weight=0.7, final_score=0.78,
            ))

        # Insight 4: News context
        if news_data and "No recent news" not in news_data:
            # Extract first 2 news headlines
            news_lines = [l for l in news_data.split("\n") if l.strip() and not l.startswith("   ")]
            top_news = "; ".join(news_lines[:3])
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="positioning_shift",
                insight=f"Recent news coverage of {company_name}: {top_news}. "
                        f"Meanwhile their website emphasizes: \"{headline}\". "
                        f"The contrast between public coverage and self-positioning reveals their strategic priorities.",
                evidence=[],
                novelty=0.9, frequency=0.0, impact=0.8,
                source_weight=0.6, final_score=0.72,
            ))

        # Insight 5: Value proposition analysis
        value_props = website_data.get("value_props", "")
        if value_props and value_props != "None found":
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="feature_change",
                insight=f"{company_name}'s value propositions center on: {value_props[:200]}. "
                        f"Their social proof ({website_data.get('social_proof', 'N/A')}) reinforces these claims. "
                        f"This combination targets enterprise-level decision makers seeking validated solutions.",
                evidence=[],
                novelty=0.7, frequency=0.0, impact=0.75,
                source_weight=0.7, final_score=0.72,
            ))

        if not insights:
            # Absolute minimum fallback
            insights.append(ScoredInsight(
                insight_id=f"ins_{uuid4().hex[:8]}",
                company=company_name,
                type="positioning_shift",
                insight=f"Analysis of {company_name}'s digital presence and recent news coverage. "
                        f"Website data and news context collected for ongoing competitive monitoring.",
                evidence=[],
                novelty=0.5, frequency=0.0, impact=0.5,
                source_weight=0.5, final_score=0.5,
            ))

        logger.info("Generated %d data-driven insights for %s", len(insights), company_name)
        return insights

    # ══════════════════════════════════════════════════════════
    #  RECOMMENDATION GENERATION (Gemini → fallback)
    # ══════════════════════════════════════════════════════════

    def _generate_recommendations(
        self, my_company: str, insights: List[ScoredInsight]
    ) -> List[RecommendationOutput]:
        """Try Gemini first, fall back to data-driven recommendations."""

        if self.gemini.is_available:
            gemini_recs = self._gemini_recommendations(my_company, insights)
            if gemini_recs:
                return gemini_recs
            logger.warning("Gemini failed for recommendations — using fallback")

        return self._data_driven_recommendations(my_company, insights)

    def _gemini_recommendations(
        self, my_company: str, insights: List[ScoredInsight]
    ) -> List[RecommendationOutput]:
        """Call Gemini for recommendations."""
        insights_text = "\n".join(
            f"[{ins.company}] ({ins.type}): {ins.insight}" for ins in insights
        )
        companies = ", ".join(set(ins.company for ins in insights))

        prompt = RECOMMENDATION_PROMPT.format(
            company_name=companies,
            my_company=my_company,
            insights_text=insights_text,
        )

        raw = self.gemini.generate(prompt)
        if not raw:
            return []

        logger.info("Gemini recommendations response: %d chars", len(raw))
        parsed = self._parse_json(raw)
        if not parsed or not isinstance(parsed, list):
            return []

        recs = []
        for item in parsed:
            priority = min(max(float(item.get("priority", 0.5)), 0.0), 1.0)
            recs.append(RecommendationOutput(
                recommendation_id=f"rec_{uuid4().hex[:8]}",
                recommendation=item.get("recommendation", ""),
                reason=item.get("reason", ""),
                based_on=[ins.insight_id for ins in insights[:3]],
                priority=priority,
            ))
        return recs

    def _data_driven_recommendations(
        self, my_company: str, insights: List[ScoredInsight]
    ) -> List[RecommendationOutput]:
        """
        Generate recommendations from insights when Gemini is unavailable.
        Each recommendation is tied to specific insight data.
        """
        recs: List[RecommendationOutput] = []
        companies = set(ins.company for ins in insights)

        # Rec based on positioning insights
        positioning = [i for i in insights if i.type == "positioning_shift"]
        if positioning:
            comp_names = ", ".join(set(i.company for i in positioning))
            recs.append(RecommendationOutput(
                recommendation_id=f"rec_{uuid4().hex[:8]}",
                recommendation=f"Conduct a positioning audit comparing {my_company}'s messaging against {comp_names}'s current positioning to identify differentiation gaps.",
                reason=f"Competitors are actively positioning with messaging like: \"{positioning[0].insight[:150]}...\". Understanding these signals helps {my_company} refine its own value proposition.",
                based_on=[i.insight_id for i in positioning[:2]],
                priority=0.85,
            ))

        # Rec based on pricing insights
        pricing = [i for i in insights if i.type == "pricing_change"]
        if pricing:
            recs.append(RecommendationOutput(
                recommendation_id=f"rec_{uuid4().hex[:8]}",
                recommendation=f"Review {my_company}'s pricing strategy in light of competitor pricing signals to ensure competitive positioning.",
                reason=f"Pricing intelligence: {pricing[0].insight[:150]}. This data should inform {my_company}'s pricing decisions.",
                based_on=[i.insight_id for i in pricing[:2]],
                priority=0.80,
            ))

        # Rec based on feature insights
        features = [i for i in insights if i.type == "feature_change"]
        if features:
            comp_names = ", ".join(set(i.company for i in features))
            recs.append(RecommendationOutput(
                recommendation_id=f"rec_{uuid4().hex[:8]}",
                recommendation=f"Map {my_company}'s feature set against {comp_names}'s capabilities to identify feature parity gaps and innovation opportunities.",
                reason=f"Competitive feature analysis reveals: {features[0].insight[:150]}. Identifying gaps ensures {my_company} stays competitive.",
                based_on=[i.insight_id for i in features[:2]],
                priority=0.75,
            ))

        # General strategic rec
        if insights:
            recs.append(RecommendationOutput(
                recommendation_id=f"rec_{uuid4().hex[:8]}",
                recommendation=f"Set up automated weekly monitoring of {', '.join(companies)} to track positioning, pricing, and feature changes over time.",
                reason=f"This analysis captured {len(insights)} competitive signals. Continuous monitoring will detect future changes early, giving {my_company} a strategic advantage.",
                based_on=[i.insight_id for i in insights[:3]],
                priority=0.70,
            ))

        return recs

    # ══════════════════════════════════════════════════════════
    #  JSON PARSER
    # ══════════════════════════════════════════════════════════

    def _parse_json(self, raw: str) -> Any:
        """Parse JSON from Gemini, handling markdown fences."""
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error("JSON parse error: %s | Raw: %s", e, cleaned[:300])
            return None
