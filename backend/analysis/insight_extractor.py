"""
Insight Extraction Module (Submodule 1)

Extracts structured strategic insights from raw before/after competitor changes
using LLM (OpenAI GPT-4o / Groq Llama).

Usage:
    extractor = InsightExtractor()
    insight = await extractor.extract(change_set)
"""

import json
import logging
import os
import asyncio
from datetime import datetime
from typing import List, Optional

from dotenv import load_dotenv

# LLM clients — try importing each, skip if not installed
try:
    from google import genai  # pyre-ignore[21]
    HAS_GEMINI = True
except ImportError:
    HAS_GEMINI = False

try:
    from openai import OpenAI  # pyre-ignore[21]
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

try:
    from groq import Groq  # pyre-ignore[21]
    HAS_GROQ = True
except ImportError:
    HAS_GROQ = False

from backend.analysis.models import (  # pyre-ignore[21]
    ChangeSet,
    Change,
    Evidence,
    Insight,
    InsightType,
    SourceType,
)

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  System Prompt
# ──────────────────────────────────────────────

SYSTEM_PROMPT = """You are a senior competitive intelligence analyst.

Your task is to analyze before/after changes detected on a competitor's website or
data source and produce structured strategic insights.

RULES:
1. Classify the change into EXACTLY one type:
   - "positioning_shift" → messaging, value props, taglines, branding changes
   - "pricing_change"    → price, plan tiers, discounts, billing model changes
   - "feature_change"    → new features, removed features, capability updates

2. Write a detailed, business-meaningful insight (2-4 sentences).
   - Explain WHAT changed, WHY it matters strategically, and WHAT it signals.
   - Be specific. Avoid generic statements.

3. Map each change to evidence (before/after/url/timestamp).

OUTPUT FORMAT (strict JSON, no markdown):
{
  "type": "positioning_shift | pricing_change | feature_change",
  "insight": "Detailed strategic insight..."
}

Return ONLY the JSON object. No extra text, no code fences."""


# ──────────────────────────────────────────────
#  LLM Client Abstraction (Gemini > OpenAI > Groq)
# ──────────────────────────────────────────────

class LLMClient:
    """Thin wrapper that picks Gemini, OpenAI, or Groq based on available API keys.
    
    Priority: GEMINI_API_KEY > OPENAI_API_KEY > GROQ_API_KEY
    """

    def __init__(self):
        self.provider: Optional[str] = None
        self.client = None
        self.model: str = ""

        gemini_key = os.getenv("GEMINI_API_KEY")
        openai_key = os.getenv("OPENAI_API_KEY")
        groq_key = os.getenv("GROQ_API_KEY")

        if gemini_key and HAS_GEMINI:
            self.client = genai.Client(api_key=gemini_key)
            self.provider = "gemini"
            self.model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
            logger.info("LLMClient: Using Gemini (%s)", self.model)
        elif openai_key and HAS_OPENAI:
            self.client = OpenAI(api_key=openai_key)
            self.provider = "openai"
            self.model = os.getenv("OPENAI_MODEL", "gpt-4o")
            logger.info("LLMClient: Using OpenAI (%s)", self.model)
        elif groq_key and HAS_GROQ:
            self.client = Groq(api_key=groq_key)
            self.provider = "groq"
            self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
            logger.info("LLMClient: Using Groq (%s)", self.model)
        else:
            logger.warning(
                "LLMClient: No API key found. "
                "Set GEMINI_API_KEY, OPENAI_API_KEY, or GROQ_API_KEY in .env"
            )

    @property
    def is_available(self) -> bool:
        return self.client is not None

    def chat(self, system: str, user: str, temperature: float = 0.2) -> str:
        """Send a chat completion request and return the assistant message content."""
        if self.provider == "gemini":
            # Gemini uses a combined prompt (system + user)
            combined_prompt = f"{system}\n\n---\n\n{user}"
            response = self.client.models.generate_content(
                model=self.model,
                contents=combined_prompt,
                config={
                    "temperature": temperature,
                    "max_output_tokens": 1024,
                },
            )
            return response.text.strip()
        else:
            # OpenAI / Groq share the same chat completions API
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
            )
            return response.choices[0].message.content.strip()


# ──────────────────────────────────────────────
#  Insight Extractor
# ──────────────────────────────────────────────

class InsightExtractor:
    """
    Extracts structured Insight objects from a ChangeSet using an LLM.

    Supports:
        - OpenAI (GPT-4o / GPT-3.5-turbo)
        - Groq  (Llama 3.3 70B / Mixtral)

    Falls back to rule-based extraction if no API key is configured.
    """

    MAX_RETRIES = 3
    RETRY_DELAY = 1.5  # seconds

    def __init__(self):
        self.llm = LLMClient()

    # ── Public API ────────────────────────────

    async def extract(self, change_set: ChangeSet) -> List[Insight]:
        """
        Extract insights from a ChangeSet.

        Args:
            change_set: Input from teammates (company, changes, source_type)

        Returns:
            List of Insight objects with evidence mapping.
        """
        if not change_set.changes:
            logger.info("No changes to analyze for %s", change_set.company)
            return []

        if self.llm.is_available:
            return await self._extract_llm(change_set)
        else:
            logger.warning("No LLM available — using rule-based fallback")
            return self._extract_rules(change_set)

    # ── LLM-based Extraction ─────────────────

    async def _extract_llm(self, change_set: ChangeSet) -> List[Insight]:
        """Extract insights using the configured LLM with retry handling."""
        insights: List[Insight] = []

        for change in change_set.changes:
            user_prompt = self._build_prompt(change_set.company, change, change_set.source_type)

            raw_response = await self._call_with_retry(user_prompt)
            if not raw_response:
                logger.error("LLM extraction failed after retries for change: %s", change.url)
                # Fallback for this specific change
                insights.append(self._rule_based_single(change_set, change))
                continue

            parsed = self._parse_response(raw_response, change_set, change)
            if parsed:
                insights.append(parsed)
            else:
                insights.append(self._rule_based_single(change_set, change))

        return insights

    async def _call_with_retry(self, user_prompt: str) -> Optional[str]:
        """Call the LLM with exponential backoff retry."""
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                logger.info("LLM call attempt %d/%d", attempt, self.MAX_RETRIES)
                result = self.llm.chat(SYSTEM_PROMPT, user_prompt)
                return result
            except Exception as e:
                logger.warning("LLM call attempt %d failed: %s", attempt, str(e))
                if attempt < self.MAX_RETRIES:
                    delay = self.RETRY_DELAY * (2 ** (attempt - 1))
                    logger.info("Retrying in %.1fs...", delay)
                    await asyncio.sleep(delay)
        return None

    # ── Prompt Builder ───────────────────────

    def _build_prompt(self, company: str, change: Change, source_type: SourceType) -> str:
        return f"""Analyze this competitor change:

COMPANY: {company}
SOURCE TYPE: {source_type.value}
URL: {change.url}

BEFORE:
\"\"\"{change.before}\"\"\"

AFTER:
\"\"\"{change.after}\"\"\"

Classify the type of change and provide a detailed strategic insight."""

    # ── Response Parser ──────────────────────

    def _parse_response(
        self, raw: str, change_set: ChangeSet, change: Change
    ) -> Optional[Insight]:
        """Parse LLM JSON response into an Insight object."""
        try:
            # Strip potential markdown code fences
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]
            cleaned = cleaned.strip()

            data = json.loads(cleaned)

            # Validate insight type
            insight_type = data.get("type", "").lower().strip()
            if insight_type not in [e.value for e in InsightType]:
                logger.warning("Unknown insight type '%s', defaulting to feature_change", insight_type)
                insight_type = InsightType.FEATURE_CHANGE.value

            return Insight(
                company=change_set.company,
                type=InsightType(insight_type),
                insight=data.get("insight", "Insight extraction completed."),
                evidence=[
                    Evidence(
                        before=change.before,
                        after=change.after,
                        url=change.url,
                        timestamp=change.timestamp,
                    )
                ],
                source_type=change_set.source_type,
            )
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error("Failed to parse LLM response: %s | Raw: %s", e, raw[:200])
            return None

    # ── Rule-based Fallback ──────────────────

    def _extract_rules(self, change_set: ChangeSet) -> List[Insight]:
        """Simple keyword-based fallback when no LLM is available."""
        return [
            self._rule_based_single(change_set, change)
            for change in change_set.changes
        ]

    def _rule_based_single(self, change_set: ChangeSet, change: Change) -> Insight:
        """Classify a single change using keyword heuristics."""
        combined = f"{change.before} {change.after}".lower()

        # Classify
        pricing_kw = ["price", "pricing", "$", "€", "plan", "tier", "month", "annual", "free", "discount"]
        feature_kw = ["feature", "launch", "new", "integration", "api", "support", "dashboard"]

        if any(k in combined for k in pricing_kw):
            change_type = InsightType.PRICING_CHANGE
        elif any(k in combined for k in feature_kw):
            change_type = InsightType.FEATURE_CHANGE
        else:
            change_type = InsightType.POSITIONING_SHIFT

        return Insight(
            company=change_set.company,
            type=change_type,
            insight=(
                f"{change_set.company} changed their {change_type.value.replace('_', ' ')}: "
                f"from '{change.before[:80]}' to '{change.after[:80]}'. "
                f"This suggests a strategic shift in their market approach."
            ),
            evidence=[
                Evidence(
                    before=change.before,
                    after=change.after,
                    url=change.url,
                    timestamp=change.timestamp,
                )
            ],
            source_type=change_set.source_type,
        )


# ──────────────────────────────────────────────
#  Quick Test
# ──────────────────────────────────────────────

async def _test():
    extractor = InsightExtractor()

    sample = ChangeSet(
        company="Notion",
        changes=[
            Change(
                before="Simple workspace for notes and docs",
                after="AI-powered workspace for every team",
                url="https://notion.so",
                timestamp=datetime.utcnow(),
            ),
            Change(
                before="$8/month per member",
                after="$10/month per member",
                url="https://notion.so/pricing",
                timestamp=datetime.utcnow(),
            ),
        ],
        source_type=SourceType.WEBSITE,
    )

    insights = await extractor.extract(sample)
    for ins in insights:
        print(json.dumps(ins.dict(), indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(_test())
