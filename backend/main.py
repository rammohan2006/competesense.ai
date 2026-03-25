from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import json
import os
from datetime import datetime
from typing import Dict
from backend.ingestion.normalizer import DataNormalizer
from backend.ingestion.scraper import DetailedCompetitorScraper
from backend.analysis.models import AnalysisRequest
from backend.analysis.pipeline import AnalysisPipeline
from generate_mock import generate_mock_normalized_data

app = FastAPI(title="CompeteSense API")

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MOCK_DATA_PATH = "/home/dell/competesense.ai/mock_data/normalized.json"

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
        return data.dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await scraper.close_browser()


# ──────────────────────────────────────────────
#  Analysis Pipeline Endpoints
# ──────────────────────────────────────────────

@app.post("/api/analyze")
async def analyze_competitors(request: AnalysisRequest):
    """
    Run the full analysis pipeline.
    Returns a report_id that can be used to retrieve sections.
    """
    pipeline = AnalysisPipeline()
    try:
        report = await pipeline.run(request)
        report_data = report.model_dump(mode="json")

        # Generate a unique report ID
        import uuid
        report_id = uuid.uuid4().hex[:12]
        report_data["report_id"] = report_id

        # Store the report
        reports_store[report_id] = report_data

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
