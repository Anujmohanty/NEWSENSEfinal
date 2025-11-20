from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from redditSearch import get_reddit_links
from categorize_news import categorize_headline
from db import (
    save_news_item,
    track_read_more_click,
    track_reddit_click,
    track_watch_time,
    fetch_news_from_mongo,
)
from gemini_summary import generate_summary
from local_storage import store_user_interaction, get_interaction_count, load_blended_scores
from fastapi import HTTPException
from datetime import datetime
import threading

# import the function that runs FL locally in a background thread
try:
    from fl_client import run_federated_learning
except Exception:
    # If fl_client.py missing or import fails, define a no-op
    run_federated_learning = None

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class SummaryRequest(BaseModel):
    headline: str
    news_link: str = None

class AnalyticsRequest(BaseModel):
    headline: str
    category: str | None = None  

class WatchTimeRequest(BaseModel):
    headline: str
    watch_time: int
    category: str | None = None  


@app.get("/news")
async def read_news():
    # Step 1: Fetch Reddit news (cached or new)
    data = await get_reddit_links()

    if not data:
        return {"message": "No news found"}

    blended_data = load_blended_scores()
    blended_scores = blended_data.get("scores", {})

    categorized_articles = []

    # Step 2: Process and categorize
    for item in data:
        headline = item.get("headline", "")
        reddit_link = item.get("reddit_link")  # Keep None if not found, don't default to ""
        news_link = item.get("headline_link", "")
        image = item.get("image", "")

        if not headline:
            continue

        # Categorize headline
        result = categorize_headline(headline)
        category = result.get("category", "Other")
        confidence = result.get("confidence", 0.0)

        # Save to MongoDB
        save_news_item(category, headline, reddit_link, news_link)

        # Append to result list
        blended_score = blended_scores.get(category, 0.0)

        categorized_articles.append({
            "headline": headline,
            "category": category,
            "confidence": confidence,
            "reddit_link": reddit_link,
            "news_link": news_link,
            "image": image,
            "blended_score": blended_score
        })

    # Step 3: produce separate personalized ordering (descending blended score)
    for_you_articles = sorted(
        categorized_articles,
        key=lambda article: article.get("blended_score", 0.0),
        reverse=True
    )

    return {
        "articles": categorized_articles,
        "for_you": for_you_articles
    }


@app.get("/news/for-you")
async def get_for_you_news():
    """Serve personalized feed from MongoDB, ranked by blended scores."""
    stored_articles = fetch_news_from_mongo()
    blended_data = load_blended_scores()
    blended_scores = blended_data.get("scores", {})

    enriched = []
    for item in stored_articles:
        category = item.get("category", "Other")
        enriched.append({
            "headline": item.get("headline"),
            "category": category,
            "reddit_link": item.get("reddit_link"),
            "news_link": item.get("news_link"),
            "blended_score": blended_scores.get(category, 0.0)
        })

    enriched.sort(key=lambda article: article.get("blended_score", 0.0), reverse=True)

    return {"articles": enriched, "source": "mongo"}

@app.post("/news/summary")
async def get_summary(request: SummaryRequest):
    """Generate a summary using Gemini AI. Only runs when this endpoint is called."""
    try:
        summary = generate_summary(request.headline, request.news_link)
        return {"summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating summary: {str(e)}")

@app.post("/analytics/read-more-click")
async def track_read_more(request: AnalyticsRequest):
    try:
        # 1️⃣ Save to MongoDB (existing behavior)
        track_read_more_click(request.headline)

        # 2️⃣ Save to local JSON (new behavior)
        store_user_interaction(
            headline=request.headline,
            category=request.category if hasattr(request, "category") else None,
            read_more_clicks=1
        )

        # 3️⃣ Trigger FL in background if threshold reached
        try:
            count = get_interaction_count()
            if run_federated_learning and count % 3 == 0:
                threading.Thread(target=run_federated_learning, daemon=True).start()
        except Exception as _:
            pass

        return {"status": "success", "message": "Read more click tracked"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error tracking click: {str(e)}")


@app.post("/analytics/reddit-click")
async def track_reddit(request: AnalyticsRequest):
    try:
        # 1️⃣ Existing behavior — save to MongoDB
        track_reddit_click(request.headline)

        # 2️⃣ New behavior — save locally
        store_user_interaction(
            headline=request.headline,
            category=request.category if hasattr(request, "category") else None,
            reddit_clicks=1
        )

        # 3️⃣ Trigger FL in background if threshold reached
        try:
            count = get_interaction_count()
            if run_federated_learning and count % 3 == 0:
                threading.Thread(target=run_federated_learning, daemon=True).start()
        except Exception:
            pass

        return {"status": "success", "message": "Reddit click tracked"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error tracking click: {str(e)}")


@app.post("/analytics/watch-time")
async def track_watch_time_endpoint(request: WatchTimeRequest):
    try:
        # 1️⃣ Existing behavior — save to MongoDB
        track_watch_time(request.headline, request.watch_time)

        # 2️⃣ New behavior — save locally
        store_user_interaction(
            headline=request.headline,
            category=request.category if hasattr(request, "category") else None,
            total_watch_time=request.watch_time,
            watch_sessions=1
        )

        # 3️⃣ Trigger FL in background if threshold reached
        try:
            count = get_interaction_count()
            if run_federated_learning and count % 3 == 0:
                threading.Thread(target=run_federated_learning, daemon=True).start()
        except Exception:
            pass

        return {"status": "success", "message": "Watch time tracked"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error tracking watch time: {str(e)}")

@app.post("/analytics/category")
async def save_category_endpoint(request: AnalyticsRequest):
    """
    Receives: { "headline": "...", "category": "..." }
    Stores the pair into local_user_data.json so later interactions have category available.
    """
    try:
        # store minimal record with category (no increments)
        store_user_interaction(
            headline=request.headline,
            category=request.category,
            read_more_clicks=0,
            reddit_clicks=0,
            total_watch_time=0,
            watch_sessions=0
        )

        # 3️⃣ Trigger FL in background if threshold reached (category-only entries count too)
        try:
            count = get_interaction_count()
            if run_federated_learning and count % 3 == 0:
                threading.Thread(target=run_federated_learning, daemon=True).start()
        except Exception:
            pass

        return {"status": "success", "message": "Category stored locally"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error storing category locally: {e}")


     






