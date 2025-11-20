import json
import os
import subprocess
from datetime import datetime

LOCAL_FILE = "local_user_data.json"
COUNTER_FILE = "fl_counter.json"
BLENDED_FILE = "blended_scores.json"

THRESHOLD = 3   # Trigger FL every 3 interactions


def load_local_data():
    if not os.path.exists(LOCAL_FILE):
        return {"interactions": []}
    try:
        with open(LOCAL_FILE, "r") as f:
            return json.load(f)
    except json.JSONDecodeError:
        return {"interactions": []}


def _write_json(path, payload):
    with open(path, "w") as f:
        json.dump(payload, f, indent=4)


def save_local_data(data):
    _write_json(LOCAL_FILE, data)


def load_counter():
    if not os.path.exists(COUNTER_FILE):
        return {"unsent_interactions": 0}
    with open(COUNTER_FILE, "r") as f:
        return json.load(f)


def save_counter(counter):
    _write_json(COUNTER_FILE, counter)


def load_blended_scores():
    if not os.path.exists(BLENDED_FILE):
        return {"scores": {}, "updated_at": None}
    try:
        with open(BLENDED_FILE, "r") as f:
            return json.load(f)
    except json.JSONDecodeError:
        return {"scores": {}, "updated_at": None}


def save_blended_scores(scores):
    payload = {
        "scores": scores,
        "updated_at": datetime.now().isoformat()
    }
    _write_json(BLENDED_FILE, payload)





def store_user_interaction(
    headline,
    category,
    read_more_clicks=0,
    reddit_clicks=0,
    total_watch_time=0,
    watch_sessions=0
):
    data = load_local_data()

    entry = {
        "headline": headline,
        "category": category,
        "created_at": datetime.now().isoformat(),
        "read_more_clicks": read_more_clicks,
        "reddit_clicks": reddit_clicks,
        "total_watch_time": total_watch_time,
        "watch_sessions": watch_sessions
    }

    data["interactions"].append(entry)
    save_local_data(data)

    print(f"[LOCAL] Saved interaction ({category})")

    counter = load_counter()
    counter["unsent_interactions"] += 1
    save_counter(counter)

    print("[FL] Unsent interactions =", counter["unsent_interactions"])

    if counter["unsent_interactions"] >= THRESHOLD:
     counter["unsent_interactions"] = 0
     save_counter(counter)



# -----------------------
# Helper for main.py
# -----------------------
def get_interaction_count():
    """Return total number of interaction objects currently stored."""
    data = load_local_data()
    return len(data.get("interactions", []))




