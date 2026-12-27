import gzip
import time
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from whatson.app import create_app
from whatson.config import Config
from whatson.flags import Flags
from whatson.guide import Channel, Guide, Programme, parse_guide, parse_m3u, parse_time
from whatson.picks import browse, choose, facets

NOW = 1_800_000_000
HOUR = 3600
FUN = Channel("1", "Fun TV", group="Comedy")
NEWS = Channel("2", "News TV", group="News")


def show(title, start=-0.25, hours=1.0, channel=FUN, **extra):
    begin = NOW + int(start * HOUR)
    return Programme(channel, begin, begin + int(hours * HOUR), title, **extra)


def guide(*programmes):
    ordered = tuple(sorted(programmes, key=lambda p: p.start))
    return Guide({c.id: c for c in (FUN, NEWS)}, ordered)


@pytest.fixture
def flags(tmp_path):
    return Flags.load(tmp_path / "flags.json")


def pick(flags, *programmes, genre_limit=8):
    return choose(guide(*programmes), flags, NOW, 12, genre_limit)


def titles(picks):
    return [p.programme.title for p in picks]


def test_times():
    assert parse_time("20270115080000 +0000") == NOW
    assert parse_time("20270115020000 -0600") == NOW
    assert parse_time("202701150800") == NOW
    with pytest.raises(ValueError):
        parse_time("")


def test_guide_joins_playlist_and_fills_missing_stop():
    playlist = parse_m3u(
        '#EXTM3U\n#EXTINF:-1 tvg-id="a" tvg-chno="7" group-title="Kids, etc",Toons, All Day\n'
        "http://tv/a\n"
    )
    assert playlist[0].name == "Toons, All Day"
    xml = b"""<tv><channel id="a"><display-name>Toons</display-name>
      <icon src="javascript:alert(1)"/></channel>
      <programme channel="a" start="20270115080000"><title>One</title></programme>
      <programme channel="a" start="20270115090000"><title>Two</title></programme>
      <programme channel="a" start="nonsense"><title>Bad</title></programme></tv>"""
    for data in (xml, gzip.compress(xml)):
        parsed = parse_guide(data, playlist)
        assert [(p.title, p.stop - p.start) for p in parsed.programmes] == [
            ("One", HOUR),
            ("Two", HOUR / 2),
        ]
        channel = parsed.programmes[0].channel
        assert (channel.number, channel.group, channel.stream) == ("7", "Kids, etc", "http://tv/a")
        assert channel.logo == ""


def test_nothing_is_shown_until_something_is_liked(flags):
    picks = pick(flags, show("Cheers", categories=("Comedy",)))
    assert not (picks.now or picks.now_genres or picks.later or picks.later_genres)


def test_liked_title_beats_hidden_genre_and_hidden_title_beats_liked_genre(flags):
    flags.set("title", "cheers", "like")
    flags.set("category", "Comedy", "hide")
    flags.set("group", "Comedy", "like")
    flags.set("title", "Junk", "hide")
    picks = pick(flags, show("Cheers", categories=("Comedy",)), show("Junk"))
    assert titles(picks.now) == ["Cheers"]
    assert not picks.now_genres


def test_genre_matches_stay_separate_and_short(flags):
    flags.set("category", "Comedy", "like")
    shows = [show(f"Show {n}", categories=("Comedy",)) for n in range(5)]
    ending = show("Nearly over", start=-0.9, categories=("Comedy",))
    picks = pick(flags, *shows, ending, genre_limit=3)
    assert not picks.now
    assert len(picks.now_genres) == 3
    assert "Nearly over" not in titles(picks.now_genres)


def test_keyword_matches_whole_words(flags):
    flags.set("keyword", "blues", "like")
    picks = pick(flags, show("A", description="The Blues live"), show("B", description="bluesy"))
    assert titles(picks.now) == ["A"]


def test_marathon_is_one_entry_with_next_airing(flags):
    flags.set("title", "Cheers", "like")
    picks = pick(flags, show("Cheers"), show("Cheers", 1), show("Cheers", 2, channel=NEWS))
    assert titles(picks.now) == ["Cheers"]
    assert picks.now[0].next_start == NOW + HOUR
    assert not picks.later


def test_liked_channel_only_shows_what_is_on_now(flags):
    flags.set("channel", "Fun TV", "like")
    picks = pick(flags, show("On"), show("Next", 1))
    assert titles(picks.now) == ["On"]
    assert not picks.later


def test_flags_survive_a_reload_and_can_be_cleared(flags):
    flags.set("title", "  Cheers ", "like")
    assert Flags.load(flags.path).get("title", "CHEERS") == "like"
    flags.set("title", "cheers", None)
    assert Flags.load(flags.path).entries() == []


def test_browse_and_facets():
    everything = guide(
        show("Cheers", categories=("Series", "Comedy")),
        show("Bulletin", 1, channel=NEWS, categories=("Series",)),
        show("Over", -3),
    )
    assert titles(browse(everything, NOW)) == ["Cheers", "Bulletin"]
    assert titles(browse(everything, NOW, only_now=True)) == ["Cheers"]
    assert titles(browse(everything, NOW, query="news tv")) == ["Bulletin"]
    assert titles(browse(everything, NOW, category="comedy")) == ["Cheers"]
    assert [f["value"] for f in facets(everything)["category"]] == ["Comedy"]


def test_also_on_leaves_out_other_airing_times():
    later = guide(show("Cheers"), show("Cheers", 5, channel=NEWS))
    assert browse(later, NOW)[0].also_on == []
    together = guide(show("Cheers"), show("Cheers", 0.25, channel=NEWS))
    assert browse(together, NOW)[0].also_on == ["News TV"]


def xmltv(title, start, stop):
    def stamp(t):
        return datetime.fromtimestamp(t, UTC).strftime("%Y%m%d%H%M%S +0000")

    return (
        f'<tv><channel id="a b"><display-name>Fun</display-name></channel><programme channel="a b"'
        f' start="{stamp(start)}" stop="{stamp(stop)}"><title>{title}</title></programme></tv>'
    )


def wait_for(client, check):
    for _ in range(100):
        body = client.get("/api/picks").json()
        if check(body["status"]):
            return body
        time.sleep(0.02)
    raise AssertionError(body)


def test_app_end_to_end_and_keeps_guide_through_an_outage(tmp_path):
    now = time.time()
    config = Config("http://tv/epg", "http://tv/m3u", tmp_path)

    def online(request):
        if request.url.path == "/m3u":
            return httpx.Response(200, text='#EXTINF:-1 tvg-id="a b",Fun\nhttp://tv/live\n')
        return httpx.Response(200, text=xmltv("Cheers", now - 60, now + HOUR))

    with TestClient(create_app(config, httpx.MockTransport(online))) as client:
        wait_for(client, lambda s: s["ready"])
        change = {"kind": "title", "value": "Cheers", "verdict": "like"}
        assert client.put("/api/flags", json=change).status_code == 200
        assert client.put("/api/flags", json=change | {"kind": "nope"}).status_code == 422
        item = client.get("/api/picks").json()["now"][0]
        assert (item["title"], item["flag"]) == ("Cheers", "like")
        assert "http://tv/live" in client.get(f"/{item['channel']['watch']}").text
        assert client.get("/widget").status_code == client.get("/").status_code == 200

    for bad in (httpx.Response(502), httpx.Response(200, text="<tv></tv>")):
        down = httpx.MockTransport(lambda _, bad=bad: bad)
        with TestClient(create_app(config, down)) as client:
            body = wait_for(client, lambda s: s["error"])
            assert body["status"]["ready"]
            assert body["now"][0]["channel"]["watch"]
