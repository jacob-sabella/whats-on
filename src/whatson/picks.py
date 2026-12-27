"""Turns the guide and your flags into short lists."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .flags import Flags, Match
from .guide import Guide, Programme, normalise


@dataclass
class Pick:
    programme: Programme
    match: Match | None = None
    also_on: list[str] = field(default_factory=list)
    next_start: int | None = None


@dataclass
class Picks:
    now: list[Pick]
    now_genres: list[Pick]
    later: list[Pick]
    later_genres: list[Pick]


def collapse(picks: list[Pick]) -> list[Pick]:
    """One entry per title; the first one given wins. Only overlapping airings are "also on"."""
    kept: dict[str, Pick] = {}
    for pick in picks:
        first = kept.setdefault(pick.programme.key, pick)
        shown, other = first.programme, pick.programme
        name = other.channel.name
        overlaps = other.start < shown.stop and shown.start < other.stop
        if overlaps and name != shown.channel.name and name not in first.also_on:
            first.also_on.append(name)
    return list(kept.values())


def choose(guide: Guide, flags: Flags, now: int, hours: float, genre_limit: int) -> Picks:
    until = now + int(hours * 3600)
    current: list[Pick] = []
    upcoming: list[Pick] = []
    starts: dict[str, list[int]] = defaultdict(list)
    for programme in guide.programmes:
        if programme.stop <= now or programme.start >= until:
            continue
        if programme.start > now:
            starts[programme.key].append(programme.start)
        if match := flags.match(programme):
            (current if programme.start <= now else upcoming).append(Pick(programme, match))

    # A liked channel means "show me what is on it", so on its own it doesn't fill the later list.
    upcoming = [p for p in upcoming if any(kind != "channel" for kind, _ in p.match.reasons)]

    current.sort(key=lambda p: (-p.match.score, -p.programme.start))
    current = collapse(current)
    for pick in current:
        pick.next_start = min(starts[pick.programme.key], default=None)
    showing = {p.programme.key for p in current}
    upcoming = collapse([p for p in upcoming if p.programme.key not in showing])

    def joinable(pick: Pick) -> bool:
        length = pick.programme.stop - pick.programme.start
        return pick.programme.stop - now >= length / 3

    def best(picks: list[Pick]) -> list[Pick]:
        return sorted(picks, key=lambda p: -p.match.score)[:genre_limit]

    later_genres = best([p for p in upcoming if p.match.broad])
    return Picks(
        now=[p for p in current if not p.match.broad],
        now_genres=best([p for p in current if p.match.broad and joinable(p)]),
        later=[p for p in upcoming if not p.match.broad],
        later_genres=sorted(later_genres, key=lambda p: p.programme.start),
    )


def browse(
    guide: Guide,
    now: int,
    *,
    query: str = "",
    category: str = "",
    group: str = "",
    only_now: bool = False,
) -> list[Pick]:
    """Everything that matches the filters, liked or not."""
    words = normalise(query).split()
    category, group = normalise(category), normalise(group)
    found = []
    for programme in guide.programmes:
        if programme.stop <= now or (only_now and programme.start > now):
            continue
        if group and normalise(programme.channel.group) != group:
            continue
        if category and category not in map(normalise, programme.categories):
            continue
        if words:
            fields = (programme.title, programme.subtitle, programme.channel.name)
            text = normalise(" ".join(fields))
            if not all(word in text for word in words):
                continue
        found.append(Pick(programme))
    return collapse(found)


def facets(guide: Guide) -> dict[str, list[dict[str, object]]]:
    """What there is to like, by number of titles. Labels on over half the titles say nothing."""
    titles = {p.key for p in guide.programmes}
    tagged = {(c, p.key) for p in guide.programmes for c in p.categories}
    grouped = {(p.channel.group, p.key) for p in guide.programmes if p.channel.group}

    def count(pairs: set[tuple[str, str]], ceiling: float) -> list[dict[str, object]]:
        counts = Counter(value for value, _ in pairs)
        return [{"value": v, "titles": n} for v, n in counts.most_common() if n <= ceiling]

    return {
        "category": count(tagged, len(titles) / 2),
        "group": count(grouped, len(titles)),
        "channel": [
            {"value": name} for name in dict.fromkeys(c.name for c in guide.channels.values())
        ],
    }
