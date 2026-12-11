"""The package address registry: codes entered by admins, requests for a
territory or project, automatic numbering that never reuses a code."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app import discord_commands
from app.api import address_codes, admin, map_overlay
from app.database import (AuditLog, MapMarker, MapTerritory, Notification,
                          Role, User)

SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]
MAP = "OAOS_zoom"


@pytest.fixture
def aenv(env):  # noqa: F811
    """alice holds manage_territory in Alpha; bob is an Alpha member without
    it; root is an admin. Territory 1 is Alpha's, territory 2 bob's own,
    marker 1 an Alpha project, marker 2 a village."""
    for module in (map_overlay, admin, address_codes):
        env.client.app.include_router(module.router)
    s = env.Session()
    s.get(Role, 1).manage_territory = True
    s.add(Role(role_id=30, name="Membre", faction_id=1))
    s.commit()
    s.add_all(
        [
            User(
                user_id=3,
                username="bob",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=30,
            ),
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
        ]
    )
    s.commit()
    s.add_all(
        [
            MapTerritory(
                territory_id=1, map_name=MAP, name="Arla", faction_id=1, points=SQUARE
            ),
            MapTerritory(
                territory_id=2, map_name=MAP, name="Ferme", user_id=3, points=SQUARE
            ),
            MapMarker(
                marker_id=1,
                map_name=MAP,
                label="Port",
                kind="city",
                x=0,
                z=0,
                faction_id=1,
            ),
            MapMarker(
                marker_id=2,
                map_name=MAP,
                label="Village",
                kind="village",
                x=0,
                z=0,
                faction_id=1,
            ),
        ]
    )
    s.commit()
    s.close()
    return env


def _create(env, who="root", **body):  # noqa: F811
    return env.client.post("/address-codes", json=body, headers=env.h(who))


def _ask(env, who="alice", **body):  # noqa: F811
    return env.client.post("/address-codes/requests", json=body, headers=env.h(who))


def _codes(env, **params):  # noqa: F811
    r = env.client.get("/address-codes", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_admin_enters_codes_by_hand(aenv):
    r = _create(aenv, code="06", territory_id=1, note="Capitale")
    assert r.status_code == 201, r.text
    entry = r.json()
    assert entry["holder"] == "Alpha"
    assert entry["place_label"] == "Arla"
    assert entry["place_kind"] == "territory"
    assert entry["owner_faction_id"] == 1
    r = _create(aenv, code="12", holder_name="Services publics")
    assert r.status_code == 201, r.text
    r = _create(aenv, code="07", faction_id=1)
    assert r.status_code == 201, r.text
    assert [c["code"] for c in _codes(aenv)] == ["06", "07", "12"]
    s = aenv.Session()
    assert s.query(AuditLog).filter_by(action="address_code_changed").count() == 3
    s.close()


@pytest.mark.parametrize("code", ["6", "006", "ab", "6a", ""])
def test_codes_are_two_digits(aenv, code):
    r = _create(aenv, code=code, holder_name="X")
    assert r.status_code == 422


def test_exactly_one_target(aenv):
    r = _create(aenv, code="01")
    assert r.status_code == 422
    r = _create(aenv, code="01", territory_id=1, holder_name="X")
    assert r.status_code == 422


def test_unique_code_and_one_code_per_place(aenv):
    r = _create(aenv, code="06", territory_id=1)
    assert r.status_code == 201
    r = _create(aenv, code="06", holder_name="X")
    assert r.status_code == 409
    r = _create(aenv, code="08", territory_id=1)
    assert r.status_code == 409


def test_only_town_markers_get_codes(aenv):
    r = _create(aenv, code="05", marker_id=2)
    assert r.status_code == 422
    r = _create(aenv, code="05", marker_id=1)
    assert r.status_code == 201
    assert r.json()["place_kind"] == "project"


def test_only_admins_write(aenv):
    r = _create(aenv, who="alice", code="06", territory_id=1)
    assert r.status_code == 403
    r = aenv.client.get("/address-codes/requests", headers=aenv.h("alice"))
    assert r.status_code == 403


def test_request_accepted_gets_smallest_never_used_code(aenv):
    for code in ("01", "02", "04"):
        r = _create(aenv, code=code, holder_name=f"H{code}")
        assert r.status_code == 201
    # 02 retired: still reserved
    codes = {c["code"]: c["code_id"] for c in _codes(aenv)}
    r = aenv.client.put(
        f"/address-codes/{codes['02']}",
        json={"holder_name": "H02", "retired": True},
        headers=aenv.h("root"),
    )
    assert r.status_code == 200, r.text
    assert r.json()["retired_at"] is not None
    assert [c["code"] for c in _codes(aenv)] == ["01", "04"]
    assert [c["code"] for c in _codes(aenv, include_retired=True)] == [
        "01",
        "02",
        "04",
    ]

    r = _ask(aenv, territory_id=1, message="Pour la capitale")
    assert r.status_code == 201, r.text
    request_id = r.json()["request_id"]
    r = aenv.client.post(
        f"/address-codes/requests/{request_id}/accept", headers=aenv.h("root")
    )
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "03"
    assert r.json()["holder"] == "Alpha"

    s = aenv.Session()
    note = s.query(Notification).filter_by(user_id=1, kind="address_code").one()
    assert "03" in note.message
    s.close()

    # Freed: given again
    r = aenv.client.delete(f"/address-codes/{codes['02']}", headers=aenv.h("root"))
    assert r.status_code == 204
    r = aenv.client.get("/address-codes/next", headers=aenv.h("root"))
    assert r.json() == {"code": "02"}


def test_who_may_ask(aenv):
    # bob lacks manage_territory in Alpha
    r = _ask(aenv, who="bob", territory_id=1)
    assert r.status_code == 403
    # ... but his own territory is his
    r = _ask(aenv, who="bob", territory_id=2)
    assert r.status_code == 201, r.text
    r = _ask(aenv, who="alice", territory_id=2)
    assert r.status_code == 403
    r = _ask(aenv, who="alice", marker_id=1)
    assert r.status_code == 201, r.text
    r = _ask(aenv, who="alice", marker_id=2)
    assert r.status_code == 422


def test_one_pending_request_and_none_for_a_coded_place(aenv):
    r = _ask(aenv, territory_id=1)
    assert r.status_code == 201
    r = _ask(aenv, territory_id=1)
    assert r.status_code == 409
    r = _create(aenv, code="06", territory_id=2)
    assert r.status_code == 201
    r = _ask(aenv, who="bob", territory_id=2)
    assert r.status_code == 409


def test_refuse_and_withdraw(aenv):
    r = _ask(aenv, territory_id=1)
    request_id = r.json()["request_id"]
    r = aenv.client.post(
        f"/address-codes/requests/{request_id}/refuse",
        json={"reason": "Territoire pas encore construit"},
        headers=aenv.h("root"),
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "REFUSED"
    r = aenv.client.post(
        f"/address-codes/requests/{request_id}/accept", headers=aenv.h("root")
    )
    assert r.status_code == 409

    r = _ask(aenv, territory_id=1)
    request_id = r.json()["request_id"]
    r = aenv.client.delete(
        f"/address-codes/requests/{request_id}", headers=aenv.h("bob")
    )
    assert r.status_code == 403
    r = aenv.client.delete(
        f"/address-codes/requests/{request_id}", headers=aenv.h("alice")
    )
    assert r.status_code == 204
    r = aenv.client.get("/address-codes/requests/mine", headers=aenv.h("alice"))
    assert [q["status"] for q in r.json()] == ["CANCELLED", "REFUSED"]
    r = aenv.client.get("/address-codes/requests", headers=aenv.h("root"))
    assert r.json() == []


def test_code_outlives_its_territory(aenv):
    r = _create(aenv, code="06", territory_id=1)
    code_id = r.json()["code_id"]
    r = aenv.client.delete("/map/territories/1", headers=aenv.h("alice"))
    assert r.status_code == 204, r.text
    entry = _codes(aenv)[0]
    assert entry["code_id"] == code_id
    assert entry["territory_id"] is None
    assert entry["place_lost"] is True
    assert entry["place_label"] == "Arla"
    assert entry["holder"] == "Alpha"
    # Still reserved: a new request gets another code
    r = _ask(aenv, who="bob", territory_id=2)
    r = aenv.client.post(
        f"/address-codes/requests/{r.json()['request_id']}/accept",
        headers=aenv.h("root"),
    )
    assert r.json()["code"] == "01"


def test_change_a_code(aenv):
    r = _create(aenv, code="06", territory_id=1)
    code_id = r.json()["code_id"]
    _create(aenv, code="07", holder_name="X")
    r = aenv.client.put(
        f"/address-codes/{code_id}",
        json={"code": "07", "territory_id": 1},
        headers=aenv.h("root"),
    )
    assert r.status_code == 409
    r = aenv.client.put(
        f"/address-codes/{code_id}",
        json={"code": "16", "marker_id": 1, "note": "Port"},
        headers=aenv.h("root"),
    )
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "16"
    assert r.json()["place_label"] == "Port"
    assert r.json()["territory_id"] is None


def test_places_for_admins(aenv):
    r = aenv.client.get("/address-codes/places", headers=aenv.h("alice"))
    assert r.status_code == 403
    r = aenv.client.get("/address-codes/places", headers=aenv.h("root"))
    assert r.status_code == 200, r.text
    assert [(p["kind"], p["label"], p["holder"]) for p in r.json()] == [
        ("territory", "Arla", "Alpha"),
        ("territory", "Ferme", "bob"),
        ("project", "Port", "Alpha"),
    ]


# The bot's /adresse

SITE = "https://aide.example"


def _lookup(env, value):  # noqa: F811
    s = env.Session()
    try:
        return discord_commands.address_lookup(s, SITE, value)
    finally:
        s.close()


@pytest.mark.parametrize("value", ["06", "06-mairie", " 06-* ", "06 - gare"])
def test_adresse_finds_the_holder_of_a_code(aenv, value):
    _create(aenv, code="06", territory_id=1, note="Capitale")
    reply = _lookup(aenv, value)
    assert reply.public
    assert reply.title == "Code d'adresse 06 · Alpha"
    assert ("Lieu", "Territoire Arla") in reply.fields
    [(label, url)] = reply.buttons
    assert label == "Ouvrir sur la carte"
    assert url.startswith(f"{SITE}/actual?x=50&z=50")


def test_adresse_by_name_accents_and_case_ignored(aenv):
    _create(aenv, code="06", territory_id=1)
    _create(aenv, code="07", marker_id=1)
    _create(aenv, code="12", holder_name="Services publics")
    reply = _lookup(aenv, "SERVICES PUBLÏCS")
    assert reply.title.startswith("Code d'adresse 12")
    assert reply.buttons == []  # no place on the map
    reply = _lookup(aenv, "alpha")
    assert reply.title == "Codes d'adresse : « alpha »"
    assert "**06**" in reply.text and "**07**" in reply.text
    reply = _lookup(aenv, "Nulle part")
    assert reply.text.startswith("❌") and not reply.public


def test_adresse_on_free_and_retired_codes(aenv):
    r = _create(aenv, code="06", holder_name="X")
    assert _lookup(aenv, "08").text == "❌ Le code 08 n'est attribué à personne."
    aenv.client.put(
        f"/address-codes/{r.json()['code_id']}",
        json={"holder_name": "X", "retired": True},
        headers=aenv.h("root"),
    )
    assert "retiré" in _lookup(aenv, "06-x").text


def test_adresse_suggestions(aenv):
    _create(aenv, code="06", territory_id=1)
    _create(aenv, code="12", holder_name="Services publics")
    s = aenv.Session()
    try:
        assert discord_commands.address_choices(s, "06-") == [
            ("06 · Alpha (Arla)", "06")
        ]
        assert [c for _, c in discord_commands.address_choices(s, "")] == ["06", "12"]
        assert [c for _, c in discord_commands.address_choices(s, "serv")] == ["12"]
    finally:
        s.close()


def test_a_reply_with_a_map_button():
    from bot import commands as bot_commands
    from bot import slash

    reply = bot_commands.Reply.from_api(
        {
            "text": "x",
            "public": True,
            "title": "T",
            "buttons": [
                ["Ouvrir sur la carte", f"{SITE}/actual?x=1&z=2"],
                ["Piège", "javascript:alert(1)"],
            ],
        }
    )
    assert reply.buttons == [("Ouvrir sur la carte", f"{SITE}/actual?x=1&z=2")]
    [button] = slash.to_message(reply)["view"].children
    assert button.url == f"{SITE}/actual?x=1&z=2"
