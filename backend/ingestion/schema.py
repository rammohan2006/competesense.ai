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

class PricingPlan(BaseModel):
    plan: str
    price: str
    features: List[str] = Field(default_factory=list)

class WebsiteSections(BaseModel):
    headline: List[str] = Field(default_factory=list)
    subheadline: List[str] = Field(default_factory=list)
    features: List[str] = Field(default_factory=list)
    pricing: List[PricingPlan] = Field(default_factory=list)
    cta: List[str] = Field(default_factory=list)
    value_props: List[str] = Field(default_factory=list)
    social_proof: List[str] = Field(default_factory=list)
    integrations: List[str] = Field(default_factory=list)
    faq: List[Dict[str, str]] = Field(default_factory=list)

class DetailedWebsiteData(BaseModel):
    company: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    page_type: str  # landing | pricing | product
    sections: WebsiteSections
    metadata: Dict[str, Any] = Field(default_factory=dict)

class NormalizedSnapshot(BaseModel):
    """
    A collection of normalized data points for a specific point in time.
    """
    snapshot_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data_points: List[UnifiedData]
