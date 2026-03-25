"""
Person 2 — Snapshot Store (uses company_id FK)

Pipeline:
  DetailedWebsiteData → flatten → embed → store snapshot → fetch previous → diff

Tables used: companies, snapshots, changes (via diff_engine)
"""

import json
import logging
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

from backend.storage.supabase_client import get_supabase_client, get_or_create_company
from backend.change_detection.embedding_engine import get_embedding
from backend.ingestion.schema import DetailedWebsiteData

logger = logging.getLogger(__name__)


class SnapshotStore:
    """Stores and retrieves snapshots in Supabase with company_id FK."""

    def __init__(self):
        self.client = get_supabase_client()
        if not self.client:
            raise ConnectionError(
                "Supabase not available. Check SUPABASE_URL and SUPABASE_KEY in .env"
            )

    # ── Save a single snapshot row ──────────────

    def save_snapshot_row(self, company_id: str, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        Saves a single content row with embedding to `snapshots` table.

        Args:
            company_id: UUID from companies table
            row: dict with source_type, content_type, content, metadata, timestamp
        """
        embedding = get_embedding(row["content"])

        db_row = {
            "company_id": company_id,
            "source_type": row["source_type"],
            "content_type": row["content_type"],
            "content": row["content"],
            "metadata": row.get("metadata", {}),
            "embedding": str(embedding),  # VECTOR(384) accepts string repr
            "timestamp": row["timestamp"],
        }

        try:
            result = self.client.table("snapshots").insert(db_row).execute()
            logger.info("Stored snapshot: %s / %s", row.get("company", "?"), row["content_type"])
            return result.data[0] if result.data else db_row
        except Exception as e:
            logger.error("Failed to save snapshot: %s", e)
            raise

    # ── High-level: Scrape → Flatten → Store → Diff ──

    def save_scraped_snapshot(
        self,
        scraped: DetailedWebsiteData,
        competitor_id: str = "",
        competitor_name: str = "",
    ) -> Dict[str, Any]:
        """
        Takes DetailedWebsiteData from Person 1's scraper,
        ensures company exists, flattens into rows, stores each,
        and runs change detection.
        """
        from backend.change_detection.diff_engine import detect_change

        company_name = competitor_name or scraped.company
        url = scraped.metadata.get("url", "")
        domain = urlparse(url).netloc if url else ""

        # Get or create company → UUID
        company_id = get_or_create_company(company_name, domain)
        if not company_id:
            raise ConnectionError("Could not create company record")

        ts = scraped.timestamp.isoformat()
        source_type = "pricing" if scraped.page_type == "pricing" else "website"

        rows = self._flatten_scraped(scraped, url, ts, source_type)
        changes = []

        for row in rows:
            # 1. Store snapshot
            self.save_snapshot_row(company_id, row)

            # 2. Fetch previous snapshot for same (company_id, content_type)
            previous = self.get_previous_snapshot(company_id, row["content_type"])

            # 3. Run change detection
            if previous:
                change = detect_change(company_id, company_name, previous, row)
                if change:
                    changes.append(change)

        logger.info(
            "Stored %d sections for %s, %d changes detected",
            len(rows), company_name, len(changes)
        )

        return {
            "company": company_name,
            "company_id": company_id,
            "sections_count": len(rows),
            "changes": changes,
        }

    # ── Flatten DetailedWebsiteData ──────────────

    def _flatten_scraped(
        self, scraped: DetailedWebsiteData, url: str, ts: str, source_type: str
    ) -> List[Dict[str, Any]]:
        """Flatten a DetailedWebsiteData into individual DB rows."""
        rows = []
        meta = {"url": url}

        # Headlines
        for h in scraped.sections.headline:
            rows.append({
                "source_type": source_type, "content_type": "headline",
                "content": h, "metadata": meta, "timestamp": ts,
            })

        # Subheadlines
        for h in scraped.sections.subheadline:
            rows.append({
                "source_type": source_type, "content_type": "subheadline",
                "content": h, "metadata": meta, "timestamp": ts,
            })

        # Features (joined into one row for cleaner comparison)
        if scraped.sections.features:
            rows.append({
                "source_type": source_type, "content_type": "feature",
                "content": "; ".join(scraped.sections.features[:15]),
                "metadata": meta, "timestamp": ts,
            })

        # Pricing plans
        for p in scraped.sections.pricing:
            content = f"{p.plan}: {p.price}"
            if p.features:
                content += f" -- {', '.join(p.features[:5])}"
            rows.append({
                "source_type": "pricing", "content_type": "pricing",
                "content": content, "metadata": meta, "timestamp": ts,
            })

        # Value propositions
        if scraped.sections.value_props:
            rows.append({
                "source_type": source_type, "content_type": "value_props",
                "content": "; ".join(scraped.sections.value_props),
                "metadata": meta, "timestamp": ts,
            })

        # CTAs
        if scraped.sections.cta:
            rows.append({
                "source_type": source_type, "content_type": "cta",
                "content": "; ".join(scraped.sections.cta),
                "metadata": meta, "timestamp": ts,
            })

        return rows

    # ── Queries ──────────────────────────────────

    def get_previous_snapshot(
        self, company_id: str, content_type: str
    ) -> Optional[Dict[str, Any]]:
        """
        Fetches the PREVIOUS snapshot for same (company_id, content_type).
        OFFSET 1 = the one before the most recent.
        """
        try:
            result = (
                self.client.table("snapshots")
                .select("*")
                .eq("company_id", company_id)
                .eq("content_type", content_type)
                .order("timestamp", desc=True)
                .limit(1)
                .offset(1)
                .execute()
            )
            return result.data[0] if result.data else None
        except Exception as e:
            logger.error("Failed to fetch previous snapshot: %s", e)
            return None

    def get_latest_snapshot(
        self, company_id: str, content_type: str
    ) -> Optional[Dict[str, Any]]:
        """Most recent snapshot for a (company_id, content_type) pair."""
        try:
            result = (
                self.client.table("snapshots")
                .select("*")
                .eq("company_id", company_id)
                .eq("content_type", content_type)
                .order("timestamp", desc=True)
                .limit(1)
                .execute()
            )
            return result.data[0] if result.data else None
        except Exception as e:
            logger.error("Failed to fetch latest snapshot: %s", e)
            return None

    def get_all_snapshots(
        self, company_id: str, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """All snapshots for a company, ordered by time."""
        try:
            result = (
                self.client.table("snapshots")
                .select("*")
                .eq("company_id", company_id)
                .order("timestamp", desc=True)
                .limit(limit)
                .execute()
            )
            return result.data if result.data else []
        except Exception as e:
            logger.error("Failed to fetch snapshots: %s", e)
            return []
