from datetime import date, timedelta
import json
import os
from pathlib import Path
import random
import time

import redis
from deezerAPI import DeezerAPI
from enums import Categories, Fields
from spotifyAPI import SpotifyAPI
from textutil import normalize

INTERVAL_SECONDS = int(os.getenv("PREFETCH_INTERVAL_SECONDS", "3600"))
SONG_TTL = 7 * 24 * 3600

_QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.json"


def load_question_bank():
    with _QUESTIONS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def song_key(title: str, category: str, value: str) -> str:
    """Match Worker.songKey() so pre-warmed songs are cache hits."""
    answer = normalize(title).replace(" ", "_")
    # Worker.searchFilters() uses "artist" for by_artist and "album" for by_album
    prefix = {Categories.BY_ARTIST.value: "artist", Categories.BY_ALBUM.value: "album"}.get(category)
    if prefix and value:
        return f"{Fields.SONG.value}:{prefix}={normalize(value).replace(' ', '_')}:{answer}"
    return f"{Fields.SONG.value}:{answer}"


def spotify_query_for_question(category: str, value: str) -> str | None:
    if not value:
        return None
    match category:
        case Categories.RELEASE_YEAR.value:
            return f"year:{value}"
        case Categories.KEYWORD_IN_TITLE.value:
            return f"track:{value}"
        case Categories.BY_ARTIST.value:
            return f"artist:{value}"
        case Categories.BY_ALBUM.value:
            return f"album:{value}"
        case _:
            return None


def warm_question_songs(r, q: dict):
    """Pre-fetch matching tracks from Spotify + Deezer rank into Redis."""
    if not (os.getenv("SPOTIFY_CLIENT_ID") and os.getenv("SPOTIFY_CLIENT_SECRET")):
        return

    category = q["question_category"]
    value = q.get("question_value", "")
    query = spotify_query_for_question(category, value)
    if not query:
        return

    try:
        tracks = SpotifyAPI._search(query)
    except Exception as err:
        print(f"Spotify prefetch failed for {query!r}: {err!r}", flush=True)
        return

    cached = 0
    for track in tracks:
        title = track["name"]
        artist = track["artists"][0]["name"]
        key = song_key(title, category, value)
        # skip songs already cached, but replace a "not found" marker left by the worker
        if not title or r.hexists(key, "rank"):
            continue

        release = track.get("album", {}).get("release_date") or ""
        try:
            rank = DeezerAPI.get_rank(title, artist=artist)
        except Exception:
            rank = 0

        r.delete(key)  # drop a "not found" marker, if there is one
        r.hset(
            key,
            mapping={
                "track_id": track["id"],
                "title": title,
                "artist": artist,
                "album": track["album"]["name"],
                "year": int(release[:4]) if release[:4].isdigit() else 0,
                "rank": rank,
            },
        )
        r.expire(key, SONG_TTL)
        cached += 1

    if cached:
        print(f"Pre-warmed {cached} songs for {category}={value!r}", flush=True)


def seed_date(r, bank, target_date: str):
    """Seed 5 questions in Redis for target_date if not already present."""
    if len(bank) < 5:
        print("Question bank has fewer than 5 questions, skipping.", flush=True)
        return

    if r.exists(f"question:{target_date}:1"):
        chosen = [r.hgetall(f"question:{target_date}:{i}") for i in range(1, 6)]
    else:
        #chosen = random.Random(target_date).sample(bank, 5)
        chosen = bank[:5]
        pipe = r.pipeline()
        for i, q in enumerate(chosen, start=1):
            pipe.hset(
                f"question:{target_date}:{i}",
                mapping={
                    "question": q["question"],
                    "question_category": q["question_category"],
                    "question_value": q.get("question_value", ""),
                },
            )
        pipe.execute()
        print(f"Seeded 5 questions for {target_date}", flush=True)

    for q in chosen:
        if q:
            warm_question_songs(r, q)


def main():
    redis_host = os.environ["REDIS_HOST"]
    r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
    bank = load_question_bank()
    print(f"Prefetcher started (interval={INTERVAL_SECONDS}s, bank={len(bank)} questions)", flush=True)

    while True:
        try:
            today = date.today()
            for offset in (0, 1):
                seed_date(r, bank, (today + timedelta(days=offset)).isoformat())
        except redis.RedisError as err:
            print(f"Redis error in prefetcher: {err!r}", flush=True)
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
