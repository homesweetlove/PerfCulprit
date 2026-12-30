"""Bring addresses into a comparable form."""

SHORT = {"st": "street", "rd": "road", "ave": "avenue", "sq": "square"}


def normalise(text):
    """Lower case, no punctuation, abbreviations written out."""
    words = text.lower().replace(",", " ").replace(".", " ").split()
    return " ".join([SHORT.get(word, word) for word in words])
