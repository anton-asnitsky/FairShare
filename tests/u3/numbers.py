"""Numbers for the search without a model: always the same, and near for texts that share words."""

import re

from fairshare.local_model import LocalModelUnavailable

LENGTH = 768
COMMON = set("a an and are at by for from in is it its of on or pay pays paid that the this to who will with".split())
PREFIX = re.compile(r"task: search result \| query: |title: .* \| text: ")


def numbers_of(text):
    """One place in the list for each word. `hash` changes with every start, so it is not used."""
    vector = [0.0] * LENGTH
    vector[0] = 0.01  # a text without any known word has a direction too
    for word in re.findall(r"\w+", PREFIX.sub("", text.lower())):
        word = word if len(word) < 4 else word.removesuffix("s")
        if word not in COMMON:
            vector[1 + int.from_bytes(word.encode(), "big") % (LENGTH - 1)] += 1.0
    return tuple(vector)


class PretendedNumbers:
    """Stands in for Ollama. `is_running` can be switched off; `meanwhile` happens during a call."""

    def __init__(self):
        self.asked = []
        self.is_running = True
        self.meanwhile = lambda: None

    def embed(self, texts, seconds):
        self.asked.append((list(texts), seconds))
        self.meanwhile()
        if not self.is_running:
            raise LocalModelUnavailable("the local model cannot be reached")
        return [numbers_of(text) for text in texts]

    @property
    def builds(self):
        return sum(len(texts) > 1 for texts, _ in self.asked)
