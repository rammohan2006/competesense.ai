"""
Person 2 — Supabase Client (Singleton)

Provides:
  - get_supabase_client()  → singleton Supabase client
  - get_or_create_company() → ensures company exists, returns UUID
"""

import os
import logging
from typing import Optional
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

_client = None
_company_cache = {}  # name -> UUID cache


def get_supabase_client():
    """Returns a singleton Supabase client instance."""
    global _client
    if _client is not None:
        return _client

    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")

    if not url or not key:
        logger.warning("SUPABASE_URL or SUPABASE_KEY not set in .env")
        return None

    try:
        from supabase import create_client
        _client = create_client(url, key)
        logger.info("Supabase client initialized")
        return _client
    except ImportError:
        logger.error("supabase not installed. Run: pip install supabase")
        return None
    except Exception as e:
        logger.error("Failed to init Supabase: %s", e)
        return None


def get_or_create_company(name: str, domain: str = "") -> Optional[str]:
    """
    Ensures a company exists in the `companies` table.
    Returns the company UUID. Uses an in-memory cache to avoid repeat queries.
    """
    if name in _company_cache:
        return _company_cache[name]

    client = get_supabase_client()
    if not client:
        return None

    try:
        # Check if company exists
        result = (
            client.table("companies")
            .select("id")
            .eq("name", name)
            .limit(1)
            .execute()
        )

        if result.data:
            company_id = result.data[0]["id"]
        else:
            # Create new company
            insert_result = (
                client.table("companies")
                .insert({"name": name, "domain": domain})
                .execute()
            )
            company_id = insert_result.data[0]["id"]
            logger.info("Created company: %s (%s)", name, company_id)

        _company_cache[name] = company_id
        return company_id

    except Exception as e:
        logger.error("Failed to get/create company '%s': %s", name, e)
        return None
