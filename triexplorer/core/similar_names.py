"""Deterministic name-similarity groups using whole words, not substrings.

The overlap score is shared whole-word characters divided by the larger
basename's word-character count. Case is ignored; extensions are excluded
for files. Every member must individually match its group's anchor at >=60%.
This avoids non-transitive chains of weakly related filenames.
Distinct multi-digit build/year identifiers also cannot be conflated.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import os
import re
from typing import Iterable

MIN_SIMILARITY = 0.60
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def word_counts(name: str, folder: bool = False) -> Counter[str]:
    basename = name if folder else os.path.splitext(name)[0]
    return Counter(_WORD.findall(basename.casefold()))


def word_weight(words: Counter[str]) -> int:
    return sum(len(word) * count for word, count in words.items())


def shared_word_weight(left: Counter[str], right: Counter[str]) -> int:
    return sum(len(word) * min(count, right.get(word, 0))
               for word, count in left.items())


def compatible_build_numbers(left: Counter[str], right: Counter[str]) -> bool:
    """Avoid grouping distinct years/builds despite generic-word overlap.

    Short numeric tokens (e.g. 1, 2 for chapter numbers) are allowed.
    Long numeric identifiers must match when present on both sides.
    """
    a = {word for word in left if word.isdecimal() and len(word) >= 4}
    b = {word for word in right if word.isdecimal() and len(word) >= 4}
    return not a or not b or a == b


def similarity(left: str, right: str, *, left_folder: bool = False,
               right_folder: bool = False) -> float:
    a = word_counts(left, left_folder)
    b = word_counts(right, right_folder)
    denominator = max(word_weight(a), word_weight(b))
    if not denominator or not compatible_build_numbers(a, b):
        return 0.0
    return shared_word_weight(a, b) / denominator


def group_similar_names(items: Iterable[tuple[int, str, bool]],
                        threshold: float = MIN_SIMILARITY) -> list[list[int]]:
    """Return clusters of source-row indexes; singleton rows are omitted.

    Items are first alphabetized for stable anchors independent of directory
    enumeration order. Each candidate compares to group anchors, not arbitrary
    members, so A~B and B~C cannot chain together when A and C do not match.
    An inverted word index excludes candidates with zero shared whole words.
    """
    if not 0 < threshold <= 1:
        raise ValueError("Similarity threshold must be in (0,1]")
    ordered = sorted(items, key=lambda item: (item[1].casefold(), item[1], item[0]))
    prepared = [(row, word_counts(name, folder)) for row, name, folder in ordered]
    frequencies: Counter[str] = Counter()
    for _, words in prepared:
        frequencies.update(words.keys())

    def prefix(words: Counter[str], weight: int):
        """Exact weighted-overlap prefix filter, with globally ordered words.

        If shared mass >= threshold * max(lengths), the pair must share a
        word in both prefixes. Stop once the prefix exceeds (1-t)*length.
        Rare/long words first dramatically reduces useless candidates.
        """
        result = []
        consumed = 0
        for word in sorted(words, key=lambda w: (frequencies[w], -len(w), w)):
            result.append(word)
            consumed += len(word) * words[word]
            if consumed > (1 - threshold) * weight:
                break
        return result

    anchors: list[tuple[Counter[str], int, list[int]]] = []
    posting: dict[str, list[int]] = defaultdict(list)
    for source_row, tokens in prepared:
        weight = word_weight(tokens)
        if not weight:
            continue
        prefix_words = prefix(tokens, weight)
        candidate_ids = set()
        for word in prefix_words:
            candidate_ids.update(posting[word])
        winner = None
        best = -1.0
        for anchor_id in sorted(candidate_ids):
            leader_words, leader_weight, _members = anchors[anchor_id]
            if not compatible_build_numbers(tokens, leader_words):
                continue
            score = shared_word_weight(tokens, leader_words) / max(weight, leader_weight)
            if score >= threshold - 1e-12 and score > best:
                best, winner = score, anchor_id
        if winner is not None:
            anchors[winner][2].append(source_row)
        else:
            index = len(anchors)
            anchors.append((tokens, weight, [source_row]))
            for word in prefix_words:
                posting[word].append(index)
    return [members for _, _, members in anchors if len(members) > 1]
