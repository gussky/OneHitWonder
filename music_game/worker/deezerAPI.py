import requests

BASE_URL = "https://api.deezer.com"


class DeezerAPI:

    @staticmethod
    def search_song(text, artist=None):
        """Return the best matching track as a flat dict, or None if nothing matches.

        If artist is given, the search is restricted to that artist (Deezer advanced search).
        
        Raises RequestException if Deezer can't be reached.
        """
        query = f'artist:"{artist}" track:"{text}"' if artist else text
        res = requests.get(f"{BASE_URL}/search", params={"q": query, "limit": 1}, timeout=5)
        res.raise_for_status()
        hits = res.json().get("data") or []
        if not hits:
            return None

        #search doesnt include the release date so get the full track
        track = requests.get(f"{BASE_URL}/track/{hits[0]['id']}", timeout=5).json()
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
