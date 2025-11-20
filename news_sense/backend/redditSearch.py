import httpx
import asyncio
import json
import os
from datetime import datetime
from scraper import get_headlines
from dotenv import load_dotenv
from db import get_reddit_link_from_mongo

load_dotenv()

MY_API_KEY = os.getenv("MY_API_KEY")
MY_SEARCH_ENGINE_ID = os.getenv("MY_SEARCH_ENGINE_ID")
CACHE_FILE = "cache.json"
MAX_REQUESTS_PER_DAY = 1000
MAX_HEADLINES = 70  # Limit per request


def load_cache():
    """Load cache file or create a new one."""
    if not os.path.exists(CACHE_FILE):
        return {"date": str(datetime.now().date()), "count": 0, "data": {}}

    try:
        with open(CACHE_FILE, "r") as f:
            cache = json.load(f)
    except json.JSONDecodeError:
        print("⚠️ Cache file corrupted. Rebuilding new cache.")
        cache = {"date": str(datetime.now().date()), "count": 0, "data": {}}

    # Reset daily count if it's a new day
    if cache["date"] != str(datetime.now().date()):
        cache = {"date": str(datetime.now().date()), "count": 0, "data": {}}

    return cache


def save_cache(cache):
    """Save cache to file."""
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)


async def get_first_reddit_link(search_query, client):
    """Search Google for the Reddit link."""
    url = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": MY_API_KEY,
        "cx": MY_SEARCH_ENGINE_ID,
        "q": f'"{search_query}" reddit.com',
        "num": 1
    }

    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
        search_results = response.json()

        if "items" in search_results and len(search_results["items"]) > 0:
            return search_results["items"][0].get("link")
        else:
            return None
    except Exception as e:
        print(f"Error during search for '{search_query}': {e}")
        return None


async def get_reddit_links():
    """Get Reddit links with caching and rate limiting."""
    headlines = get_headlines()[:MAX_HEADLINES]
    cache = load_cache()

    results = []
    async with httpx.AsyncClient(timeout=10) as client:
        for item in headlines:
            # Extract headline and its link (if available)
            if isinstance(item, dict):
                headline_text = item.get("headline", "")
                headline_link = item.get("link", "")
            else:
                headline_text = item
                headline_link = ""

            # Use cached result if available
            if headline_text in cache["data"]:
                cached_value = cache["data"][headline_text]
                if cached_value is None:
                    print(f"⚠️ Cached result is None for: {headline_text[:50]}...")
                    # Try MongoDB as fallback
                    mongo_link = get_reddit_link_from_mongo(headline_text)
                    if mongo_link:
                        print(f"✅ Found Reddit link in MongoDB: {mongo_link}")
                        reddit_link = mongo_link
                    else:
                        reddit_link = None
                else:
                    print(f"✅ Using cached Reddit link for: {headline_text[:50]}...")
                    reddit_link = cached_value
            else:
                # Check if daily limit reached
                if cache["count"] >= MAX_REQUESTS_PER_DAY:
                    print(f"⚠️ Daily limit ({MAX_REQUESTS_PER_DAY}) reached. Checking MongoDB for: {headline_text[:50]}...")
                    # Try MongoDB as fallback when API limit reached
                    mongo_link = get_reddit_link_from_mongo(headline_text)
                    if mongo_link:
                        print(f"✅ Found Reddit link in MongoDB: {mongo_link}")
                        reddit_link = mongo_link
                        # Update cache with MongoDB result
                        cache["data"][headline_text] = mongo_link
                    else:
                        reddit_link = None
                else:
                    print(f"🔍 Searching for Reddit link: {headline_text[:50]}...")
                    reddit_link = await get_first_reddit_link(headline_text, client)
                    if reddit_link:
                        print(f"✅ Found Reddit link: {reddit_link}")
                    else:
                        print(f"❌ No Reddit link found. Checking MongoDB...")
                        # Try MongoDB as fallback when search fails
                        mongo_link = get_reddit_link_from_mongo(headline_text)
                        if mongo_link:
                            print(f"✅ Found Reddit link in MongoDB: {mongo_link}")
                            reddit_link = mongo_link
                    cache["data"][headline_text] = reddit_link
                    cache["count"] += 1

            # Include headline, Reddit link, and original news link
            result = {
                "headline": headline_text,
                "reddit_link": reddit_link,
                "headline_link": headline_link
            }

            # Preserve any extra fields your scraper may include
            if isinstance(item, dict):
                result.update({k: v for k, v in item.items() if k not in ["headline", "link"]})

            results.append(result)

    save_cache(cache)
    return results
