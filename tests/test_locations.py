import pytest

from src.locations import germany_or_remote, is_germany, where


@pytest.mark.parametrize(
    "location",
    ["Berlin", "Munich, Bavaria", "München", "Köln", "Frankfurt am Main", "Kabelsketal, Saxony-Anhalt",
     "Deutschland", "Berlin, Berlin, Germany", "Hamburg", "Walldorf, Baden-Württemberg", "Berlin; Freiburg"],
)
def test_german_locations(location):
    assert is_germany(location)


@pytest.mark.parametrize(
    "location",
    ["London", "Paris, Île-de-France, France", "Zürich", "Amsterdam, Noord-Holland, Nederland", "", "Essential Tower, Lyon",
     "Ulmus Park, Brighton"],  # "Essen" / "Ulm" only as whole words
)
def test_non_german_locations(location):
    assert not is_germany(location)


@pytest.mark.parametrize(
    "record, expected",
    [
        ({"title": "Product Manager", "location": "London", "remote": True}, "remote"),
        ({"title": "Product Manager", "location": "Remote job", "remote": False}, "remote"),
        ({"title": "Product Manager", "location": "Homeoffice", "remote": False}, "remote"),
        ({"title": "Head of Product (100 % remote)", "location": "Lyon", "remote": False}, "remote"),
        ({"title": "Product Manager", "location": "Berlin/Remote", "remote": False}, "Germany + remote"),
        ({"title": "Product Manager", "location": "Munich", "remote": False}, "Germany"),
        ({"title": "Product Manager", "location": "Paris", "remote": False}, "other"),
        ({"title": "Product Manager (no remote)", "location": "London", "remote": False}, "other"),
        ({"title": "Product Manager (non-remote)", "location": "London"}, "other"),
        ({"title": "Product Manager", "location": "London, NOT REMOTE"}, "other"),
        ({"title": "Produktmanager (kein Homeoffice)", "location": "Wien"}, "other"),
        ({"title": "Product Manager (no remote)", "location": "Berlin"}, "Germany"),
        ({"title": "Product Manager (no remote)", "location": "London", "remote": True}, "remote"),
        ({"title": "Product Manager", "location": "No home office, remote possible"}, "remote"),
        ({"title": "Product Manager", "location": "", "remote": False}, "other"),
    ],
)
def test_where_and_default_rule(record, expected):
    assert where(record) == expected
    assert germany_or_remote(record) == (expected != "other")
