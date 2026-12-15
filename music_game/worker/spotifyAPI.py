import os
import time
import requests
from textutil import contains_words, title_matches

AUTH_URL = "https://accounts.spotify.com/api/token"
BASE_URL = "https://api.spotify.com/v1"
_session = requests.Session()


class SpotifyAPI:
    _token = None
    _token_expires_at = 0.0

    @classmethod
    def _get_token(cls, force_refresh=False):
        now = time.monotonic()
        if not force_refresh and cls._token and now < cls._token_expires_at:
            return cls._token

        client_id = os.environ["SPOTIFY_CLIENT_ID"]
        client_secret = os.environ["SPOTIFY_CLIENT_SECRET"]
        res = _session.post(
            AUTH_URL,
            data={"grant_type": "client_credentials"},
            auth=(client_id, client_secret),
            timeout=5,
        )
        res.raise_for_status()
        payload = res.json()
        cls._token = payload["access_token"]
        cls._token_expires_at = now + max(30, int(payload.get("expires_in", 3600)) - 30)
        return cls._token

    @classmethod
    def _search(cls, query):
        token = cls._get_token()
        res = _session.get(
            f"{BASE_URL}/search",
            params={"q": query, "type": "track", "limit": 10},
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )
        if res.status_code == 401:
            token = cls._get_token(force_refresh=True)
            res = _session.get(
                f"{BASE_URL}/search",
                params={"q": query, "type": "track", "limit": 10},
                headers={"Authorization": f"Bearer {token}"},
                timeout=5,
            )
        if not res.ok:
            raise requests.HTTPError(f"{res.status_code} {res.reason}: {res.text}", response=res)
        return res.json().get("tracks", {}).get("items") or []

    @classmethod
    def search_song(cls, text, artist=None, album=None):
        """Return the best matching track as a flat dict, or None if nothing matches.

        Raises RequestException if Spotify can't be reached.
        """
        def wanted(track):
            track_artists = " ".join(a["name"] for a in track.get("artists", []))
            return title_matches(text, track["name"]) \
                and (not artist or contains_words(track_artists, artist)) \
                and (not album or contains_words(track["album"]["name"], album))

        queries = [f"{text} {artist or album}", text] if (artist or album) else [text]

        fallback = []
        title_fallback = []
        for query in queries:
            found = cls._search(query)
            fallback = fallback or found
            matching = [h for h in found if wanted(h)]
            if matching:
                hits = matching
                break
            if not title_fallback:
                title_fallback = [h for h in found if title_matches(text, h["name"])]
        else:
            hits = title_fallback or fallback

        if not hits:
            return None

        track = hits[0]
        release = track.get("album", {}).get("release_date") or ""
        return {
            "track_id": track["id"],
            "title": track["name"],
            "artist": track["artists"][0]["name"],
            "album": track["album"]["name"],
            "year": int(release[:4]) if release[:4].isdigit() else 0,
            "popularity": int(track.get("popularity", 0)),
        }
