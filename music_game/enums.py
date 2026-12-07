from enum import Enum

class Fields(str, Enum):
    #redis key prefixes
    QUESTION = "question"
    SUBMISSION = "submission"
    SONG = "song"
    LEADERBOARD = "leaderboard"
    ANSWERS = "answers"
    MENTIONS = "mentions"
    #job fields
    SUBMISSION_ID = "submission_id"
    DATE = "date"
    PLAYER = "player"
    CATEGORY = "question_category"
    QUESTION_VALUE = "question_value"
    ANSWER = "answer"
    STATUS = "status"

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

class StatusCodes(int, Enum):
    OK = 200
    ACCEPTED = 202
    BAD_REQUEST = 400
    NOT_FOUND = 404
    INTERNAL_SERVER_ERROR = 500
    SERVICE_UNAVAILABLE = 503

    
