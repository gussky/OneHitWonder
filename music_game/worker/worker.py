import os, json, time, sys, math
import pika
import redis
from prometheus_client import Counter, Histogram, start_http_server
import spotifyAPI
from enums import Fields, SubmissionStatus, Categories
from deezerAPI import DeezerAPI
from spotifyAPI import SpotifyAPI
from textutil import normalize, contains_words, title_matches

SONG_TTL = 7 * 24 * 3600  # cache songs for 1 week
NOT_FOUND_TTL = 24 * 3600 # remember answers Spotify couldn't match for 1 day
MAX_RANK = 1_000_000      # Deezer rank is roughly 0..1M, higher = more popular
METRICS_PORT = 8000       # Prometheus reads http://<pod>:8000/metrics

JOBS = Counter("worker_jobs_total", "Finished jobs", ["result"])
JOB_SECONDS = Histogram("worker_job_seconds", "Time to process one job")
CACHE = Counter("worker_cache_total", "Song lookups in the Redis cache", ["result"])
SPOTIFY = Counter("worker_spotify_searches_total", "Spotify search responses", ["status"])

# start at 0, so the graphs also show the first time something happens
for result in ["scored", "rejected", "failed"]:
    JOBS.labels(result)
for result in ["hit", "miss", "not_found"]:
    CACHE.labels(result)
for status in ["200", "429"]:
    SPOTIFY.labels(status)


def countSpotifySearch(response, *args, **kwargs):
    if response.url.startswith(f"{spotifyAPI.BASE_URL}/search"):
        SPOTIFY.labels(str(response.status_code)).inc()

# counted here and not in spotifyAPI.py, since the prefetcher uses that file too
spotifyAPI._session.hooks["response"].append(countSpotifySearch)


class Worker:
    def __init__(self, redis_client):
        self.redis = redis_client

    def process_job(self, job):
        #runs one submission through every step
        key = f"{Fields.SUBMISSION.value}:{job[Fields.SUBMISSION_ID]}"
        self.redis.hset(key, Fields.STATUS.value, SubmissionStatus.PROCESSING.value)

        question = self.getQuestion(job)
        song = self.getCachedAnswer(job, question)
        if song is not None:
            CACHE.labels("hit").inc()
        elif self.isKnownNotFound(job, question):
            CACHE.labels("not_found").inc()
        else:
            CACHE.labels("miss").inc()
            song = self.getNotCachedAnswer(job, question)

        reason = self.rejectionReason(job, question, song)
        if reason is not None:
            self.redis.hset(key, mapping={
                Fields.STATUS.value: SubmissionStatus.REJECTED.value,
                "reason": reason,
            })
            JOBS.labels("rejected").inc()
            return

        score = self.calcScore(job, song)
        self.updateScore(job, song, score)
        JOBS.labels("scored").inc()

    def getQuestion(self, job):
        """The question hash: question, question_category (optionally) question_value,
        e.g. the year for release_year or the artist for by_artist."""
        return self.redis.hgetall(f"{Fields.QUESTION.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}")

    def searchFilters(self, question):
        """Restrict the Deezer search to the asked-for artist/album on by_artist/by_album questions."""
        value = question.get(Fields.QUESTION_VALUE.value) or None
        match question.get(Fields.CATEGORY.value):
            case Categories.BY_ARTIST.value:
                return {"artist": value}
            case Categories.BY_ALBUM.value:
                return {"album": value}
        return {}

    def songKey(self, job, question):
        answer = normalize(job[Fields.ANSWER]).replace(" ", "_")
        # a song searched within an artist/album can differ from the plain search, so cache separately
        prefix = "".join(f"{k}={normalize(v).replace(' ', '_')}:" for k, v in self.searchFilters(question).items() if v)
        return f"{Fields.SONG.value}:{prefix}{answer}"

    def getCachedAnswer(self, job, question):
        """Return the song from Redis, or None if it isn't cached."""
        song = self.redis.hgetall(self.songKey(job, question))
        if not song or "rank" not in song:
            return None
        # Redis gives back strings
        song["year"] = int(song["year"])
        song["rank"] = int(song["rank"])
        return song

    def isKnownNotFound(self, job, question):
        """True if this answer was looked up recently and no matching song was found."""
        return self.redis.hexists(self.songKey(job, question), "not_found")

    def getNotCachedAnswer(self, job, question):
        """Look the song up on Spotify, rank with Deezer rank, and cache it.

        If nothing matches, cache that too (for NOT_FOUND_TTL) so the same answer doesn't
        cost a new Spotify call every time."""
        song = SpotifyAPI.search_song(job[Fields.ANSWER], **self.searchFilters(question))
        # Spotify search is fuzzy, so make sure it found the song the player meant
        if song and not title_matches(job[Fields.ANSWER], song["title"]):
            song = None
        key = self.songKey(job, question)
        if song:
            song["rank"] = self.fetchDeezerRank(song)
            self.redis.hset(key, mapping=song)
            self.redis.expire(key, SONG_TTL)
        else:
            self.redis.hset(key, "not_found", 1)
            self.redis.expire(key, NOT_FOUND_TTL)
        return song

    @staticmethod
    def fetchDeezerRank(song):
        """Best-effort Deezer rank lookup for obscurity scoring; 0 if unavailable."""
        try:
            return DeezerAPI.get_rank(song["title"], artist=song["artist"])
        except Exception as e:
            print(f"Deezer rank lookup failed: {e!r}", file=sys.stderr, flush=True)
            return 0

    def rejectionReason(self, job, question, song):
        """Return None if the song fits the question's category, otherwise explain why it was rejected."""
        if song is None:
            return f'Couldn\'t find a song matching "{job[Fields.ANSWER]}". Check the spelling or include the artist.'

        category = question.get(Fields.CATEGORY.value)
        value = question.get(Fields.QUESTION_VALUE.value, "").strip()
        if not value:
            # no constraint stored for this question, any real song counts
            return None

        song_label = f'"{song["title"]}" by {song["artist"]}'
        match category:
            case Categories.RELEASE_YEAR.value:
                if str(song["year"]) == value:
                    return None
                year = int(song["year"]) if str(song["year"]).isdigit() else 0
                if year <= 0:
                    return f"Couldn't verify the release year for {song_label}."
                if value.isdigit() and year > int(value):
                    return f"{song_label} wasn't released until {year}."
                return f"{song_label} was released in {year}."
            case Categories.KEYWORD_IN_TITLE.value:
                if normalize(value) in normalize(song["title"]):
                    return None
                return f'{song_label} doesn\'t have "{value}" in the title.'
            case Categories.BY_ARTIST.value:
                if contains_words(song["artist"], value):
                    return None
                return f'"{song["title"]}" is by {song["artist"]}.'
            case Categories.BY_ALBUM.value:
                if contains_words(song["album"], value):
                    return None
                return f'{song_label} is from the album "{song["album"]}".'
            case Categories.BY_SONG_TITLE.value:
                return None
            case _:
                print(f"Unknown category {category!r}, accepting answer", file=sys.stderr, flush=True)
                return None

    def matchesQuestion(self, job, question, song):
        """Return True if the song fits the question's category"""
        return self.rejectionReason(job, question, song) is None

    def calcScore(self, job, song):
        """Return 0-100, where a rarer answer scores higher."""
        raw_rank = int(song["rank"])
        if raw_rank <= 0:
            obscurity = 50.0  # neutral fallback if Deezer has no rank data
        else:
            rank = min(raw_rank, MAX_RANK)
            obscurity = 100 * (1 - (rank / MAX_RANK) ** 1.8)

        mentions = self.redis.hincrby(
            f"{Fields.MENTIONS.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}", song["track_id"], 1
        )
        uniqueness = 100 / (1 + math.log(mentions))
        base = 0.88 * obscurity + 0.12 * uniqueness

        return round(min(100, 1.02 * base + (8 if mentions == 1 else 0)))

    def updateScore(self, job, song, score):
        """Save the score and status "scored" on the submission, and update the leaderboard."""
        key = f"{Fields.SUBMISSION.value}:{job[Fields.SUBMISSION_ID]}"
        song_name = f"{song['title']} - {song['artist']}"
        self.redis.hset(key, mapping={
            Fields.STATUS.value: SubmissionStatus.SCORED.value,
            "score": score,
            "song": song_name,
        })
        self.redis.zincrby(f"{Fields.LEADERBOARD.value}:{job[Fields.DATE]}", score, job[Fields.PLAYER])
        self.redis.zadd(f"{Fields.ANSWERS.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}", {song_name: score})

    def on_msg(self, ch, method, properties, body):
        try:
            job = json.loads(body.decode("utf-8"))
            with JOB_SECONDS.time():
                self.process_job(job)
            print(f"Processed: {job['submission_id']}", flush=True)
            ch.basic_ack(method.delivery_tag)
        except Exception as e:
            # TODO: retry if Deezer or Redis is down. For now the job is dropped.
            JOBS.labels("failed").inc()
            print(f"ERR processing: {e!r}", file=sys.stderr, flush=True)
            ch.basic_nack(method.delivery_tag, requeue=False)

    def run(self, params):
        while True:
            try:
                conn = pika.BlockingConnection(params)
                ch = conn.channel()
                ch.queue_declare(queue="jobs", durable=False)
                ch.basic_qos(prefetch_count=1)  # one job at a time per worker
                ch.basic_consume(queue="jobs", on_message_callback=self.on_msg)
                print("Worker consuming...", flush=True)
                ch.start_consuming()
            except Exception as e:
                print(f"Worker connection error: {e!r}. Retrying in 2s", file=sys.stderr, flush=True)
                time.sleep(2)


if __name__ == "__main__":
    for name in ["RABBIT_USER", "RABBIT_PASS", "RABBIT_HOST", "REDIS_HOST", "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET"]:
        if os.getenv(name) is None:
            raise Exception(f"{name} must be set in environment")

    r = redis.Redis(host=os.environ["REDIS_HOST"], port=6379, decode_responses=True)
    creds = pika.PlainCredentials(os.environ["RABBIT_USER"], os.environ["RABBIT_PASS"])
    params = pika.ConnectionParameters(host=os.environ["RABBIT_HOST"], credentials=creds, heartbeat=30)
    start_http_server(METRICS_PORT)
    Worker(r).run(params)
