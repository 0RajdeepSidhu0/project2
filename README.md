# Startup Lead Generator (Full-Stack ML Project)

An end-to-end data engineering and machine learning project that collects, processes, and serves startup data through an API and a web interface.

---

## Overview

This project implements a complete pipeline for B2B startup lead generation, covering data ingestion, cleaning, storage, API development, and a machine learning-based recommendation system, along with a frontend for interaction.

---

## Architecture

```
Scraper → Data Cleaning → SQLite DB → FastAPI → ML Recommender → React Frontend
```

---

## Tech Stack

### Backend

* Python
* FastAPI
* SQLite
* Pandas
* Selenium

### Machine Learning

* TF-IDF (Scikit-learn)
* Cosine Similarity

### Frontend

* React (Vite)
* CSS

---

## Features

### Data Pipeline

* Scrapes startup data from Y Combinator
* Cleans and standardizes data using Pandas
* Stores structured data in SQLite
* Ensures idempotent inserts using `INSERT OR IGNORE`

### API (FastAPI)

* `GET /startups` — List startups (with limit)
* `GET /startups/{slug}` — Retrieve startup details
* `GET /search?query=` — Search startups by name
* `GET /recommend/{slug}` — Get similar startups

### Machine Learning

* Content-based recommendation system using TF-IDF
* Computes similarity using cosine similarity

### Frontend

* Displays list of startups
* Search functionality
* Startup detail view
* Recommendation display

---

## Project Structure

```
project/
│
├── backend/
│   ├── api.py
│   ├── ml_model.py
│
├── data/
│   ├── startups.db
│   ├── startups_clean.csv
│   ├── startups_raw.csv
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   ├── App.css
│
└── README.md
```

---

## Getting Started

### Clone the repository

```
git clone <your-repo-url>
cd project
```

---

### Run the backend

```
cd backend
uvicorn api:app --reload
```

Backend will be available at:

```
http://127.0.0.1:8000
```

---

### Run the frontend

```
cd frontend
npm install
npm run dev
```

Frontend will be available at:

```
http://localhost:5173
```

---

## Notes

* Ensure the backend server is running before starting the frontend
* CORS must be enabled in the FastAPI application
* Update the API base URL if running on a different port

---

## Future Improvements

* Add pagination support in the frontend
* Deploy backend and frontend
* Add authentication and user management
* Improve recommendation model with additional features

---

## Summary

This project demonstrates the development of a full-stack application that integrates data engineering, API design, and machine learning into a cohesive system. It highlights practical skills in building scalable pipelines, exposing data via RESTful services, and delivering insights through a user interface.

---
