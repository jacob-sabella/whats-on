import pytest

from whatson.guide import Channel, Guide, Programme
from whatson.picks import browse

NOW = 1_800_000_000
TITLES = [
    "Law & Order: Special Victims Unit",
    "Law & Order",
    "Family Feud",
    "Pokémon the Series",
    "SpongeBob SquarePants",
    "M*A*S*H",
    "Kitchen Nightmares",
    "Are You Smarter Than a Fifth Grader?",
    "Devil's Rapids",
    "Border Patrol",
]


def search(query, *titles, channel="Some TV"):
    on = Channel("1", channel)
    shows = tuple(
        Programme(on, NOW + n, NOW + 3600 + n, title) for n, title in enumerate(titles or TITLES)
    )
    return [p.programme.title for p in browse(Guide({"1": on}, shows), NOW, query=query)]


@pytest.mark.parametrize(
    ("query", "title"),
    [
        ("law and order", "Law & Order"),
        ("law & order", "Law & Order"),
        ("Law order", "Law & Order"),
        ("order law", "Law & Order"),
        ("lw and ordr", "Law & Order"),
        ("svu", "Law & Order: Special Victims Unit"),
        ("familyfeud", "Family Feud"),
        ("family fued", "Family Feud"),
        ("fam", "Family Feud"),
        ("pokemon", "Pokémon the Series"),
        ("sponge bob square pants", "SpongeBob SquarePants"),
        ("mash", "M*A*S*H"),
        ("kitchen nitemares", "Kitchen Nightmares"),
        ("smarter than a 5th grader are you", "Are You Smarter Than a Fifth Grader?"),
        ("devils rapids", "Devil's Rapids"),
    ],
)
def test_finds(query, title):
    assert search(query)[0] == title


@pytest.mark.parametrize("query", ["zzzxqv", "law pokemon", "2025", "?!"])
def test_finds_nothing(query):
    assert search(query) == []


def test_best_match_comes_before_an_earlier_one():
    assert search("order", "Border Patrol", "Odder", "Order") == ["Order", "Border Patrol", "Odder"]


def test_equal_matches_stay_soonest_first():
    assert search("some tv", "B", "A") == ["B", "A"]


def test_long_dash_and_other_scripts():
    assert search("новости", "Новости – 24") == ["Новости – 24"]
