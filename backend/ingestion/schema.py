from datetime import datetime
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field

class DataSource(BaseModel):
    name: str  # e.g., "Web Scraper", "Reddit API", "Google Trends"
    url: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class UnifiedData(BaseModel):
    competitor_id: str
    competitor_name: str
    data_type: str  # e.g., "pricing", "features", "news", "review", "trend"
    content: Any  # The core normalized data
    raw_payload: Optional[Dict[str, Any]] = None  # Original data for traceability
    source: DataSource
    metadata: Dict[str, Any] = Field(default_factory=dict)

class NormalizedSnapshot(BaseModel):
    """
    A collection of normalized data points for a specific point in time.
    """
    snapshot_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data_points: List[UnifiedData]
