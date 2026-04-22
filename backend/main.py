"""
B2B Pricing Intelligence Platform
FastAPI backend with APScheduler for automated scraping
"""

import sqlite3
import json
import os
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from apscheduler.schedulers.background import BackgroundScheduler
import uvicorn

from scraper import run_scrape_pipeline
from cleaner import run_cleaning_pipeline
from ai_insights import generate_insights


# ✅ FIXED DATABASE PATH
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "..", "data")

# create data folder if not exists
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "pricing.db")


scheduler = BackgroundScheduler()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS raw_pricing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scraped_at TEXT NOT NULL,
            company TEXT NOT NULL,
            plan_name TEXT,
            price_raw TEXT,
            currency TEXT,
            billing_cycle TEXT,
            features TEXT,
            url TEXT,
            category TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS clean_pricing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scraped_at TEXT NOT NULL,
            company TEXT NOT NULL,
            plan_name TEXT NOT NULL,
            price_usd REAL,
            billing_cycle TEXT,
            features TEXT,
            category TEXT,
            tier TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS ai_insights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            generated_at TEXT NOT NULL,
            category TEXT NOT NULL,
            insight TEXT NOT NULL,
            summary TEXT
        )
    """)
    conn.commit()
    conn.close()


def scheduled_pipeline():
    print(f"[{datetime.now()}] Running scheduled pipeline...")
    run_scrape_pipeline(DB_PATH)
    run_cleaning_pipeline(DB_PATH)
    print(f"[{datetime.now()}] Pipeline complete.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    # Seed with data on first run if DB is empty
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM raw_pricing")
    count = c.fetchone()[0]
    conn.close()

    if count == 0:
        print("DB empty — running initial scrape...")
        scheduled_pipeline()

    scheduler.add_job(scheduled_pipeline, "interval", hours=6, id="pipeline")
    scheduler.start()

    yield

    scheduler.shutdown()


app = FastAPI(title="B2B Pricing Intelligence API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"status": "ok", "message": "B2B Pricing Intelligence API"}


@app.get("/api/companies")
def get_companies():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT DISTINCT company, category FROM clean_pricing ORDER BY company")
    rows = c.fetchall()
    conn.close()
    return [{"company": r[0], "category": r[1]} for r in rows]


@app.get("/api/pricing")
def get_pricing(company: str = None, category: str = None):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    query = "SELECT * FROM clean_pricing WHERE 1=1"
    params = []

    if company:
        query += " AND company = ?"
        params.append(company)

    if category:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY scraped_at DESC"

    c.execute(query, params)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    for r in rows:
        try:
            r["features"] = json.loads(r["features"]) if r["features"] else []
        except Exception:
            r["features"] = []

    return rows


@app.get("/api/pricing/latest")
def get_latest_pricing():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("""
        SELECT cp.* FROM clean_pricing cp
        INNER JOIN (
            SELECT company, plan_name, MAX(scraped_at) as max_at
            FROM clean_pricing
            GROUP BY company, plan_name
        ) latest 
        ON cp.company = latest.company
        AND cp.plan_name = latest.plan_name
        AND cp.scraped_at = latest.max_at
        ORDER BY cp.company, cp.price_usd
    """)

    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    for r in rows:
        try:
            r["features"] = json.loads(r["features"]) if r["features"] else []
        except Exception:
            r["features"] = []

    return rows


@app.get("/api/categories")
def get_categories():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT DISTINCT category FROM clean_pricing ORDER BY category")
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


@app.get("/api/stats")
def get_stats():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("SELECT COUNT(DISTINCT company) FROM clean_pricing")
    companies = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM clean_pricing")
    plans = c.fetchone()[0]

    c.execute("SELECT MAX(scraped_at) FROM clean_pricing")
    last_updated = c.fetchone()[0]

    c.execute("SELECT COUNT(DISTINCT category) FROM clean_pricing")
    categories = c.fetchone()[0]

    conn.close()

    return {
        "companies_tracked": companies,
        "plans_indexed": plans,
        "categories": categories,
        "last_updated": last_updated,
    }


@app.get("/api/insights")
def get_insights(category: str = None):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    query = "SELECT * FROM ai_insights"
    params = []

    if category:
        query += " WHERE category = ?"
        params.append(category)

    query += " ORDER BY generated_at DESC LIMIT 10"

    c.execute(query, params)
    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    return rows


@app.post("/api/insights/generate")
async def trigger_insights(background_tasks: BackgroundTasks, category: str = "CRM"):
    background_tasks.add_task(generate_insights, DB_PATH, category)
    return {"status": "generating", "category": category}


@app.post("/api/pipeline/run")
async def trigger_pipeline(background_tasks: BackgroundTasks):
    background_tasks.add_task(scheduled_pipeline)
    return {"status": "pipeline triggered"}


@app.get("/api/price-comparison")
def price_comparison(category: str = "CRM"):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("""
        SELECT company, plan_name, price_usd, tier, billing_cycle
        FROM clean_pricing
        WHERE category = ?
        AND scraped_at = (
            SELECT MAX(scraped_at) 
            FROM clean_pricing 
            WHERE category = ?
        )
        ORDER BY price_usd ASC
    """, (category, category))

    rows = [dict(r) for r in c.fetchall()]
    conn.close()

    return rows


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)