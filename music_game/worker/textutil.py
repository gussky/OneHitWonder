import re
import unicodedata


def normalize(text):
    """Lowercase, strip accents, drop "(Remastered ...)"/"- Live" suffixes and punctuation."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"\(.*?\)|\[.*?\]| - .*$", "", text.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


def contains_words(text, part):
    """True if part appears in text as whole words, e.g. "Thriller" in "Thriller 25 Super Deluxe"."""
    text, part = normalize(text), normalize(part)
    return bool(part) and f" {part} " in f" {text} "


def title_matches(answer, title):
    """True if the player's answer and a song title are the same song name (loosely)."""
    answer, title = normalize(answer), normalize(title)
    return bool(answer) and bool(title) and (answer in title or title in answer)
