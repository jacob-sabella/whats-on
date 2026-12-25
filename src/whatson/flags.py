"""The things you like and the things you never want to see."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, get_args

from .guide import Programme, normalise

Kind = Literal["title", "keyword", "channel", "category", "group"]
Verdict = Literal["like", "hide"]
KINDS: tuple[Kind, ...] = get_args(Kind)

WEIGHTS: dict[Kind, int] = {
    "title": 100,
    "keyword": 60,
    "channel": 50,
    "category": 20,
    "group": 20,
}


@dataclass(frozen=True)
class Match:
    """Why a programme was picked. `broad` means only a genre or a group matched."""

    score: int
    reasons: tuple[tuple[Kind, str], ...]

    @property
    def broad(self) -> bool:
        return all(kind in ("category", "group") for kind, _ in self.reasons)


@dataclass
class Flags:
    path: Path
    _flags: dict[tuple[Kind, str], tuple[str, Verdict]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "Flags":
        flags = cls(path)
        if path.exists():
            for entry in json.loads(path.read_text("utf-8")):
                kind, value, verdict = entry["kind"], entry["value"], entry["verdict"]
                if kind not in KINDS or verdict not in get_args(Verdict):
                    raise ValueError(f"{path}: unknown flag {entry}")
                flags._flags[kind, normalise(value)] = (value, verdict)
        return flags

    def set(self, kind: Kind, value: str, verdict: Verdict | None) -> None:
        value = " ".join(value.split())
        changed = dict(self._flags)
        changed.pop((kind, normalise(value)), None)
        if verdict:
            changed[kind, normalise(value)] = (value, verdict)
        self._save(changed)
        self._flags = changed

    def get(self, kind: Kind, value: str) -> Verdict | None:
        found = self._flags.get((kind, normalise(value)))
        return found[1] if found else None

    def entries(self) -> list[dict[str, str]]:
        return _entries(self._flags)

    @property
    def any_likes(self) -> bool:
        return any(verdict == "like" for _, verdict in self._flags.values())

    def _save(self, flags: dict[tuple[Kind, str], tuple[str, Verdict]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        text = json.dumps(_entries(flags), indent=2, ensure_ascii=False)
        temporary.write_text(text + "\n", "utf-8")
        temporary.replace(self.path)

    def match(self, programme: Programme) -> Match | None:
        """A flag on the title itself wins; otherwise anything hidden rules it out."""
        title = self.get("title", programme.title)
        if title == "hide":
            return None

        found: list[tuple[Kind, str, Verdict]] = []
        candidates: list[tuple[Kind, str]] = [("channel", programme.channel.name)]
        candidates += [("category", category) for category in programme.categories]
        candidates.append(("group", programme.channel.group))
        for kind, value in candidates:
            if verdict := self.get(kind, value):
                found.append((kind, value, verdict))
        text = f"{programme.title}\n{programme.subtitle}\n{programme.description}"
        for (kind, _), (value, verdict) in self._flags.items():
            if kind == "keyword" and _mentions(text, value):
                found.append((kind, value, verdict))

        if title != "like" and any(verdict == "hide" for *_, verdict in found):
            return None
        reasons = [(kind, value) for kind, value, verdict in found if verdict == "like"]
        if title == "like":
            reasons.append(("title", programme.title))
        if not reasons:
            return None
        reasons.sort(key=lambda reason: -WEIGHTS[reason[0]])
        return Match(sum(WEIGHTS[kind] for kind, _ in reasons), tuple(reasons))


def _entries(flags: dict[tuple[Kind, str], tuple[str, Verdict]]) -> list[dict[str, str]]:
    return [
        {"kind": kind, "value": value, "verdict": verdict}
        for (kind, _), (value, verdict) in sorted(flags.items())
    ]


def _mentions(text: str, keyword: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", text, re.IGNORECASE) is not None
