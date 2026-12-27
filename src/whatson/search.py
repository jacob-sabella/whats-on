"""Fuzzy search over the guide: forgiving about spelling, best matches first."""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from typing import TYPE_CHECKING

from rapidfuzz.distance import OSA

if TYPE_CHECKING:
    from .guide import Programme

# Nice to match, but a title without them still counts.
FILLERS = frozenset({"a", "an", "and", "in", "of", "on", "the", "to"})
TITLE, OTHER = 1.0, 0.8


def words(text: str) -> tuple[str, ...]:
    """Plain lower-case words: no accents or apostrophes, "&" as "and", "M*A*S*H" as "mash"."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c) and c not in "'’‘`")
    text = re.sub(r"&|(?<=\s)\+(?=\s)", " and ", text)
    text = re.sub(r"(?<![^\W_])([^\W\d_])[.*](?=[^\W\d_](?![^\W_]))", r"\1", text)
    return tuple(re.findall(r"[^\W_]+", text))


def similarity(wanted: str, word: str) -> float:
    """How well a typed word fits a word in the guide: 1 is exact, 0 is no match."""
    if word == wanted:
        return 1.0
    if word.startswith(wanted):
        return 0.9
    if wanted in word:
        return 0.7
    if not wanted.isalpha():
        return 0.0
    # Skipped letters, as in "smpsns". Short words must also end the same: "lw" for "law".
    if word[0] == wanted[0] and 1 < len(wanted) < len(word) <= len(wanted) * 2:
        letters = iter(word)
        if all(letter in letters for letter in wanted):
            if len(wanted) >= 4 or word[-1] == wanted[-1]:
                return 0.5
    if len(wanted) < 4:
        return 0.0
    allowed = 3 if len(wanted) >= 9 else 2 if len(wanted) == 8 else 1
    if OSA.distance(wanted, word, score_cutoff=allowed) <= allowed:
        return 0.6
    # A typo in a word that isn't finished yet.
    if len(wanted) >= 5 and len(word) > len(wanted):
        if OSA.distance(wanted, word[: len(wanted)], score_cutoff=allowed) <= allowed:
            return 0.5
    return 0.0


def _joined(wanted: str, parts: tuple[str, ...]) -> bool:
    """Whether adjacent words run together start with it: "familyfeud" for "Family Feud"."""
    return any("".join(parts[i:]).startswith(wanted) for i in range(len(parts)))


class Index:
    """The words of every title, episode name and channel in a guide."""

    def __init__(self, programmes: "Iterable[Programme]"):
        self._words: dict[str, tuple[str, ...]] = {}
        for p in programmes:
            for text in (p.title, p.subtitle, p.channel.name):
                if text not in self._words:
                    self._words[text] = words(text)
        self._texts: dict[str, list[str]] = defaultdict(list)
        self._shapes: list[tuple[str, str, str]] = []
        for text, parts in self._words.items():
            for word in set(parts):
                self._texts[word].append(text)
            if len(parts) > 1:
                initials = "".join(word[0] for word in parts)
                self._shapes.append((text, "".join(parts), initials))

    def _matches(self, wanted: str) -> dict[str, float]:
        """Every text that has the word, or something like it, and how well it fits."""
        found: dict[str, float] = {}
        for word, texts in self._texts.items():
            if score := similarity(wanted, word):
                for text in texts:
                    if score > found.get(text, 0):
                        found[text] = score
        if len(wanted) >= 3:
            for text, run_together, initials in self._shapes:
                if found.get(text, 0) >= 0.8:
                    continue
                if wanted in initials or (
                    wanted in run_together and _joined(wanted, self._words[text])
                ):
                    found[text] = 0.8
        return found

    def search(self, query: str, programmes: "Iterable[Programme]") -> "list[Programme]":
        """The programmes that match the query, best first. Equal matches stay in order.

        Every word has to match something, except that a long query may miss one.
        """
        asked = words(query)
        if not asked:
            return []
        needed = [w for w in asked if w not in FILLERS] or list(asked)
        matches = [self._matches(word) for word in needed]
        may_miss = 1 if len(needed) >= 4 else 0
        phrase = " ".join(asked)

        def closeness(title: str) -> float:
            text = " ".join(self._words[title])
            if text == phrase:
                return 0.3
            if f"{text} ".startswith(f"{phrase} "):
                return 0.2
            return 0.1 if phrase in text else 0.0

        ranked: list[tuple[float, Programme]] = []
        for p in programmes:
            total, missed, in_title = 0.0, 0, 0
            for found in matches:
                best = max(
                    found.get(p.title, 0) * TITLE,
                    found.get(p.subtitle, 0) * OTHER,
                    found.get(p.channel.name, 0) * OTHER,
                )
                missed += not best
                if missed > may_miss:
                    break
                total += best
                in_title += p.title in found
            else:
                score = total / len(needed) + closeness(p.title)
                if in_title == len(needed):  # the less else there is in the title, the better
                    score += 0.1 * min(1, len(asked) / len(self._words[p.title]))
                ranked.append((round(score, 3), p))
        ranked.sort(key=lambda item: -item[0])
        return [p for _, p in ranked]
