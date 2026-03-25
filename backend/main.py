from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import json
import os
from datetime import datetime
from backend.ingestion.normalizer import DataNormalizer
from backend.ingestion.scraper import DetailedCompetitorScraper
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

@app.get("/")
async def root():
    return {"message": "CompeteSense API is running"}

@app.get("/api/data")
async def get_data():
    if not os.path.exists(MOCK_DATA_PATH):
        # Generate if not exists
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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
