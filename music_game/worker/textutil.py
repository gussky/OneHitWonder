import re
import unicodedata


def normalize(text):
    """Lowercase, strip accents, drop "(Remastered ...)"/"- Live" suffixes and punctuation."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"\(.*?\)|\[.*?\]| - .*$", "", text.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())
