import json
import os
from datetime import datetime
from backend.ingestion.normalizer import DataNormalizer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def generate_mock_normalized_data():
    normalizer = DataNormalizer()
    
    # Mock Raw Data from Scraper
    raw_scraped = {
        "url": "https://compete-x.ai/pricing",
        "title": "Compete-X Pricing Plans",
        "meta_description": "Affordable AI market intelligence for everyone.",
        "headers": {"h1": ["Pricing Plans"], "h2": ["Starter", "Pro", "Enterprise"]},
        "pricing_text": ["$49/month", "$199/month", "Contact us for enterprise"],
        "body_text": "Compete-X offers the best AI-driven insights..."
    }
    
    # Mock Raw Data from Reddit
    raw_reddit = {
        "id": "post_101",
        "title": "Is Compete-X worth it?",
        "selftext": "I've been using Compete-X for a month and I'm not sure if the insights are accurate enough compared to traditional methods.",
        "subreddit": "marketresearch",
        "created_utc": 1711382400.0,
        "url": "https://reddit.com/r/marketresearch/comments/post_101"
    }

    # Mock Raw Data from Trends
    raw_trends = {
        "keyword": "Compete-X",
        "search_scores": {"2024-01": 20, "2024-02": 25, "2024-03": 85},
        "related_topics": ["AI tools", "Competitive intelligence"]
    }

    # Normalize
    data_points = [
        normalizer.normalize_scraped_data(raw_scraped, "comp_1", "Compete-X").dict(),
        normalizer.normalize_reddit_post(raw_reddit, "comp_1", "Compete-X").dict(),
        normalizer.normalize_trend_data(raw_trends, "comp_1", "Compete-X").dict()
    ]

    # Handle datetime serialization
    def json_serial(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError ("Type %s not serializable" % type(obj))

    output = {
        "snapshot_id": "snap_20240325_001",
        "timestamp": datetime.utcnow().isoformat(),
        "data_points": data_points
    }

    output_path = os.path.join(BASE_DIR, "mock_data", "normalized.json")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(output, f, indent=4, default=json_serial)

if __name__ == "__main__":
    generate_mock_normalized_data()
    print("Mock data generated at mock_data/normalized.json")

