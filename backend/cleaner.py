"""
Cleaning Module
---------------
Transforms raw scraped pricing data into a clean, standardised format.

Decisions documented:
- Prices with no numeric value (e.g. "Custom", None) -> price_usd = NULL; these are "Enterprise" tier
- Per-user monthly prices are stored as-is (per seat)
- Billing cycle normalised to 'monthly' or 'annual'
- Tier classification: free / starter / professional / enterprise based on name heuristics
- Company names standardised to title case
- Features stored as JSON arrays
"""

import sqlite3
import json
import re
from datetime import datetime


TIER_MAP = {
    "free": "free",
    "forever": "free",
    "personal": "free",
    "starter": "starter",
    "basic": "starter",
    "essentials": "starter",
    "essential": "starter",
    "core": "starter",
    "standard": "professional",
    "professional": "professional",
    "pro": "professional",
    "advanced": "professional",
    "plus": "professional",
    "growth": "professional",
    "business": "professional",
    "business+": "professional",
    "enterprise": "enterprise",
    "enterprise grid": "enterprise",
    "unlimited": "enterprise",
    "hcm": "enterprise",
}


def extract_price_usd(price_raw: str) -> float | None:
    """Extract numeric USD price from raw string. Returns None for custom/contact pricing."""
    if not price_raw:
        return None
    clean = price_raw.strip().replace(",", "")
    # Look for a number (int or float)
    match = re.search(r"\d+(?:\.\d+)?", clean)
    if match:
        val = float(match.group())
        return val
    return None  # Custom/contact pricing


def normalise_billing_cycle(raw: str) -> str:
    if not raw:
        return "monthly"
    r = raw.lower().strip()
    if "annual" in r or "year" in r:
        return "annual"
    return "monthly"


def classify_tier(plan_name: str) -> str:
    if not plan_name:
        return "other"
    name_lower = plan_name.lower().strip()
    for keyword, tier in TIER_MAP.items():
        if keyword in name_lower:
            return tier
    return "other"


def run_cleaning_pipeline(db_path: str):
    """Read latest raw records not yet cleaned, clean them, write to clean_pricing."""
    print("=== Starting Cleaning Pipeline ===")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Find the most recent scrape batch
    c.execute("SELECT MAX(scraped_at) FROM raw_pricing")
    latest_at = c.fetchone()[0]
    if not latest_at:
        print("No raw data found.")
        conn.close()
        return

    # Check if already cleaned
    c.execute("SELECT COUNT(*) FROM clean_pricing WHERE scraped_at = ?", (latest_at,))
    already_done = c.fetchone()[0]
    if already_done > 0:
        print(f"Batch {latest_at} already cleaned ({already_done} records). Skipping.")
        conn.close()
        return

    c.execute("SELECT * FROM raw_pricing WHERE scraped_at = ?", (latest_at,))
    raw_rows = [dict(r) for r in c.fetchall()]
    print(f"Cleaning {len(raw_rows)} raw records from {latest_at}...")

    cleaned = []
    skipped = 0
    for row in raw_rows:
        company = (row.get("company") or "").strip().title()
        plan_name = (row.get("plan_name") or "N/A").strip()

        if not company or company == "Unknown":
            skipped += 1
            continue

        price_usd = extract_price_usd(row.get("price_raw") or "")
        billing_cycle = normalise_billing_cycle(row.get("billing_cycle") or "")
        tier = classify_tier(plan_name)

        # Parse features — already JSON from scraper
        features_raw = row.get("features") or "[]"
        try:
            features = json.loads(features_raw)
            if not isinstance(features, list):
                features = []
        except Exception:
            features = []
        features_json = json.dumps(features)

        cleaned.append({
            "scraped_at": latest_at,
            "company": company,
            "plan_name": plan_name,
            "price_usd": price_usd,
            "billing_cycle": billing_cycle,
            "features": features_json,
            "category": (row.get("category") or "Other").strip(),
            "tier": tier,
        })

    c.executemany("""
        INSERT INTO clean_pricing
            (scraped_at, company, plan_name, price_usd, billing_cycle, features, category, tier)
        VALUES
            (:scraped_at, :company, :plan_name, :price_usd, :billing_cycle, :features, :category, :tier)
    """, cleaned)
    conn.commit()
    conn.close()

    print(f"=== Cleaning complete: {len(cleaned)} cleaned, {skipped} skipped ===")