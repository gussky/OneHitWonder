import requests
from textutil import contains_words, title_matches

BASE_URL = "https://api.deezer.com"
_session = requests.Session()


class DeezerAPI:

    @staticmethod
    def get_rank(title, artist=None):
        """Return the Deezer popularity rank for a track, or 0 if not found.

        Raises RequestException if Deezer can't be reached.
        """
        queries = [f"{title} {artist}", title] if artist else [title]
        for query in queries:
            res = _session.get(f"{BASE_URL}/search", params={"q": query, "limit": 25}, timeout=5)
            res.raise_for_status()
            for hit in res.json().get("data") or []:
                if title_matches(title, hit["title"]) and (
                    not artist or contains_words(hit["artist"]["name"], artist)
                ):
                    return int(hit.get("rank", 0))
        return 0
