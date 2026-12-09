import pytest
from textutil import normalize, contains_words, title_matches
from worker import Worker, DeezerAPI, MusicBrainzAPI

SONG = {"track_id": 1, "title": "Bohemian Rhapsody", "artist": "Queen",
        "album": "A Night at the Opera", "year": 2011, "rank": 900000}


def test_textutil():
    assert normalize("Bohemian Rhapsody (Remastered 2011)") == "bohemian rhapsody"
    assert contains_words("Thriller 25 Super Deluxe", "thriller")
    assert not contains_words("Queensryche", "Queen")
    assert title_matches("bohemian rhapsody", "Bohemian Rhapsody - Remastered")


@pytest.fixture
def worker(r, monkeypatch):
    # no network: fake Deezer and MusicBrainz
    monkeypatch.setattr(DeezerAPI, "search_song", lambda text, **kw: dict(SONG))
    monkeypatch.setattr(MusicBrainzAPI, "first_release_year", lambda title, artist: 1975)
    return Worker(r)


def submit(worker, r, category, value, answer="Bohemian Rhapsody"):
    r.hset("question:2026-12-08:1", mapping={"question": "q", "question_category": category,
                                              "question_value": value})
    worker.process_job({"submission_id": "s1", "date": "2026-12-08", "player": "melker",
                        "question": 1, "answer": answer})
    return r.hgetall("submission:s1")


@pytest.mark.parametrize("category,value", [
    ("release_year", "1975"),  # MusicBrainz year, not Deezer's 2011
    ("by_artist", "Queen"),
    ("by_album", "A Night at the Opera"),
    ("keyword_in_title", "rhapsody"),
])
def test_accepted(worker, r, category, value):
    sub = submit(worker, r, category, value)
    assert sub["status"] == "scored"
    assert 0 < int(sub["score"]) <= 100
    assert r.zscore("leaderboard:2026-12-08", "melker") == int(sub["score"])


@pytest.mark.parametrize("category,value,answer", [
    ("release_year", "1990", "Bohemian Rhapsody"),
    ("by_artist", "ABBA", "Bohemian Rhapsody"),
    ("release_year", "1975", "Some Other Song"),  # Deezer found a different song
])
def test_rejected(worker, r, category, value, answer):
    assert submit(worker, r, category, value, answer)["status"] == "rejected"


def test_song_is_cached(worker, r, monkeypatch):
    submit(worker, r, "by_artist", "Queen")
    monkeypatch.setattr(DeezerAPI, "search_song", lambda *a, **kw: pytest.fail("not cached"))
    assert submit(worker, r, "by_artist", "Queen")["status"] == "scored"
