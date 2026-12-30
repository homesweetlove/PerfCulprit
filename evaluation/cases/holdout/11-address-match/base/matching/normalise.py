"""Bring addresses into a comparable form."""

SHORT = {"st": "street", "rd": "road", "ave": "avenue", "sq": "square"}


def normalise(text):
    words = []
    for word in text.lower().replace(",", " ").replace(".", " ").split():
        if word in SHORT:
            words.append(SHORT[word])
        else:
            words.append(word)
    return " ".join(words)
