"""Reads an XMLTV guide and, optionally, the M3U playlist that goes with it."""

import gzip
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import cached_property

from .search import Index

DEFAULT_LENGTH = 30 * 60


def normalise(text: str) -> str:
    return " ".join(text.split()).casefold()


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    number: str = ""
    group: str = ""
    logo: str = ""
    stream: str = ""


@dataclass(frozen=True)
class Programme:
    channel: Channel
    start: int
    stop: int
    title: str
    subtitle: str = ""
    description: str = ""
    categories: tuple[str, ...] = ()
    episode: str = ""
    year: str = ""
    image: str = ""

    @property
    def key(self) -> str:
        return normalise(self.title)


@dataclass(frozen=True)
class Guide:
    channels: dict[str, Channel]
    programmes: tuple[Programme, ...]

    @property
    def ends(self) -> int:
        return max((p.stop for p in self.programmes), default=0)

    @cached_property
    def index(self) -> Index:
        return Index(self.programmes)


def parse_time(value: str) -> int:
    """XMLTV time to epoch seconds. Without an offset, XMLTV means UTC."""
    digits, _, offset = value.strip().partition(" ")
    moment = datetime.strptime(digits.ljust(14, "0"), "%Y%m%d%H%M%S")
    if re.fullmatch(r"[+-]\d{4}", offset):
        zone = datetime.strptime(offset, "%z").tzinfo
    else:
        zone = UTC
    return int(moment.replace(tzinfo=zone).timestamp())


def web_url(value: str | None) -> str:
    value = (value or "").strip()
    return value if value.startswith(("http://", "https://")) else ""


def _text(node: ET.Element, tag: str) -> str:
    return " ".join((node.findtext(tag) or "").split())


def _icon(node: ET.Element) -> str:
    icon = node.find("icon")
    return web_url(icon.get("src")) if icon is not None else ""


def _episode(node: ET.Element) -> str:
    for number in node.findall("episode-num"):
        if number.get("system") == "onscreen":
            return (number.text or "").strip()
    return ""


def parse_m3u(text: str) -> list[Channel]:
    channels: list[Channel] = []
    pending: Channel | None = None
    for line in map(str.strip, text.splitlines()):
        if line.startswith("#EXTINF:"):
            attributes = dict(re.findall(r'([\w-]+)="([^"]*)"', line))
            label = re.sub(r'[\w-]+="[^"]*"', "", line).partition(",")[2].strip()
            pending = Channel(
                id=attributes.get("tvg-id", ""),
                name=label or attributes.get("tvg-name", ""),
                number=attributes.get("tvg-chno", ""),
                group=attributes.get("group-title", ""),
                logo=web_url(attributes.get("tvg-logo")),
            )
        elif line and not line.startswith("#") and pending:
            channels.append(replace(pending, stream=web_url(line)))
            pending = None
    return channels


def parse_guide(xmltv: bytes, playlist: Iterable[Channel] = ()) -> Guide:
    if xmltv[:2] == b"\x1f\x8b":
        xmltv = gzip.decompress(xmltv)
    root = ET.fromstring(xmltv)

    playlist = list(playlist)
    by_id = {c.id: c for c in playlist if c.id}
    by_name = {normalise(c.name): c for c in playlist}
    channels: dict[str, Channel] = {}
    for node in root.iterfind("channel"):
        id_ = node.get("id") or ""
        name = _text(node, "display-name") or id_
        listed = by_id.get(id_) or by_name.get(normalise(name)) or Channel(id_, name)
        channels[id_] = replace(listed, id=id_, name=name, logo=_icon(node) or listed.logo)

    slots: dict[str, list[tuple[int, int | None, ET.Element]]] = defaultdict(list)
    for node in root.iterfind("programme"):
        try:
            start = parse_time(node.get("start") or "")
            stop = parse_time(node.get("stop") or "") if node.get("stop") else None
        except ValueError:
            continue
        slots[node.get("channel") or ""].append((start, stop, node))

    programmes = []
    for id_, entries in slots.items():
        channel = channels.setdefault(id_, by_id.get(id_) or Channel(id_, id_))
        entries.sort(key=lambda entry: entry[0])
        for index, (start, stop, node) in enumerate(entries):
            if stop is None:
                following = entries[index + 1 : index + 2]
                stop = following[0][0] if following else start + DEFAULT_LENGTH
            title = _text(node, "title")
            if not title or stop <= start:
                continue
            categories = (" ".join((c.text or "").split()) for c in node.iterfind("category"))
            programmes.append(
                Programme(
                    channel=channel,
                    start=start,
                    stop=stop,
                    title=title,
                    subtitle=_text(node, "sub-title"),
                    description=_text(node, "desc"),
                    categories=tuple(dict.fromkeys(c for c in categories if c)),
                    episode=_episode(node),
                    year=_text(node, "date")[:4],
                    image=_icon(node),
                )
            )
    programmes.sort(key=lambda p: p.start)
    return Guide(channels, tuple(programmes))
