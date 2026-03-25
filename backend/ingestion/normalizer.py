from typing import Dict, Any, List
from datetime import datetime
from backend.ingestion.schema import UnifiedData, DataSource

class DataNormalizer:
    @staticmethod
    def normalize_scraped_data(raw_data: Dict[str, Any], competitor_id: str, competitor_name: str) -> UnifiedData:
        """Converts raw scraped data into UnifiedData."""
        source = DataSource(
            name="Playwright Scraper",
            url=raw_data.get("url"),
            timestamp=datetime.utcnow()
        )
        
        # Extract features/content
        content = {
            "title": raw_data.get("title"),
            "description": raw_data.get("meta_description"),
            "key_headers": raw_data.get("headers", {}).get("h1", [])[:3],
            "pricing_hints": raw_data.get("pricing_text", []),
            "summary": raw_data.get("body_text", "")[:500] 
        }
        
        return UnifiedData(
            competitor_id=competitor_id,
            competitor_name=competitor_name,
            data_type="web_snapshot",
            content=content,
            raw_payload=raw_data,
            source=source
        )

    @staticmethod
    def normalize_reddit_post(post_data: Dict[str, Any], competitor_id: str, competitor_name: str) -> UnifiedData:
        """Converts raw Reddit post data into UnifiedData."""
        source = DataSource(
            name="Reddit API",
            url=post_data.get("url"),
            timestamp=datetime.fromtimestamp(post_data.get("created_utc", datetime.utcnow().timestamp()))
        )
        
        content = {
            "post_id": post_data.get("id"),
            "title": post_data.get("title"),
            "text": post_data.get("selftext"),
            "subreddit": post_data.get("subreddit")
        }
        
        return UnifiedData(
            competitor_id=competitor_id,
            competitor_name=competitor_name,
            data_type="social_sentiment",
            content=content,
            raw_payload=post_data,
            source=source
        )

    @staticmethod
    def normalize_trend_data(trend_data: Dict[str, Any], competitor_id: str, competitor_name: str) -> UnifiedData:
        """Converts raw trend data into UnifiedData."""
        source = DataSource(
            name="Google Trends API",
            timestamp=datetime.utcnow()
        )
        
        return UnifiedData(
            competitor_id=competitor_id,
            competitor_name=competitor_name,
            data_type="market_trend",
            content=trend_data,
            raw_payload=trend_data,
            source=source
        )
