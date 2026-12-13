"""Lines, stations and factions are readable without an account (issue 201);
what belongs to a faction's members stays behind the login."""

import pytest

from app.api import announcements

PUBLIC_FACTION_READS = [
    "/factions/list",
    "/factions/member_counts",
    "/factions/detail/1",
    "/documents/faction/1",
]

# What the faction page shows to its visitors only once they log in
MEMBERS_ONLY = [
    "/users/faction/1",
    "/roles/faction/1",
    "/factions/1/activity",
    "/announcements/faction/1",
    "/currencies",
]


def _network(tenv):
    r = tenv.client.post(
        "/stations",
        json={"name": "Paris", "x": 100, "z": -250},
        headers=tenv.h("rails"),
    )
    assert r.status_code in (200, 201), r.text
    station_id = r.json()["station_id"]
    r = tenv.line("A", name="Ligne A")
    assert r.status_code in (200, 201), r.text
    return station_id


def test_lines_and_stations_are_readable_without_login(tenv):
    station_id = _network(tenv)

    r = tenv.client.get("/lines")
    assert r.status_code == 200
    assert [line["code"] for line in r.json()] == ["A"]

    r = tenv.client.get("/lines/A")
    assert r.status_code == 200

    r = tenv.client.get("/stations?limit=200")
    assert r.status_code == 200
    assert [s["name"] for s in r.json()] == ["Paris"]

    r = tenv.client.get(f"/stations/{station_id}")
    assert r.status_code == 200
    assert r.json()["name"] == "Paris"


@pytest.mark.parametrize("path", PUBLIC_FACTION_READS)
def test_faction_pages_are_readable_without_login(env, path):
    r = env.client.get(path)
    assert r.status_code == 200, r.text


def test_public_faction_carries_no_member_data(env):
    r = env.client.get("/factions/detail/1")
    body = r.json()
    assert body["name"] == "Alpha"
    assert not {"members", "users", "email"} & set(body)


@pytest.mark.parametrize("path", MEMBERS_ONLY)
def test_members_data_still_needs_a_login(env, path):
    env.client.app.include_router(announcements.router)
    r = env.client.get(path)
    assert r.status_code == 401
