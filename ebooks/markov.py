"""A tiny word-level Markov chain — the whole trick behind every _ebooks bot.

For each run of `order` words in the corpus, remember which word came next.
To generate, start from a sentence opener and keep picking a random
"next word" until we hit an end marker.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

BEGIN = "\x02"  # start-of-sentence marker
END = "\x03"    # end-of-sentence marker


class Chain:
    def __init__(self, order: int = 2):
        self.order = order
        # state (tuple of words) -> {next_word: count}
        self.model: dict[tuple[str, ...], dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.sentences: set[str] = set()  # originals, so we can avoid quoting verbatim

    # ---- training -------------------------------------------------------
    def train(self, sentences: list[str]) -> "Chain":
        for s in sentences:
            words = s.split()
            if len(words) < 2:
                continue
            self.sentences.add(" ".join(words).lower())
            padded = [BEGIN] * self.order + words + [END]
            for i in range(len(padded) - self.order):
                state = tuple(padded[i : i + self.order])
                self.model[state][padded[i + self.order]] += 1
        return self

    # ---- generation -----------------------------------------------------
    def _next(self, state: tuple[str, ...], rng: random.Random) -> str:
        choices = self.model[state]
        words, weights = zip(*choices.items())
        return rng.choices(words, weights=weights, k=1)[0]

    def walk(self, rng: random.Random | None = None) -> str:
        rng = rng or random.Random()
        state = (BEGIN,) * self.order
        out: list[str] = []
        while True:
            word = self._next(state, rng)
            if word == END:
                return " ".join(out)
            out.append(word)
            state = state[1:] + (word,)

    def make_sentence(
        self,
        max_chars: int = 280,
        min_words: int = 3,
        tries: int = 200,
        rng: random.Random | None = None,
    ) -> str | None:
        """Generate a sentence that fits a tweet and isn't a verbatim copy."""
        rng = rng or random.Random()
        for _ in range(tries):
            s = self.walk(rng)
            if len(s) > max_chars or len(s.split()) < min_words:
                continue
            if s.lower() in self.sentences:  # pure copy of the source — boring
                continue
            return s
        return None

    # ---- persistence ----------------------------------------------------
    def save(self, path: str | Path) -> None:
        data = {
            "order": self.order,
            "model": [[list(k), dict(v)] for k, v in self.model.items()],
            "sentences": sorted(self.sentences),
        }
        Path(path).write_text(json.dumps(data))

    @classmethod
    def load(cls, path: str | Path) -> "Chain":
        data = json.loads(Path(path).read_text())
        c = cls(order=data["order"])
        for k, v in data["model"]:
            c.model[tuple(k)] = defaultdict(int, v)
        c.sentences = set(data["sentences"])
        return c
