import pytest
import api

TODAY = api.date.today().isoformat()


@pytest.fixture(autouse=True)
def fake_infra(r, monkeypatch):
    monkeypatch.setattr(api, "redis_DB", r)
    monkeypatch.setattr(api, "send_job", lambda job: None)


def test_question(r):
    assert api.get_question()[1] == 404
    for i in range(1, 6):
        r.hset(f"question:{TODAY}:{i}", mapping={"question": "q", "question_category": "release_year"})
    body, status = api.get_question()
    assert status == 200 and body["question_5"] == "q"


@pytest.mark.parametrize("body,status", [
    ({"player": "melker", "question": 3, "answer": "Bohemian Rhapsody"}, 202),
    ({"player": "melker", "question": 3}, 400),
    ({"player": "melker", "question": 9, "answer": "x"}, 400),
])
def test_create_submission(body, status):
    assert api.create_submission(body)[1] == status


def test_get_submission():
    sub, _ = api.create_submission({"player": "melker", "question": 1, "answer": "x"})
    assert api.get_submission(sub["submission_id"])[0]["status"] == "queued"
    assert api.get_submission("nope")[1] == 404


def test_leaderboard(r):
    r.zadd(f"leaderboard:{TODAY}", {"a": 10, "b": 50})
    body, status = api.get_leaderboard()
    assert status == 200 and body["leaderboard"][0] == {"player": "b", "score": 50}
    assert api.get_leaderboard(date="bad")[1] == 400
