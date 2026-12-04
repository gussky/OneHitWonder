import requests
from enums import Fields, Categories

class DeezerAPI:

    # def search(self, job):
    #     category = job[Fields.CATEGORY]
    #     answer = job[Fields.ANSWER]
    #     match category:
    #         case Categories.RELEASE_YEAR | Categories.BY_SONG_TITLE :
    #             self.search_song(answer)
    #         case Categories.BY_ARTIST:
    #             self.search_artist(answer)
    #         case Categories.BY_ALBUM:
    #             self.search_album(answer)
    #         case _:
    #             raise TypeError("Category not matched")

    def search_song(self, text):
        res = requests.get("https://api.deezer.com/search", params={"q": text, "limit": 1}, timeout=5)
        hits = res.json()["data"]
        if not hits:
            return None

        # the search doesn't include the release date, so get the full track
        track = requests.get(f"https://api.deezer.com/track/{hits[0]['id']}", timeout=5).json()
        return {
            "track_id": track["id"],
            "title": track["title"],
            "artist": track["artist"]["name"],
            "album": track["album"]["title"],
            "year": int(track["release_date"][:4]),
            "rank": track["rank"],
        }