from enum import Enum

class SubmissionStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    SCORED = "scored"
    REJECTED = "rejected"

class ApiSource(str, Enum):
    SPOTIFY = "spotify"
    MUSICBRAINZ = "musicbrainz"
    DEEZER = "deezer"
    CACHE = "cache"

class Categories(str, Enum):
    RELEASE_YEAR = "release_year"
    KEYWORD_IN_TITLE = "keyword_in_title"

    BY_SONG_TITLE = "song_title"
    BY_ARTIST = "by_artist"
    BY_ALBUM = "by_album"