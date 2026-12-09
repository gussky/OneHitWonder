import re
import time
import requests
from textutil import normalize

BASE_URL = "https://musicbrainz.org/ws/2"
# MusicBrainz requires a descriptive User-Agent and allows ~1 request per second
HEADERS = {"User-Agent": "wonder-music-trivia/1.0 (student project)"}
MIN_INTERVAL = 1.1
_session = requests.Session()
_session.headers.update(HEADERS)


class MusicBrainzAPI:
    _last_request = 0.0

    @classmethod
    def _get(cls, path, params, retries=4):
        for attempt in range(retries):
            wait = cls._last_request + MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            cls._last_request = time.monotonic()
            res = _session.get(f"{BASE_URL}{path}", params={**params, "fmt": "json"}, timeout=15)
            if res.status_code == 503:  # rate limited, back off and retry
                time.sleep(3 * 2 ** attempt)  # 3, 6, 12, 24s
                continue
            res.raise_for_status()
            return res.json()
        res.raise_for_status()

    @classmethod
    def first_release_year(cls, title, artist):
        """Earliest year any recording of this song by this artist was released, or None.

        Deezer only knows when the album it found came out (often remaster or), 
        so this is used to get the songs original year"""
        title_n, artist_n = normalize(title), normalize(artist)
        # search with the real names (normalizing drops "&" etc. which breaks the search),
        # just without "(Remastered 2011)" style suffixes and quotes
        title_q = re.sub(r"\(.*?\)|\[.*?\]| - .*$", "", title).replace('"', "").strip()
        artist_q = artist.replace('"', "").strip()
        data = cls._get("/recording", {
            "query": f'recording:"{title_q}" AND artist:"{artist_q}"',
            "limit": 100,
        })
        years = [
            int(rec["first-release-date"][:4])
            for rec in data.get("recordings", [])
            if rec.get("first-release-date", "")[:4].isdigit()
            and normalize(rec.get("title", "")) == title_n
            and any(normalize(c.get("name", "")) == artist_n for c in rec.get("artist-credit", []))
        ]
        return min(years) if years else None
