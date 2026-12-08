import os, json, time, sys, math
import pika
import redis
from enums import Fields, SubmissionStatus, Categories
from deezerAPI import DeezerAPI
from musicBrainzAPI import MusicBrainzAPI
from textutil import normalize, contains_words, title_matches

SONG_TTL = 7 * 24 * 3600  # cache songs for 1 week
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
        if song is not None and question.get(Fields.CATEGORY.value) == Categories.RELEASE_YEAR.value:
            self.confirmYear(job, question, song)

        if song is None or not self.matchesQuestion(job, question, song):
            self.redis.hset(key, Fields.STATUS.value, SubmissionStatus.REJECTED.value)
            return

        score = self.calcScore(job, song)
        self.updateScore(job, song, score)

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
        if not song:
            return None
        # Redis gives back strings
        song["year"] = int(song["year"])
        song["rank"] = int(song["rank"])
        return song

    def getNotCachedAnswer(self, job, question):
        """Look the song up on ext API and cache it. Return None if it doesnt exist"""
        song = DeezerAPI.search_song(job[Fields.ANSWER], **self.searchFilters(question))
        # Deezer search is fuzzy, so make sure it found the song the player meant
        if song and not title_matches(job[Fields.ANSWER], song["title"]):
            song = None
        if song:
            song["year_confirmed"] = 0  # Deezer's year, see confirmYear
            key = self.songKey(job, question)
            self.redis.hset(key, mapping=song)
            self.redis.expire(key, SONG_TTL)
        return song

    def confirmYear(self, job, question, song):
        """Swap Deezer's year for the original release year from MusicBrainz, once per cached song.

        Only done on release_year questions since MusicBrainz is slow (1 request/s).
        If MusicBrainz is down the Deezer year is used and it is tried again next time."""
        if str(song.get("year_confirmed")) == "1":
            return
        year, confirmed = self.originalYear(song)
        song["year"] = year
        if confirmed:
            song["year_confirmed"] = 1
            self.redis.hset(self.songKey(job, question), mapping={"year": year, "year_confirmed": 1})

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
                return contains_words(song["artist"], value)
            case Categories.BY_ALBUM.value:
                return contains_words(song["album"], value)
            case Categories.BY_SONG_TITLE.value:
                return True
            case _:
                print(f"Unknown category {category!r}, accepting answer", file=sys.stderr, flush=True)
                return True

    def calcScore(self, job, song):
        """Return 0-100, where a rarer answer scores higher."""
        raw_rank = int(song["rank"])
        if raw_rank <= 0:
            obscurity = 50.0  # neutral fallback if Deezer has no rank data
        else:
            rank = min(raw_rank, MAX_RANK)
            obscurity = 100 * (1 - math.sqrt(rank / MAX_RANK))

        mentions = self.redis.hincrby(
            f"{Fields.MENTIONS.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}", song["track_id"], 1
        )
        uniqueness = 100 / math.sqrt(mentions)

        return round(0.8 * obscurity + 0.2 * uniqueness)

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
