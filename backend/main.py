import os
import json
import logging
from datetime import datetime
from typing import Dict

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from backend.ingestion.normalizer import DataNormalizer
from backend.ingestion.scraper import DetailedCompetitorScraper
from backend.ingestion.api_sources.news_fetcher import NewsFetcher
from backend.ingestion.api_sources.review_fetcher import ReviewFetcher
from backend.ingestion.api_sources.normalizer import APISourceNormalizer
from backend.analysis.models import AnalysisRequest
from backend.analysis.pipeline import AnalysisPipeline
from generate_mock import generate_mock_normalized_data

logger = logging.getLogger(__name__)

app = FastAPI(title="CompeteSense API")

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOCK_DATA_PATH = os.path.join(BASE_DIR, "mock_data", "normalized.json")

# ── In-Memory Report Storage ──
# In production, this would be a database (PostgreSQL/MongoDB)
reports_store: Dict[str, dict] = {}


@app.get("/")
async def root():
    return {"message": "CompeteSense API is running"}

@app.get("/api/data")
async def get_data():
    if not os.path.exists(MOCK_DATA_PATH):
        generate_mock_normalized_data()
    try:
        with open(MOCK_DATA_PATH, "r") as f:
            data = json.load(f)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/ingest")
async def trigger_ingestion():
    try:
        generate_mock_normalized_data()
        with open(MOCK_DATA_PATH, "r") as f:
            data = json.load(f)
        return {"status": "success", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/scrape")
async def scrape_url(payload: dict):
    url = payload.get("url")
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    scraper = DetailedCompetitorScraper()
    try:
        data = await scraper.scrape_detailed(url)
        if data is None:
            raise HTTPException(
                status_code=422,
                detail="Page classified as irrelevant (leaderboard, forum, rankings). No business content extracted."
            )
        return data.dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await scraper.close_browser()


@app.post("/api/scrape-and-store")
async def scrape_and_store(payload: dict):
    """
    Person 1 → Person 2 integration endpoint.
    Scrapes a URL, converts to UnifiedData, stores snapshot in Supabase,
    and runs change detection.
    """
    url = payload.get("url")
    competitor_id = payload.get("competitor_id", "unknown")
    competitor_name = payload.get("competitor_name", "Unknown")
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")

    scraper = DetailedCompetitorScraper()
    try:
        # Step 1: Scrape
        scraped_data = await scraper.scrape_detailed(url)
        if scraped_data is None:
            raise HTTPException(
                status_code=422,
                detail="Page classified as irrelevant (leaderboard, forum, rankings). No business content extracted."
            )

        # Step 2: Store in Supabase + run change detection
        from backend.storage.snapshot_store import SnapshotStore
        store = SnapshotStore()
        result = store.save_scraped_snapshot(scraped_data, competitor_id, competitor_name)

        return {
            "status": "success",
            "company": scraped_data.company,
            "snapshot_stored": True,
            "changes_detected": result.get("changes", []),
            "sections_stored": result.get("sections_count", 0),
        }
    except HTTPException:
        raise
    except ConnectionError as e:
        # Supabase not configured — scrape only
        scraped_data_raw = await scraper.scrape_detailed(url)
        return {
            "status": "partial",
            "message": "Scraped OK but Supabase not configured",
            "company": scraped_data_raw.company if scraped_data_raw else "Unknown",
            "data": scraped_data_raw.dict() if scraped_data_raw else {},
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await scraper.close_browser()


# ──────────────────────────────────────────────
#  API Source Ingestion (News + Reviews)
# ──────────────────────────────────────────────

@app.post("/api/ingest-news")
async def ingest_news(payload: dict):
    """
    Fetch news articles for a company via GNews API,
    normalize, store snapshots, and run change detection.
    """
    company_name = payload.get("company_name")
    if not company_name:
        raise HTTPException(status_code=400, detail="company_name is required")

    from_date = payload.get("from_date")
    to_date = payload.get("to_date")
    max_articles = payload.get("max_articles", 10)

    try:
        # Fetch
        fetcher = NewsFetcher()
        raw_news = fetcher.fetch_company_news(
            company_name, max_articles=max_articles,
            from_date=from_date, to_date=to_date,
        )

        # Normalize
        normalizer = APISourceNormalizer()
        records = normalizer.normalize_news(raw_news)

        if not records:
            return {
                "status": "empty",
                "company": company_name,
                "message": raw_news.get("error", "No articles found"),
                "records_stored": 0,
            }

        # Store + change detect
        stored, changes = _store_api_records(company_name, records)

        return {
            "status": "success",
            "company": company_name,
            "articles_fetched": len(raw_news.get("articles", [])),
            "records_stored": stored,
            "changes_detected": len(changes),
            "changes": changes,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ingest-reviews")
async def ingest_reviews(payload: dict):
    """
    Fetch customer reviews for a company via Trustpilot,
    normalize, store snapshots, and run change detection.
    """
    company_name = payload.get("company_name")
    if not company_name:
        raise HTTPException(status_code=400, detail="company_name is required")

    max_reviews = payload.get("max_reviews", 20)

    try:
        # Fetch
        fetcher = ReviewFetcher()
        raw_reviews = fetcher.fetch_reviews(company_name, max_reviews=max_reviews)

        # Normalize
        normalizer = APISourceNormalizer()
        records = normalizer.normalize_reviews(raw_reviews)

        if not records:
            return {
                "status": "empty",
                "company": company_name,
                "message": raw_reviews.get("error", "No reviews found"),
                "records_stored": 0,
            }

        # Store + change detect
        stored, changes = _store_api_records(company_name, records)

        return {
            "status": "success",
            "company": company_name,
            "reviews_fetched": len(raw_reviews.get("reviews", [])),
            "trust_score": raw_reviews.get("trust_score"),
            "records_stored": stored,
            "changes_detected": len(changes),
            "changes": changes,
            "is_mock": raw_reviews.get("mock", False),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ingest-apis")
async def ingest_all_apis(payload: dict):
    """
    Fetch news + reviews for multiple competitors in one call.
    Solves the cold-start problem by bulk-loading historical data.

    Body:
    {
        "competitors": ["Stripe", "Notion", "Linear"],
        "include_news": true,
        "include_reviews": true
    }
    """
    competitors = payload.get("competitors", [])
    if not competitors:
        raise HTTPException(status_code=400, detail="competitors list is required")

    include_news = payload.get("include_news", True)
    include_reviews = payload.get("include_reviews", True)

    results = []

    for company in competitors:
        company_result = {"company": company, "news": None, "reviews": None}

        try:
            if include_news:
                fetcher = NewsFetcher()
                raw_news = fetcher.fetch_company_news(company)
                normalizer = APISourceNormalizer()
                news_records = normalizer.normalize_news(raw_news)
                stored, changes = _store_api_records(company, news_records)
                company_result["news"] = {
                    "articles": len(raw_news.get("articles", [])),
                    "records_stored": stored,
                    "changes": len(changes),
                }

            if include_reviews:
                fetcher_r = ReviewFetcher()
                raw_reviews = fetcher_r.fetch_reviews(company)
                normalizer_r = APISourceNormalizer()
                review_records = normalizer_r.normalize_reviews(raw_reviews)
                stored_r, changes_r = _store_api_records(company, review_records)
                company_result["reviews"] = {
                    "reviews_fetched": len(raw_reviews.get("reviews", [])),
                    "records_stored": stored_r,
                    "changes": len(changes_r),
                    "trust_score": raw_reviews.get("trust_score"),
                    "is_mock": raw_reviews.get("mock", False),
                }
        except Exception as e:
            logger.error("API ingestion failed for '%s': %s", company, e)
            company_result["error"] = str(e)

        results.append(company_result)

    return {"status": "success", "results": results}


def _store_api_records(
    company_name: str, records: list
) -> tuple:
    """
    Helper: store normalized API records to Supabase snapshots
    and run change detection. Returns (stored_count, changes_list).
    """
    from backend.storage.snapshot_store import SnapshotStore
    from backend.storage.supabase_client import get_or_create_company
    from backend.change_detection.diff_engine import detect_change

    changes = []
    stored = 0

    try:
        store = SnapshotStore()
    except ConnectionError:
        logger.warning("Supabase not available — API records not persisted")
        return 0, []

    company_id = get_or_create_company(company_name)
    if not company_id:
        logger.error("Could not create company record for '%s'", company_name)
        return 0, []

    for record in records:
        try:
            # Save snapshot row
            store.save_snapshot_row(company_id, record)
            stored += 1

            # Check for previous snapshot (same company + content_type)
            previous = store.get_previous_snapshot(company_id, record["content_type"])
            if previous:
                change = detect_change(company_id, company_name, previous, record)
                if change:
                    changes.append(change)

        except Exception as e:
            logger.error("Failed to store record: %s", e)

    return stored, changes


# ──────────────────────────────────────────────
#  Analysis Pipeline Endpoints
# ──────────────────────────────────────────────

@app.post("/api/analyze")
async def analyze_competitors(request: AnalysisRequest):
    """
    Run the full analysis pipeline.
    Returns a report_id that can be used to retrieve sections.
    Also persists results to Supabase tables.
    """
    pipeline = AnalysisPipeline()
    try:
        report = await pipeline.run(request)
        report_data = report.model_dump(mode="json")

        # Generate a unique report ID
        import uuid
        report_id = uuid.uuid4().hex[:12]
        report_data["report_id"] = report_id

        # Store in memory
        reports_store[report_id] = report_data

        # Persist to Supabase (insights, scored_insights, predictions, recommendations)
        try:
            from backend.storage.db_writer import save_full_report
            db_counts = save_full_report(report_data)
            logger.info("Report %s persisted to DB: %s", report_id, db_counts)
        except Exception as db_err:
            logger.warning("DB persistence failed (report still in memory): %s", db_err)

        return {"report_id": report_id, "status": "complete"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await pipeline.close()


@app.get("/api/reports/{report_id}")
async def get_report(report_id: str):
    """Get the full analysis report."""
    if report_id not in reports_store:
        raise HTTPException(status_code=404, detail="Report not found")
    return reports_store[report_id]


@app.get("/api/reports/{report_id}/insights")
async def get_insights(report_id: str):
    """Get only the insights section of a report."""
    if report_id not in reports_store:
        raise HTTPException(status_code=404, detail="Report not found")
    report = reports_store[report_id]
    return {
        "my_company": report["my_company"],
        "competitors_analyzed": report["competitors_analyzed"],
        "insights": report["insights"],
    }


@app.get("/api/reports/{report_id}/trends")
async def get_trends(report_id: str):
    """Get only the trends section of a report."""
    if report_id not in reports_store:
        raise HTTPException(status_code=404, detail="Report not found")
    report = reports_store[report_id]
    return {
        "my_company": report["my_company"],
        "trends": report["trends"],
    }


@app.get("/api/reports/{report_id}/predictions")
async def get_predictions(report_id: str):
    """Get only the predictions section of a report."""
    if report_id not in reports_store:
        raise HTTPException(status_code=404, detail="Report not found")
    report = reports_store[report_id]
    return {
        "my_company": report["my_company"],
        "predictions": report["predictions"],
    }


@app.get("/api/reports/{report_id}/recommendations")
async def get_recommendations(report_id: str):
    """Get only the recommendations section of a report."""
    if report_id not in reports_store:
        raise HTTPException(status_code=404, detail="Report not found")
    report = reports_store[report_id]
    return {
        "my_company": report["my_company"],
        "recommendations": report["recommendations"],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
