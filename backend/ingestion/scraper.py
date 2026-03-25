import asyncio
from playwright.async_api import async_playwright
from typing import Dict, Any, List
from bs4 import BeautifulSoup
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CompetitorScraper:
    def __init__(self):
        self.browser = None

    async def init_browser(self):
        if not self.browser:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=True)

    async def close_browser(self):
        if self.browser:
            await self.browser.close()
            await self.playwright.stop()

    async def scrape_url(self, url: str) -> Dict[str, Any]:
        """
        Scrapes a given URL and returns raw data.
        """
        logger.info(f"Scraping URL: {url}")
        await self.init_browser()
        page = await self.browser.new_page()
        
        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')

            # Basic extraction - can be specialized per competitor
            data = {
                "title": await page.title(),
                "meta_description": soup.find('meta', attrs={'name': 'description'})['content'] if soup.find('meta', attrs={'name': 'description'}) else "",
                "headers": {
                    "h1": [h.get_text(strip=True) for h in soup.find_all('h1')],
                    "h2": [h.get_text(strip=True) for h in soup.find_all('h2')],
                },
                "pricing_text": self._extract_pricing_hints(soup),
                "body_text": soup.get_text(separator=' ', strip=True)[:5000],  # Limit text for initial pass
                "url": url
            }
            return data
        except Exception as e:
            logger.error(f"Error scraping {url}: {e}")
            return {"error": str(e), "url": url}
        finally:
            await page.close()

    def _extract_pricing_hints(self, soup: BeautifulSoup) -> List[str]:
        """Simple heuristic to find pricing-related text blocks."""
        hints = []
        pricing_keywords = ['price', 'pricing', 'monthly', 'annual', 'cost', '$', '€', 'plan']
        for text in soup.find_all(text=True):
            if any(keyword in text.lower() for keyword in pricing_keywords):
                if len(text.strip()) > 2:
                    hints.append(text.strip())
        return list(set(hints))[:10]

async def main():
    scraper = CompetitorScraper()
    # Example usage:
    # data = await scraper.scrape_url("https://example-competitor.com")
    # print(data)
    await scraper.close_browser()

if __name__ == "__main__":
    asyncio.run(main())
