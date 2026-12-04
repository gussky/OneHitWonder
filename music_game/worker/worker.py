import os, json, time, sys
import pika
import redis
import random
from enums import Fields, SubmissionStatus, Categories
from deezerAPI import DeezerAPI

class Worker:
    def __init__(self, redis_client):
        self.redis = redis_client

    def process_job(self, job):
        #runs one submission through every step
        key = f"submission:{job['submission_id']}"
        self.redis.hset(key, "status", "processing")

        song = self.getCachedAnswer(job)
        if song is None:
            song = self.getNotCachedAnswer(job)

        if song is None or not self.matchesQuestion(job, song):
            self.redis.hset(key, "status", "rejected")
            return

        score = self.calcScore(job, song)
        self.updateScore(job, song, score)

    def songKey(self, job):
        answer = job[Fields.ANSWER].strip().lower().replace(" ", "_")
        return f"{Fields.SONG.value}:{answer}"

    def getCachedAnswer(self, job):
        """Return the song from Redis, or None if it isn't cached."""
        return self.redis.hgetall(self.songKey(job)) or None

    def getNotCachedAnswer(self, job):
        """Look the song up on ext API and cache it. Return None if it doesnt exist"""
        song = DeezerAPI.search_song(job[Fields.ANSWER])
        if song:
            key = self.songKey(job)
            self.redis.hset(key, mapping=song)
            self.redis.expire(key, 7*24*3600) #store for 1w
        return song

    def matchesQuestion(self, job, song):
        """Return True if the song fits the question's category"""
        # TODO
        return True

    def calcScore(self, job, song):
        """Return 0-100, where a rarer answer scores higher"""
        # TODO
        return random.randint(0,100)

    def updateScore(self, job, song, score):
        """Save the score and status "scored" on the submission, and update the leaderboard."""
        # TODO
        key = f"{Fields.SUBMISSION.value}:{job[Fields.SUBMISSION_ID.value]}"
        self.redis.hset(key, mapping={"status": SubmissionStatus.SCORED.value, "score":score})
        self.redis.zincrby(f"{Fields.LEADERBOARD.value}:{job[Fields.DATE]}", score, job[Fields.PLAYER])
        self.redis.zadd(f"{Fields.ANSWERS.value}:{job[Fields.DATE]}:{job[Fields.QUESTION]}", {job[Fields.ANSWER]: score})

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
