import asyncio
from playwright.async_api import async_playwright
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup
import logging
from datetime import datetime
import json
import os
from openai import OpenAI
from backend.ingestion.schema import DetailedWebsiteData, WebsiteSections, PricingPlan

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DetailedCompetitorScraper:
    def __init__(self):
        self.browser = None
        self.openai_client = None
        if os.getenv("OPENAI_API_KEY"):
            self.openai_client = OpenAI()

    async def init_browser(self):
        if not self.browser:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=True)

    async def close_browser(self):
        if self.browser:
            await self.browser.close()
            await self.playwright.stop()

    async def scrape_detailed(self, url: str) -> DetailedWebsiteData:
        """
        Scrapes a given URL and extracts structured data.
        """
        logger.info(f"Scraping Detailed URL: {url}")
        await self.init_browser()
        page = await self.browser.new_page(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        try:
            # Use domcontentloaded instead of networkidle to avoid hanging on heavy sites
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            # Give JS a moment to render dynamic content
            await page.wait_for_timeout(3000)
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')

            # Determine page type
            page_type = "landing"
            if "pricing" in url.lower():
                page_type = "pricing"
            elif "product" in url.lower():
                page_type = "product"

            # 1. Headline (h1)
            headlines = [h.get_text(strip=True) for h in soup.find_all('h1')]
            
            # 2. Subheadline (usually h2 or lead text)
            subheadlines = [h.get_text(strip=True) for h in soup.find_all('h2')][:5]

            # 3. Features
            features = self._extract_features(soup)

            # 4. CTA
            ctas = self._extract_ctas(soup)

            # 5. Social Proof
            social_proof = self._extract_social_proof(soup)

            # 6. Integrations
            integrations = self._extract_integrations(soup)

            # 7. Pricing (Crucial)
            pricing = await self._extract_pricing(soup, content)

            sections = WebsiteSections(
                headline=headlines,
                subheadline=subheadlines,
                features=features,
                pricing=pricing,
                cta=ctas,
                value_props=self._extract_value_props(soup),
                social_proof=social_proof,
                integrations=integrations,
                faq=self._extract_faq(soup)
            )

            return DetailedWebsiteData(
                company=self._extract_company_name(soup, url),
                page_type=page_type,
                sections=sections,
                metadata={"url": url}
            )
        except Exception as e:
            logger.error(f"Error scraping {url}: {e}")
            raise e
        finally:
            await page.close()

    def _extract_company_name(self, soup, url):
        # 1. Try meta property="og:site_name"
        og_site = soup.find('meta', property='og:site_name')
        if og_site and og_site.get('content'): return og_site['content']
        
        # 2. Try meta name="application-name"
        app_name = soup.find('meta', attrs={"name": "application-name"})
        if app_name and app_name.get('content'): return app_name['content']

        # 3. Try title tag - usually Company | Description or Description - Company
        title = soup.find('title')
        if title: 
            t_text = title.get_text()
            # Split by common separators
            parts = [p.strip() for p in t_text.replace('|', '-').replace(':', '-').split('-')]
            # Often the shortest part that isn't empty is the company name
            potential_names = [p for p in parts if p and len(p) > 2]
            if potential_names:
                # Heuristic: Pick the shortest one if it's likely a brand, or the first one
                brand = min(potential_names, key=len)
                if brand: return brand
        
        # 4. Fallback to domain
        from urllib.parse import urlparse
        domain = urlparse(url).netloc
        return domain.replace('www.', '').split('.')[0].capitalize()

    def _extract_features(self, soup) -> List[str]:
        features = []
        # Look for lists near "features" or in typical feature blocks
        for li in soup.find_all('li'):
            text = li.get_text(strip=True)
            if 5 < len(text) < 100:
                features.append(text)
        return list(set(features))[:15]

    def _extract_ctas(self, soup) -> List[str]:
        ctas = []
        # Look for buttons/links with CTA keywords
        keywords = ['start', 'get', 'try', 'book', 'demo', 'sign up', 'free']
        for btn in soup.find_all(['button', 'a']):
            text = btn.get_text(strip=True)
            if any(k in text.lower() for k in keywords) and 2 < len(text) < 30:
                ctas.append(text)
        return list(set(ctas))[:5]

    def _extract_social_proof(self, soup) -> List[str]:
        proof = []
        # Look for "trusted by", "customers", "reviews"
        keywords = ['trusted by', 'used by', 'companies', 'customers']
        for tag in soup.find_all(['h2', 'h3', 'p', 'span']):
            text = tag.get_text(strip=True)
            if any(k in text.lower() for k in keywords) and len(text) < 100:
                proof.append(text)
        return list(set(proof))[:5]

    def _extract_integrations(self, soup) -> List[str]:
        # Often in lists or special sections
        integrations = []
        integration_keywords = ['slack', 'zapier', 'salesforce', 'hubspot', 'jira', 'google', 'microsoft']
        for text in soup.get_text().split('\n'):
            t = text.strip().lower()
            if any(k == t for k in integration_keywords):
                integrations.append(t.capitalize())
        return list(set(integrations))[:10]

    def _extract_value_props(self, soup) -> List[str]:
        props = []
        # Usually in h3 or strong tags
        for tag in soup.find_all(['h3', 'strong']):
            text = tag.get_text(strip=True)
            if 10 < len(text) < 100:
                props.append(text)
        return list(set(props))[:5]

    def _extract_faq(self, soup) -> List[Dict[str, str]]:
        # Simplified FAQ extraction
        faqs = []
        return faqs

    async def _extract_pricing(self, soup, html_content) -> List[PricingPlan]:
        """Extracts pricing plans using rules or LLM if available."""
        if self.openai_client:
            return await self._extract_pricing_llm(html_content)
        
        # Simple rule fallback
        plans = []
        pricing_keywords = ['$', '€', '/mo', '/year', 'starting at']
        # Look for potential pricing cards
        for div in soup.find_all('div'):
            text = div.get_text(strip=True)
            if any(k in text for k in pricing_keywords) and len(text) < 500:
                # Heuristic: if it contains a price-like string and is short, it might be a plan base
                pass
        return plans

    async def _extract_pricing_llm(self, html_content) -> List[PricingPlan]:
        # Use LLM for precise extraction if available
        # To save tokens, we could truncate or just use a snippet, 
        # but for now we'll assume a reasonable page size
        prompt = f"""
        Extract pricing plans from the following HTML content of a SaaS website.
        Return ONLY a JSON list of objects with "plan", "price", and "features" (list of strings).
        If no pricing is found, return [].
        
        HTML:
        {html_content[:15000]} 
        """
        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4o", # or gpt-3.5-turbo
                messages=[{"role": "user", "content": prompt}],
                response_format={ "type": "json_object" }
            )
            data = json.loads(response.choices[0].message.content)
            # Ensure it matches the schema
            plans = []
            for p in data.get("pricing", data.get("plans", [])):
                plans.append(PricingPlan(
                    plan=p.get("plan", "Unknown"),
                    price=p.get("price", "N/A"),
                    features=p.get("features", [])
                ))
            return plans
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
            return []

async def test():
    scraper = DetailedCompetitorScraper()
    # Replace with a real URL to test
    # data = await scraper.scrape_detailed("https://example.com/pricing")
    # print(data.json(indent=2))
    await scraper.close_browser()

if __name__ == "__main__":
    asyncio.run(test())
