"""
Person 2 — Mock Test for Change Detection Pipeline

Tests the full pipeline:
  Normalized Input → Embed → Store → Fetch Previous → Similarity → Change Object

Run from project root:
    python -m backend.change_detection.mock_changes
"""

import json
import logging

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

# =============================================
# MOCK DATA — Simulates Person 1's output
# =============================================

# Round 1: Initial data (no previous snapshot exists)
ROUND_1 = [
    {
        "company": "CRMCo",
        "timestamp": "2026-03-15T10:00:00Z",
        "source_type": "website",
        "content_type": "headline",
        "content": "Simple CRM for small teams",
        "metadata": {"url": "https://crmco.com"}
    },
    {
        "company": "CRMCo",
        "timestamp": "2026-03-15T10:00:00Z",
        "source_type": "website",
        "content_type": "feature",
        "content": "Contact management and email tracking",
        "metadata": {"url": "https://crmco.com"}
    },
    {
        "company": "CRMCo",
        "timestamp": "2026-03-15T10:00:00Z",
        "source_type": "pricing",
        "content_type": "pricing",
        "content": "Starter: $19/mo — 5 users, Basic CRM",
        "metadata": {"url": "https://crmco.com/pricing"}
    },
]

# Round 2: Updated data (changes from Round 1)
ROUND_2 = [
    {
        "company": "CRMCo",
        "timestamp": "2026-03-20T10:00:00Z",
        "source_type": "website",
        "content_type": "headline",
        "content": "AI-powered CRM for enterprises",  # SIGNIFICANT change
        "metadata": {"url": "https://crmco.com"}
    },
    {
        "company": "CRMCo",
        "timestamp": "2026-03-20T10:00:00Z",
        "source_type": "website",
        "content_type": "feature",
        "content": "AI lead scoring and automated email sequences",  # SIGNIFICANT
        "metadata": {"url": "https://crmco.com"}
    },
    {
        "company": "CRMCo",
        "timestamp": "2026-03-20T10:00:00Z",
        "source_type": "pricing",
        "content_type": "pricing",
        "content": "Starter: $29/mo — 5 users, Basic CRM, Email support",  # Price increase
        "metadata": {"url": "https://crmco.com/pricing"}
    },
]

# Expected results after Round 2:
# - headline: "Simple CRM..." → "AI-powered CRM..." → SIGNIFICANT, keywords: [AI, enterprise, ...]
# - feature: "Contact management..." → "AI lead scoring..." → SIGNIFICANT
# - pricing: "$19/mo" → "$29/mo" → MINOR or SIGNIFICANT (price change)


def run_test():
    """
    Run the full pipeline test against Supabase.
    Requires Supabase to be configured with tables created.
    """
    from backend.change_detection.diff_engine import process_batch

    print("=" * 60)
    print("PERSON 2 — CHANGE DETECTION PIPELINE TEST")
    print("=" * 60)

    # Round 1: Store initial snapshots (no changes expected)
    print("\n📥 ROUND 1: Storing initial snapshots...")
    changes_1 = process_batch(ROUND_1)
    print(f"   Changes detected: {len(changes_1)} (expected: 0 — first time)")

    # Round 2: Store updated data (changes expected)
    print("\n📥 ROUND 2: Storing updated snapshots...")
    changes_2 = process_batch(ROUND_2)
    print(f"   Changes detected: {len(changes_2)}")

    if changes_2:
        print("\n" + "=" * 60)
        print("DETECTED CHANGES:")
        print("=" * 60)
        for i, change in enumerate(changes_2, 1):
            print(f"\n--- Change {i} ---")
            print(json.dumps(change, indent=2))

        # Summary
        significant = [c for c in changes_2 if c["change_type"] == "SIGNIFICANT"]
        minor = [c for c in changes_2 if c["change_type"] == "MINOR"]
        print(f"\n📊 Summary: {len(significant)} SIGNIFICANT, {len(minor)} MINOR")
    else:
        print("\n⚠️  No changes detected. Check Supabase connection and table setup.")

    return changes_2


if __name__ == "__main__":
    run_test()
