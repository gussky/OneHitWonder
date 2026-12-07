import os, json, time, sys, math
import pika
import redis
from enums import Fields, SubmissionStatus, Categories
from deezerAPI import DeezerAPI
from musicBrainzAPI import MusicBrainzAPI
from textutil import normalize

SONG_TTL = 7 * 24 * 3600  # cache songs for 1 week
FALLBACK_TTL = 10 * 60    # only 10 min if MusicBrainz failed, so the year gets looked up again
MAX_RANK = 1_000_000      # Deezer rank is roughly 0..1M, higher = more popular


class Worker:
    def __init__(self, redis_client):
        self.redis = redis_client

    def process_job(self, job):
        #runs one submission through every step
        key = f"{Fields.SUBMISSION.value}:{job[Fields.SUBMISSION_ID]}"
        self.redis.hset(key, Fields.STATUS.value, SubmissionStatus.PROCESSING.value)

        question = self.getQuestion(job)
        song = self.getCachedAnswer(job, question)
        if song is None:
            song = self.getNotCachedAnswer(job, question)

        if song is None or not self.matchesQuestion(job, question, song):
            self.redis.hset(key, Fields.STATUS.value, SubmissionStatus.REJECTED.value)
            return

        score = self.calcScore(job, song)
        self.updateScore(job, song, score)

    def getQuestion(self, job):
        """The question hash: question, question_category and (optionally) question_value,
        e.g. the year for release_year or the artist for by_artist."""
        return self.redis.hgetall(f"{Fields.QUESTION.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}")

    def searchArtist(self, question):
        """Restrict the Deezer search to the asked-for artist on by_artist questions."""
        if question.get(Fields.CATEGORY.value) == Categories.BY_ARTIST.value:
            return question.get(Fields.QUESTION_VALUE.value) or None
        return None

    def songKey(self, job, question):
        answer = normalize(job[Fields.ANSWER]).replace(" ", "_")
        artist = self.searchArtist(question)
        if artist:
            return f"{Fields.SONG.value}:{normalize(artist).replace(' ', '_')}:{answer}"
        return f"{Fields.SONG.value}:{answer}"

    def getCachedAnswer(self, job, question):
        """Return the song from Redis, or None if it isn't cached."""
        song = self.redis.hgetall(self.songKey(job, question))
        if not song:
            return None
        # Redis gives back strings
        song["year"] = int(song["year"])
        song["rank"] = int(song["rank"])
        return song

    def getNotCachedAnswer(self, job, question):
        """Look the song up on ext API and cache it. Return None if it doesnt exist"""
        song = DeezerAPI.search_song(job[Fields.ANSWER], artist=self.searchArtist(question))
        # Deezer search is fuzzy, so make sure it found the song the player meant
        if song and not self.titleMatches(job[Fields.ANSWER], song["title"]):
            song = None
        if song:
            song["year"], confirmed = self.originalYear(song)
            key = self.songKey(job, question)
            self.redis.hset(key, mapping=song)
            self.redis.expire(key, SONG_TTL if confirmed else FALLBACK_TTL)
        return song

    @staticmethod
    def originalYear(song):
        """Deezer's year is often a remaster/compilation, so prefer MusicBrainz's first release.

        Returns (year, confirmed), confirmed is False if MusicBrainz couldn't be reached."""
        try:
            year = MusicBrainzAPI.first_release_year(song["title"], song["artist"])
        except Exception as e:
            print(f"MusicBrainz lookup failed, using Deezer year: {e!r}", file=sys.stderr, flush=True)
            return song["year"], False
        if year and (not song["year"] or year < song["year"]):
            return year, True
        return song["year"], True

    @staticmethod
    def titleMatches(answer, title):
        answer, title = normalize(answer), normalize(title)
        return bool(answer) and bool(title) and (answer in title or title in answer)

    def matchesQuestion(self, job, question, song):
        """Return True if the song fits the question's category"""
        category = question.get(Fields.CATEGORY.value)
        value = question.get(Fields.QUESTION_VALUE.value, "").strip()
        if not value:
            # no constraint stored for this question, any real song counts
            return True

        match category:
            case Categories.RELEASE_YEAR.value:
                return str(song["year"]) == value
            case Categories.KEYWORD_IN_TITLE.value:
                return normalize(value) in normalize(song["title"])
            case Categories.BY_ARTIST.value:
                return normalize(value) == normalize(song["artist"])
            case Categories.BY_ALBUM.value:
                return normalize(value) == normalize(song["album"])
            case Categories.BY_SONG_TITLE.value:
                return True
            case _:
                print(f"Unknown category {category!r}, accepting answer", file=sys.stderr, flush=True)
                return True

    def calcScore(self, job, song):
        """Return 0-100, where a rarer answer scores higher.

        Half comes from how obscure the song is on Deezer, half from how few
        players have given the same song to this question today."""
        rank = max(0, min(int(song["rank"]), MAX_RANK))
        obscurity = 100 * (1 - math.log10(rank + 1) / math.log10(MAX_RANK + 1))

        mentions = self.redis.hincrby(
            f"{Fields.MENTIONS.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}", song["track_id"], 1
        )
        uniqueness = 100 / mentions

        return round(0.5 * obscurity + 0.5 * uniqueness)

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
            self.process_job(job)
            print(f"Processed: {job['submission_id']}", flush=True)
            ch.basic_ack(method.delivery_tag)
        except Exception as e:
            # TODO: retry if Deezer or Redis is down. For now the job is dropped.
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
    for name in ["RABBIT_USER", "RABBIT_PASS", "RABBIT_HOST", "REDIS_HOST"]:
        if os.getenv(name) is None:
            raise Exception(f"{name} must be set in environment")

    r = redis.Redis(host=os.environ["REDIS_HOST"], port=6379, decode_responses=True)
    creds = pika.PlainCredentials(os.environ["RABBIT_USER"], os.environ["RABBIT_PASS"])
    params = pika.ConnectionParameters(host=os.environ["RABBIT_HOST"], credentials=creds, heartbeat=30)
    Worker(r).run(params)
