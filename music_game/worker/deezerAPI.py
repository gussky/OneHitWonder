import requests
from textutil import contains_words, title_matches

BASE_URL = "https://api.deezer.com"
_session = requests.Session()


class DeezerAPI:

    @staticmethod
    def search_song(text, artist=None, album=None):
        """Return the best matching track as a flat dict, or None if nothing matches.

        The first hit with a matching title (and artist/album, if given) is preferred.
        (Deezer's artist:/album: search filters are unreliable, and the top hit is often
        a cover, compilation or reissue.)

        Raises RequestException if Deezer can't be reached.
        """
        def wanted(hit):
            return title_matches(text, hit["title"]) \
                and (not artist or contains_words(hit["artist"]["name"], artist)) \
                and (not album or contains_words(hit["album"]["title"], album))

        # also try with the artist/album in the query, for songs that are hard to find by title alone
        queries = [text] + ([f"{text} {artist or album}"] if artist or album else [])
        hits = []
        for query in queries:
            res = _session.get(f"{BASE_URL}/search", params={"q": query, "limit": 25}, timeout=5)
            res.raise_for_status()
            found = res.json().get("data") or []
            hits = hits or found
            matching = [h for h in found if wanted(h)]
            if matching:
                hits = matching
                break
        if not hits:
            return None

        #search doesnt include the release date so get the full track
        track = _session.get(f"{BASE_URL}/track/{hits[0]['id']}", timeout=5).json()
        if "error" in track:
            return None

        release = track.get("release_date") or track.get("album", {}).get("release_date") or "0000"
        return {
            "track_id": track["id"],
            "title": track["title"],
            "artist": track["artist"]["name"],
            "album": track["album"]["title"],
            "year": int(release[:4]),
            "rank": track.get("rank", 0),
        }
