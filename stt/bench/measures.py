"""The arithmetic of the transcription measurements (AGI-166, AGI-167), without I/O.

* Word error rate: (substitutions + deletions + insertions) / words of the reference,
  over normalized words (lower case, no punctuation, accents kept: in Spanish "esta" and
  "está" are different words and Whisper is expected to tell them apart).
* Concurrency: the latency percentile per number of simultaneous tracks, and the largest
  number of tracks that stays within the threshold.
"""

import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass


def normalize(text: str) -> list[str]:
    """Words to compare: NFC, lower case, punctuation and symbols removed."""
    text = unicodedata.normalize("NFC", text).lower()
    kept = (" " if unicodedata.category(char)[0] in "PSZC" else char for char in text)
    return "".join(kept).split()


@dataclass(frozen=True)
class WordErrors:
    substitutions: int
    deletions: int
    insertions: int
    reference_words: int

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions

    @property
    def rate(self) -> float:
        if self.reference_words == 0:
            return 0.0 if self.errors == 0 else math.inf
        return self.errors / self.reference_words

    def __add__(self, other: "WordErrors") -> "WordErrors":
        return WordErrors(
            self.substitutions + other.substitutions,
            self.deletions + other.deletions,
            self.insertions + other.insertions,
            self.reference_words + other.reference_words,
        )


NO_ERRORS = WordErrors(0, 0, 0, 0)


def word_errors(reference: str, hypothesis: str) -> WordErrors:
    """Minimum edit alignment between the two texts, word by word (Levenshtein)."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    # cost[i][j]: (edits, substitutions, deletions, insertions) aligning ref[:i] with hyp[:j].
    cost = [[(0, 0, 0, 0)] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        cost[i][0] = (i, 0, i, 0)
    for j in range(1, len(hyp) + 1):
        cost[0][j] = (j, 0, 0, j)
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            if ref[i - 1] == hyp[j - 1]:
                cost[i][j] = cost[i - 1][j - 1]
                continue
            sub, dele, ins = cost[i - 1][j - 1], cost[i - 1][j], cost[i][j - 1]
            cost[i][j] = min(
                (sub[0] + 1, sub[1] + 1, sub[2], sub[3]),
                (dele[0] + 1, dele[1], dele[2] + 1, dele[3]),
                (ins[0] + 1, ins[1], ins[2], ins[3] + 1),
            )
    _, substitutions, deletions, insertions = cost[len(ref)][len(hyp)]
    return WordErrors(substitutions, deletions, insertions, len(ref))


def total(errors: Iterable[WordErrors]) -> WordErrors:
    """The rate of a language is over all its words, not the mean of the rates per file."""
    return sum(errors, NO_ERRORS)


def percentile(values: Sequence[float], p: float) -> float:
    """Percentile by linear interpolation between closest ranks (p in 0-100)."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    position = (len(ordered) - 1) * p / 100
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def concurrency_limit(
    latencies: Mapping[int, Sequence[float]],
    errors: Mapping[int, int],
    threshold_s: float,
    p: float = 95,
) -> int:
    """The largest number of tracks that, like every smaller one measured, keeps the
    percentile within the threshold and has no failed request. 0 if not even one does."""
    limit = 0
    for tracks in sorted(latencies):
        within = latencies[tracks] and percentile(latencies[tracks], p) <= threshold_s
        if not within or errors.get(tracks, 0):
            break
        limit = tracks
    return limit
