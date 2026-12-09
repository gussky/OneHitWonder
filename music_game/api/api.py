from datetime import date
from functools import wraps
import json
import os
from pathlib import Path
import random
import uuid

import pika
import redis
from enums import StatusCodes, SubmissionStatus

RABBIT_HOST = os.environ["RABBIT_HOST"]
RABBIT_USER = os.environ["RABBIT_USER"]
RABBIT_PASS = os.environ["RABBIT_PASS"]
REDIS_HOST = os.environ["REDIS_HOST"]

redis_DB = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

_QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.json"


def _load_question_bank():
    with _QUESTIONS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def ensure_questions_for_date(target_date: str):
    """Seed 5 questions in Redis for target_date if none exist yet."""
    bank = _load_question_bank()
    if len(bank) < 5:
        return []

    chosen = random.Random(target_date).sample(bank, 5)
    pipe = redis_DB.pipeline()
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
    return chosen


def handle_infra_errors(fn):
    """Catch Redis/RabbitMQ connection errors so endpoints stay clean."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except redis.RedisError as err:
            return {"message": f"Database error: {err}"}, StatusCodes.SERVICE_UNAVAILABLE
        except pika.exceptions.AMQPError as err:
            return {"message": f"Queue error: {err}"}, StatusCodes.SERVICE_UNAVAILABLE

    return wrapper


def send_job(job: dict):
    creds = pika.PlainCredentials(RABBIT_USER, RABBIT_PASS)
    params = pika.ConnectionParameters(host=RABBIT_HOST, credentials=creds, heartbeat=30)
    conn = pika.BlockingConnection(params)
    try:
        ch = conn.channel()
        ch.queue_declare(queue="jobs", durable=False)
        ch.basic_publish(
            exchange="",
            routing_key="jobs",
            body=json.dumps(job).encode("utf-8"),
        )
    finally:
        if conn.is_open:
            conn.close()


@handle_infra_errors
def get_question():
    """GET /question"""
    today = date.today().isoformat()
    pipe = redis_DB.pipeline()
    for i in range(1, 6):
        pipe.hgetall(f"question:{today}:{i}")
    questions = pipe.execute()

    if not any(questions):
        questions = ensure_questions_for_date(today)

    if not any(questions):
        return {"message": "No questions found for today"}, StatusCodes.NOT_FOUND

    result = {"date": today}
    for i, q in enumerate(questions, start=1):
        if "question" not in q or "question_category" not in q:
            return {"message": f"Question {i} is missing or incomplete"}, StatusCodes.NOT_FOUND
        result[f"question_{i}"] = q["question"]
        result[f"question_category_{i}"] = q["question_category"]

    return result, StatusCodes.OK


@handle_infra_errors
def create_submission(body):
    """POST /submissions"""
    if not isinstance(body, dict):
        return {"message": "Request body must be a JSON object"}, StatusCodes.BAD_REQUEST

    required = ["player", "question", "answer"]
    missing = [f for f in required if not str(body.get(f, "")).strip()]
    if missing:
        return {"message": f"Missing required fields: {', '.join(missing)}"}, StatusCodes.BAD_REQUEST

    try:
        question = int(body["question"])
    except (TypeError, ValueError):
        question = 0
    if not 1 <= question <= 5:
        return {"message": "question must be a number from 1 to 5"}, StatusCodes.BAD_REQUEST

    today = date.today().isoformat()
    if not redis_DB.exists(f"question:{today}:{question}"):
        ensure_questions_for_date(today)

    sub_id = str(uuid.uuid4())[:8]
    submission = {
        "submission_id": sub_id,
        "date": today,
        "player": str(body["player"]).strip(),
        "question": question,
        "answer": str(body["answer"]).strip(),
        "status": SubmissionStatus.QUEUED,
    }

    sub_key = f"submission:{sub_id}"
    redis_DB.hset(sub_key, mapping=submission)

    try:
        send_job(submission)
    except Exception:
        redis_DB.delete(sub_key)
        raise

    return submission, StatusCodes.ACCEPTED


@handle_infra_errors
def get_submission(submission_id):
    """GET /submissions/{submission_id}"""
    cleaned_id = str(submission_id or "").strip()
    sub = redis_DB.hgetall(f"submission:{cleaned_id}")
    if not sub:
        return {"message": "Submission not found"}, StatusCodes.NOT_FOUND

    return sub, StatusCodes.OK


@handle_infra_errors
def get_leaderboard(date_param=None, **kwargs):
    """GET /leaderboard?date=2026-12-02"""
    target_date = kwargs.get("date") or date_param or date.today().isoformat()
    try:
        date.fromisoformat(target_date)
    except ValueError:
        return {"message": "Invalid date format, expected YYYY-MM-DD"}, StatusCodes.BAD_REQUEST

    rows = redis_DB.zrevrange(f"leaderboard:{target_date}", 0, 9, withscores=True)
    return {
        "date": target_date,
        "leaderboard": [{"player": player, "score": int(score)} for player, score in rows],
    }, StatusCodes.OK


@handle_infra_errors
def get_answers():
    """GET /answers, a random sample of today's answers to each question"""
    today = date.today().isoformat()
    result = {"date": today}
    for i in range(1, 6):
        key = f"answers:{today}:{i}"
        answers = redis_DB.zrandmember(key, 50)
        scores = redis_DB.zmscore(key, answers) if answers else []
        result[f"answers_{i}"] = [
            {"answer": answer, "score": int(score)} for answer, score in zip(answers, scores)
        ]
    return result, StatusCodes.OK
