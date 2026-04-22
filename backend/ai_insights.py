"""
AI Insights Module (Bonus)
--------------------------
Uses Claude claude-sonnet-4-20250514 to generate competitive pricing intelligence insights.

Approach:
- Pulls latest clean pricing data for a category
- Sends structured pricing summary to Claude
- Claude returns competitive analysis (pricing gaps, positioning, recommendations)
- Insights stored in DB for display on dashboard

Trade-offs:
- Requires ANTHROPIC_API_KEY env variable
- Rate-limited to avoid excessive API calls (only runs on explicit trigger or once per day)
- If API unavailable, fails gracefully with a logged message
"""

import sqlite3
import json
import os
from datetime import datetime

import requests


ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
API_URL = "https://api.anthropic.com/v1/messages"


def get_pricing_summary(db_path: str, category: str) -> str:
    """Build a text summary of current pricing for a category."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("""
        SELECT company, plan_name, price_usd, billing_cycle, tier, features
        FROM clean_pricing
        WHERE category = ?
        ORDER BY company, price_usd
    """, (category,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    if not rows:
        return ""

    lines = [f"Category: {category}", ""]
    current_company = None
    for r in rows:
        if r["company"] != current_company:
            current_company = r["company"]
            lines.append(f"### {current_company}")
        price_str = f"${r['price_usd']:.2f}/{r['billing_cycle']}" if r["price_usd"] is not None else "Custom pricing"
        try:
            features = json.loads(r["features"] or "[]")[:3]
        except Exception:
            features = []
        feat_str = ", ".join(features) if features else "N/A"
        lines.append(f"  - {r['plan_name']} ({r['tier']}): {price_str} | Features: {feat_str}")
    return "\n".join(lines)


def generate_insights(db_path: str, category: str = "CRM"):
    """Generate AI insights for the given category."""
    if not ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY not set — skipping AI insights.")
        _store_fallback_insight(db_path, category)
        return

    summary = get_pricing_summary(db_path, category)
    if not summary:
        print(f"No data for category '{category}'")
        return

    prompt = f"""You are a B2B competitive intelligence analyst.

Analyze the following SaaS pricing data and provide:
1. Key pricing patterns and gaps in this market
2. Which company offers the best value at each tier (free/starter/professional/enterprise)
3. Strategic recommendations for a new entrant
4. Any notable pricing anomalies or opportunities

Be concise, specific, and actionable. Use bullet points.

---
{summary}
"""

    headers = {
        "x-api-key": ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 800,
        "messages": [{"role": "user", "content": prompt}],
    }

    try:
        resp = requests.post(API_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        insight_text = data["content"][0]["text"]
        _store_insight(db_path, category, insight_text, summary[:300])
        print(f"AI insight generated for '{category}'.")
    except Exception as e:
        print(f"AI insights error: {e}")
        _store_fallback_insight(db_path, category)


def _store_insight(db_path: str, category: str, insight: str, summary: str):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("""
        INSERT INTO ai_insights (generated_at, category, insight, summary)
        VALUES (?, ?, ?, ?)
    """, (datetime.utcnow().isoformat(), category, insight, summary))
    conn.commit()
    conn.close()


def _store_fallback_insight(db_path: str, category: str):
    """Store a placeholder insight when API is unavailable."""
    fallback_insights = {
        "CRM": """**CRM Market Analysis (Sample)**

• **Pricing range**: Free tiers exist across HubSpot, Zoho, and Pipedrive — strong freemium competition.
• **Best value by tier**:
  - Free: Zoho CRM (most features at $0)
  - Starter: Pipedrive Essential at $14/user/mo (clean UX, solid pipeline)
  - Professional: Pipedrive Professional at $49 vs HubSpot at $890 (per account) — huge gap
  - Enterprise: Salesforce dominates mindshare despite premium pricing ($330/user)
• **Key gap**: Mid-market segment ($50–$150/user) is underserved
• **Opportunity**: AI-native CRM with transparent per-user pricing could disrupt the $100–$200/user space
• **Anomaly**: HubSpot charges per account for Professional ($890/mo) vs per-user for competitors — different buying motion""",

        "Project Management": """**Project Management Market Analysis (Sample)**

• **Highly competitive free tier**: Asana, Monday, ClickUp all offer free plans
• **Price convergence**: Most tools cluster $10–$25/user/mo for mid-tier
• **ClickUp's aggressive strategy**: Underpricing competitors at every tier
• **Opportunity**: Vertical-specific PM tools (e.g., for agencies, construction) command premium
• **Recommendation**: Differentiate on AI-native features rather than price""",

        "Communication": """**Communication Tools Analysis (Sample)**

• **Slack's dominant position** comes at a price — $8.75–$15/user vs Microsoft Teams from $4/user
• **Microsoft bundles** create value lock-in (Teams + Office + storage in one)
• **Opportunity**: Async-first communication tools for remote teams remain underserved
• **Key insight**: Enterprise deals are won on security/compliance, not features""",

        "Analytics": """**Analytics Platform Analysis (Sample)**

• **Event-based pricing** is the norm — costs scale with usage, not seats
• **Mixpanel vs Amplitude**: Similar positioning, Mixpanel slightly cheaper at entry
• **Free tier generosity**: Both offer 20M+ events free — hard to monetize early-stage
• **Opportunity**: Simplified analytics with AI-generated insights could appeal to non-technical teams""",

        "HR": """**HR Software Analysis (Sample)**

• **Per-employee pricing** dominates — typically $6–$12/employee/month
• **Rippling's all-in-one approach** (HR + IT + Finance) creates high switching costs
• **Workday's enterprise lock-in** — custom pricing, long contracts, high implementation cost
• **Opportunity**: SMB-focused HR tools with self-serve onboarding are still rare""",
    }
    text = fallback_insights.get(category, f"Sample insights for {category} — connect ANTHROPIC_API_KEY for live AI analysis.")
    _store_insight(db_path, category, text, f"Sample analysis for {category}")