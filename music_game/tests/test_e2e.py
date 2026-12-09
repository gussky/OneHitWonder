"""Smoke test against the local stack: docker compose up --build -d, then pytest -m e2e"""
import time, uuid
from datetime import datetime, timezone
import pytest, redis, requests

API = "http://localhost:5000"
pytestmark = pytest.mark.e2e


def test_submission_gets_scored():
    today = datetime.now(timezone.utc).date().isoformat()  # the containers run in UTC
    r = redis.Redis(decode_responses=True)
    for i in range(1, 6):
        r.hset(f"question:{today}:{i}", mapping={"question": "A song by Queen",
               "question_category": "by_artist", "question_value": "Queen"})
    assert requests.get(f"{API}/question").status_code == 200

    player = f"e2e-{uuid.uuid4().hex[:6]}"
    res = requests.post(f"{API}/submissions", json={"player": player, "question": 1,
                                                    "answer": "Bohemian Rhapsody"})
    assert res.status_code == 202
    sub_id = res.json()["submission_id"]

    for _ in range(30):  # the worker calls Deezer, give it up to 15s
        sub = requests.get(f"{API}/submissions/{sub_id}").json()
        if sub["status"] in ("scored", "rejected"):
            break
        time.sleep(0.5)
    assert sub["status"] == "scored", sub

    players = [row["player"] for row in requests.get(f"{API}/leaderboard").json()["leaderboard"]]
    assert player in players
