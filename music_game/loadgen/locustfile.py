"""Simple load generator: each Locust user plays the game like a person would.

    pip install -r requirements.txt
    locust -H http://129.192.69.2:30081      # GUI at http://localhost:8089

Spotify/Deezer only allow a few calls, so players mostly give answers that are
already cached: they copy songs others got scored today (GET /answers, like a real
player seeing popular answers), and otherwise pick a bare title from SONGS. A song
is only looked up once and then stays cached for a week.

In the GUI you set the number of players and change it while the test runs.
The Statistics/Charts tabs show failures (uptime) and median / 95th percentile latency,
including two extra rows:
  "submit -> result": time from sending an answer until the worker is done
  "play a game":      time for a player to get through all 5 questions and see the
                      leaderboard (thinking time included). A failure here means the
                      player could not finish: a request failed or an answer never got a result.
"""

import random
import time
import uuid

from locust import HttpUser, between, task

# fallback answers when nobody has answered a question yet. Some fit today's questions,
# most don't (rejected). Always sent as the bare title so each one is looked up only once.
SONGS = [
    ("Bohemian Rhapsody", "Queen"), ("Don't Stop Me Now", "Queen"), ("Dancing Queen", "ABBA"),
    ("Waterloo", "ABBA"), ("Mamma Mia", "ABBA"), ("Get Lucky", "Daft Punk"),
    ("One More Time", "Daft Punk"), ("Shake It Off", "Taylor Swift"), ("Love Story", "Taylor Swift"),
    ("Billie Jean", "Michael Jackson"), ("Thriller", "Michael Jackson"), ("Beat It", "Michael Jackson"),
    ("Come Together", "The Beatles"), ("Here Comes the Sun", "The Beatles"), ("Dreams", "Fleetwood Mac"),
    ("Go Your Own Way", "Fleetwood Mac"), ("Crazy in Love", "Beyoncé"), ("Ring of Fire", "Johnny Cash"),
    ("Girl on Fire", "Alicia Keys"), ("Night Fever", "Bee Gees"), ("Time After Time", "Cyndi Lauper"),
    ("Rhinestone Cowboy", "Glen Campbell"), ("Like a Virgin", "Madonna"), ("Purple Rain", "Prince"),
    ("Smooth", "Santana"), ("No Scrubs", "TLC"), ("Firework", "Katy Perry"), ("Take On Me", "a-ha"),
    ("Midnight City", "M83"), ("Tainted Love", "Soft Cell"), ("Summertime Sadness", "Lana Del Rey"),
    ("Set Fire to the Rain", "Adele"), ("Smells Like Teen Spirit", "Nirvana"), ("Africa", "Toto"),
]

RESULT_TIMEOUT = 30  # seconds before a submission counts as failed
COPY_SHARE = 0.8     # how often a player copies an answer others already got scored


class Player(HttpUser):
    wait_time = between(3, 10)  # user "thinks" between submits

    def on_start(self):
        self.name = f"load-{uuid.uuid4().hex[:6]}"

    @task
    def play(self):
        start = time.time()
        problems = []

        if not self.client.get("/question").ok:
            problems.append("could not load questions")
        popular = self.popular_answers()
        for question in range(1, 6):
            problem = self.answer(question, popular.get(question, []))
            if problem:
                problems.append(f"question {question}: {problem}")
            self.wait()
        if not self.client.get("/leaderboard").ok:
            problems.append("could not load leaderboard")

        # one row per finished (or failed) game in Locust's statistics
        self.report("play a game", start, RuntimeError("; ".join(problems)) if problems else None)

    def report(self, name, start, error):
        self.environment.events.request.fire(
            request_type="GAME", name=name,
            response_time=(time.time() - start) * 1000, response_length=0,
            exception=error, context={},
        )

    def popular_answers(self):
        """Song titles already scored today, per question. Those are cached, so no API calls."""
        res = self.client.get("/answers")
        if not res.ok:
            return {}
        data = res.json()
        # answers look like "Title - Artist"; send just the title like a player would type it
        return {q: [a["answer"].rsplit(" - ", 1)[0] for a in data.get(f"answers_{q}", [])]
                for q in range(1, 6)}

    def answer(self, question, popular):
        """Submit one answer and wait for its result. Returns a problem description, or None if it went fine."""
        if popular and random.random() < COPY_SHARE:
            answer = random.choice(popular)
        else:
            answer = random.choice(SONGS)[0]

        start = time.time()
        res = self.client.post("/submissions", json={"player": self.name, "question": question, "answer": answer})
        if res.status_code != 202:
            return f"answer not accepted ({res.status_code})"

        # poll like the frontend does until the worker has scored or rejected it
        submission_id = res.json()["submission_id"]
        error = TimeoutError(f"no result after {RESULT_TIMEOUT}s")
        while time.time() - start < RESULT_TIMEOUT:
            time.sleep(1)
            status = self.client.get(f"/submissions/{submission_id}", name="/submissions/[id]")
            if status.ok and status.json().get("status") in ("scored", "rejected"):
                error = None
                break

        # report the whole round trip as its own row in Locust's statistics
        self.report("submit -> result", start, error)
        return str(error) if error else None
