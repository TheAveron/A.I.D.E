"""Account preferences: the theme and the map display (notifications:
test_notification_settings.py)."""

import pytest

from app.api import preferences
from app.database import UserPreferences


@pytest.fixture
def penv(env):
    env.client.app.include_router(preferences.router)
    return env


def test_the_defaults_when_nothing_was_saved(penv):
    r = penv.client.get("/preferences", headers=penv.h("alice"))
    assert r.status_code == 200
    assert r.json() == {
        "theme": "dark",
        "map_display": None,
        "hide_discord_avatar": False,
    }
    s = penv.Session()
    assert s.query(UserPreferences).count() == 0  # reading creates nothing
    s.close()


def test_preferences_need_a_login(penv):
    assert penv.client.get("/preferences").status_code == 401
    assert penv.client.put("/preferences", json={"theme": "dark"}).status_code == 401


def test_a_change_only_touches_what_was_sent(penv):
    h = penv.h("alice")
    r = penv.client.put("/preferences", json={"theme": "light"}, headers=h)
    assert r.status_code == 200
    assert r.json() == {
        "theme": "light",
        "map_display": None,
        "hide_discord_avatar": False,
    }
    assert penv.client.get("/preferences", headers=h).json()["theme"] == "light"
    # somebody else's are their own
    other = penv.client.get("/preferences", headers=penv.h("newbie")).json()
    assert other == {
        "theme": "dark",
        "map_display": None,
        "hide_discord_avatar": False,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "purple"},
        {"theme": None},
        {"map_display": {"hidden_layers": "players"}},
    ],
)
def test_bad_values_are_refused(penv, body):
    r = penv.client.put("/preferences", json=body, headers=penv.h("alice"))
    assert r.status_code == 422


def test_the_map_display_is_saved_and_given_back(penv):
    shown = {
        "hidden_layers": ["players"],
        "hidden_kinds": ["village", "woodland_mansion"],
        "hidden_factions": [2, None],
    }
    h = penv.h("alice")
    r = penv.client.put("/preferences", json={"map_display": shown}, headers=h)
    assert r.status_code == 200
    assert penv.client.get("/preferences", headers=h).json()["map_display"] == shown
    # The theme is left alone, and another change leaves the map alone
    assert r.json()["theme"] == "dark"
    penv.client.put("/preferences", json={"theme": "light"}, headers=h)
    assert penv.client.get("/preferences", headers=h).json()["map_display"] == shown
    # Each account has its own
    assert (
        penv.client.get("/preferences", headers=penv.h("newbie")).json()["map_display"]
        is None
    )


@pytest.mark.parametrize(
    "shown",
    [
        {"hidden_layers": ["the_sky"]},
        {"hidden_kinds": ["x" * 31]},
        {"hidden_factions": list(range(501))},
    ],
)
def test_a_strange_map_display_is_refused(penv, shown):
    r = penv.client.put(
        "/preferences", json={"map_display": shown}, headers=penv.h("alice")
    )
    assert r.status_code == 422
