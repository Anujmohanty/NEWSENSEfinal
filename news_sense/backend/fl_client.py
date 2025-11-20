# fl_client.py
# Client: fetch previous global -> compute local -> blend locally -> send local update to server
import json
import requests
import math
from datetime import datetime
from local_storage import load_local_data, save_blended_scores

# -----------------------------
# SERVER URL (change to your server laptop IP)
# -----------------------------
SERVER = "http://192.168.1.3:8001"   # <<-- CHANGE this to your server laptop IP
# -----------------------------
# Simple logger
# -----------------------------
def log(message):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[FL CLIENT {ts}] {message}")


# Fixed categories (keeps client & server consistent)
CATEGORIES = [
    "business", "entertainment", "health", "politics",
    "science", "sports", "technology", "world"
]

# -----------------------------
# Safe numeric conversion helper
# -----------------------------
def to_float(x):
    """Convert numbers that may come as strings."""
    try:
        return float(x)
    except:
        return 0.0


# -----------------------------
# Score Computation
# -----------------------------
def compute_score(interaction):
    # Convert all numeric fields safely
    read_clicks = to_float(interaction.get("read_more_clicks", 0))
    reddit_clicks = to_float(interaction.get("reddit_clicks", 0))
    watch_time = to_float(interaction.get("total_watch_time", 0))
    watch_sessions = to_float(interaction.get("watch_sessions", 0))

    # Custom scoring weights
    w1 = 2.0     # read-more weight
    w2 = 2.5     # reddit weight
    w3 = 0.05    # watch-time weight (log scaled)
    w4 = 1.0     # watch-sessions weight

    score = (
        w1 * read_clicks +
        w2 * reddit_clicks +
        w3 * math.log(1 + watch_time) +
        w4 * watch_sessions
    )

    return to_float(score)


# -----------------------------
# Build category → score mapping (local)
# -----------------------------
def compute_category_scores():
    data = load_local_data()
    interactions = data.get("interactions", [])

    # Always include fixed categories with numeric zeros
    category_scores = {c: 0.0 for c in CATEGORIES}
    n_interactions = 0

    for it in interactions:
        category = it.get("category")
        if not category or category not in CATEGORIES:
            continue  # ignore unknown categories

        score_i = compute_score(it)
        category_scores[category] = to_float(category_scores.get(category, 0.0)) + to_float(score_i)
        n_interactions += 1

    return category_scores, n_interactions


# -----------------------------
# Fetch previous global model from server
# -----------------------------
def get_previous_global():
    url = f"{SERVER}/fl/global"
    log(f"Requesting previous global model from {url}")
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        payload = r.json()
        log(f"Received global response keys: {list(payload.keys())}")
        return payload  # expected {"global_model": {...}, "global_weight": W}
    except Exception as e:
        log(f"Failed to fetch global model: {e}")
        return {"error": f"Could not fetch global model: {e}"}


# -----------------------------
# Send local update to server (only local scores + n_interactions)
# -----------------------------
def send_update(category_scores, n_interactions):
    url = f"{SERVER}/fl/update"
    payload = {
        "category_scores": category_scores,
        "n_interactions": n_interactions
    }
    log(f"Sending local update to {url} with {n_interactions} interactions")
    try:
        r = requests.post(url, json=payload, timeout=10)
        r.raise_for_status()
        resp = r.json()
        log("Server acknowledged FL update.")
        return resp
    except Exception as e:
        log(f"Failed to send update: {e}")
        return {"error": f"Could not send update: {e}"}


# -----------------------------
# Blend local + previous global for recommendation only
# -----------------------------
def blend_scores(local, global_response, alpha=0.7):
    """
    Blend local (client) distribution with previous global distribution.
    alpha = weight on local (0..1)
    """

    # Extract global model dict
    if isinstance(global_response, dict) and "global_model" in global_response:
        global_dict = global_response.get("global_model", {})
    else:
        global_dict = {}

    # Ensure float values
    for k in list(global_dict.keys()):
        global_dict[k] = to_float(global_dict[k])

    for k in list(local.keys()):
        local[k] = to_float(local[k])

    # Ensure all fixed categories exist
    for c in CATEGORIES:
        local.setdefault(c, 0.0)
        global_dict.setdefault(c, 0.0)

    # Normalize local
    local_sum = sum(local.values())
    # Normalize global
    global_sum = sum(global_dict.values())

    blended = {}
    for cat in CATEGORIES:
        l = (local[cat] / (local_sum + 1e-9)) if local_sum > 0 else 0.0
        g = (global_dict[cat] / (global_sum + 1e-9)) if global_sum > 0 else 0.0
        blended[cat] = alpha * l + (1 - alpha) * g

    best_blended = max(blended, key=blended.get) if blended else None
    return blended, best_blended


# -----------------------------
# Main function called by backend (the new order)
# -----------------------------
def run_federated_learning():
    """
    New flow:
      1) fetch previous global model from server
      2) compute local category scores
      3) compute blended scores using previous global (for recommendations)
      4) send local scores + n_interactions to server (server will update global later)
    """
    try:
        # 1) fetch previous global model first
        prev_global = get_previous_global()
        if "error" in prev_global:
            return {"status": "error", "error": prev_global["error"]}

        # 2) compute local category scores
        category_scores, n_interactions = compute_category_scores()
        if n_interactions == 0:
            return {"status": "no_data"}

        # 3) compute local + prev_global blended distribution for recommendation
        blended_dist, best_blended = blend_scores(category_scores, prev_global, alpha=0.7)
        log(f"Best blended category locally: {best_blended}")

        # Persist blended distribution locally for downstream ranking
        save_blended_scores(blended_dist)
        log("Persisted blended distribution locally.")

        # 4) send ONLY local scores + n_interactions to server
        update_response = send_update(category_scores, n_interactions)

        return {
            "status": "ok",
            "previous_global": prev_global,
            "local_scores": category_scores,
            "sent_interactions": n_interactions,
            "server_update_response": update_response,
            "best_blended_category": best_blended,
            "blended_distribution": blended_dist
        }

    except Exception as e:
        return {"status": "error", "error": str(e)}


# -----------------------------
# If run manually
# -----------------------------
if __name__ == "__main__":
    print("\n=== Running FL Client Standalone ===")
    print(run_federated_learning())
    print("=== Done ===\n")


    
