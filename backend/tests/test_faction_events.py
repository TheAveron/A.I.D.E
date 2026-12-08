"""The activity feed of a faction: what gets recorded, and who may read it."""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import admin_market, documentation, join_requests
from app.database import Faction, Role, User


@pytest.fixture
def fenv(env, monkeypatch, tmp_path):  # noqa: F811
    """env + join requests, admin offers, documents in a temporary folder.

    Alpha (1) gets an officer "oscar" (handle_members) and a plain member
    "rory"; Beta (2) a leader "bob"; "root" is a server admin.
    """
    for module in (join_requests, admin_market):
        env.client.app.include_router(module.router)
    monkeypatch.setattr(documentation, "DOCS_DIR", tmp_path / "documents")
    s = env.Session()
    s.add(Faction(faction_id=2, name="Beta", is_approved=True))
    s.commit()
    s.add_all(
        [
            Role(role_id=30, name="Officier", faction_id=1, handle_members=True),
            Role(role_id=32, name="Membre", faction_id=1),
            Role(
                role_id=40,
                name="Chef",
                faction_id=2,
                accept_offers=True,
                create_offers=True,
            ),
            Role(role_id=41, name="Membre", faction_id=2),
        ]
    )
    s.commit()
    s.add_all(
        [
            User(
                user_id=10,
                username="oscar",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=30,
            ),
            User(
                user_id=12,
                username="rory",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=32,
            ),
            User(
                user_id=20,
                username="bob",
                hashed_password=PW_HASH,
                faction_id=2,
                role_id=40,
            ),
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
        ]
    )
    s.commit()
    s.close()
    return env


def _feed(env, who="alice", faction_id=1, **params):  # noqa: F811
    r = env.client.get(
        f"/factions/{faction_id}/activity", params=params, headers=env.h(who)
    )
    assert r.status_code == 200, r.text
    return r.json()


def _kinds(env, who="alice", faction_id=1):  # noqa: F811
    return [e["kind"] for e in _feed(env, who, faction_id)]


def _offer(env, who="alice", faction_id=1, **extra):  # noqa: F811
    body = {
        "offer_type": "SELL",
        "item_description": "épée",
        "currency_name": "Diamant",
        "price_per_unit": 2,
        "quantity": 10,
        "faction_id": faction_id,
        **extra,
    }
    r = env.client.post("/offers/create", json=body, headers=env.h(who))
    assert r.status_code == 201, r.text
    return r.json()["offer_id"]


# Who may read it


def test_only_members_read_the_feed(fenv):
    assert fenv.client.get("/factions/1/activity").status_code == 401
    r = fenv.client.get("/factions/1/activity", headers=fenv.h("bob"))
    assert r.status_code == 403
    # not even a server admin: this is the faction's own business
    r = fenv.client.get("/factions/1/activity", headers=fenv.h("root"))
    assert r.status_code == 403
    assert _feed(fenv, "rory") == []


def test_join_requests_are_only_shown_to_those_who_handle_members(fenv):
    s = fenv.Session()
    s.get(Faction, 1).requires_approval = True
    s.commit()
    s.close()
    r = fenv.client.post(
        "/join_requests", json={"faction_id": 1}, headers=fenv.h("newbie")
    )
    assert r.status_code == 201, r.text
    request_id = r.json()["request_id"]
    r = fenv.client.post(f"/join_requests/{request_id}/refuse", headers=fenv.h("oscar"))
    assert r.status_code == 200, r.text

    assert _kinds(fenv, "oscar") == ["join_refused", "join_requested"]
    assert _kinds(fenv, "alice") == ["join_refused", "join_requested"]
    assert _kinds(fenv, "rory") == []


# What gets recorded


def test_joining_leaving_and_being_kicked(fenv):
    r = fenv.client.patch(
        "/users/update/2", json={"faction_id": 2}, headers=fenv.h("newbie")
    )
    assert r.status_code == 200, r.text
    joined = _feed(fenv, "bob", 2)[0]
    assert joined["kind"] == "member_joined"
    assert joined["target_name"] == "newbie"
    assert joined["target_user_id"] == 2

    r = fenv.client.post("/users/leave", headers=fenv.h("newbie"))
    assert r.status_code == 200, r.text
    assert _kinds(fenv, "bob", 2) == ["member_left", "member_joined"]

    r = fenv.client.post("/users/12/kick", headers=fenv.h("oscar"))
    assert r.status_code == 200, r.text
    kicked = _feed(fenv)[0]
    assert kicked["kind"] == "member_kicked"
    assert (kicked["actor_name"], kicked["target_name"]) == ("oscar", "rory")


def test_a_member_moving_to_another_faction_leaves_the_first(fenv):
    r = fenv.client.patch(
        "/users/update/12", json={"faction_id": 2}, headers=fenv.h("rory")
    )
    assert r.status_code == 200, r.text
    assert _kinds(fenv) == ["member_left"]
    assert _kinds(fenv, "bob", 2) == ["member_joined"]


def test_an_accepted_request_names_who_accepted_it(fenv):
    s = fenv.Session()
    s.get(Faction, 1).requires_approval = True
    s.commit()
    s.close()
    r = fenv.client.post(
        "/join_requests", json={"faction_id": 1}, headers=fenv.h("newbie")
    )
    request_id = r.json()["request_id"]
    r = fenv.client.post(f"/join_requests/{request_id}/accept", headers=fenv.h("oscar"))
    assert r.status_code == 200, r.text
    joined = _feed(fenv, "rory")[0]
    assert joined["kind"] == "member_joined"
    assert (joined["actor_name"], joined["target_name"]) == ("oscar", "newbie")


def test_roles_and_role_changes(fenv):
    r = fenv.client.post(
        "/roles/faction/1/create",
        json={"name": "Garde", "faction_id": 1},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 201, r.text
    role_id = r.json()["role_id"]
    r = fenv.client.put(
        f"/roles/update/{role_id}",
        json={"name": "Garde royal"},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 200, r.text
    # nothing changed: nothing recorded
    r = fenv.client.put(
        f"/roles/update/{role_id}",
        json={"name": "Garde royal"},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 200, r.text
    r = fenv.client.patch(
        "/users/update/12", json={"role_id": role_id}, headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text

    events = _feed(fenv, "rory")
    assert [e["kind"] for e in events] == [
        "member_role_changed",
        "role_updated",
        "role_created",
    ]
    assert events[0]["target_name"] == "rory"
    assert events[0]["detail"] == "Garde royal"
    assert (events[1]["target_name"], events[1]["detail"]) == ("Garde royal", "Garde")


def test_a_role_still_in_use_is_not_deleted_nor_recorded(fenv):
    r = fenv.client.delete("/roles/delete/30", headers=fenv.h("alice"))
    assert r.status_code == 409
    assert _kinds(fenv) == []
    r = fenv.client.patch(
        "/users/update/10", json={"role_id": 32}, headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text
    r = fenv.client.delete("/roles/delete/30", headers=fenv.h("alice"))
    assert r.status_code == 204
    assert _kinds(fenv)[0] == "role_deleted"


def test_settings_of_the_faction(fenv):
    r = fenv.client.put(
        "/factions/update/1",
        json={"name": "Alpha Prime", "description": "Nous", "requires_approval": True},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 202, r.text
    r = fenv.client.put(
        "/factions/update/1", json={"is_approved": False}, headers=fenv.h("root")
    )
    assert r.status_code == 202, r.text

    events = _feed(fenv)
    assert [e["kind"] for e in events] == [
        "faction_unapproved",
        "faction_admission_changed",
        "faction_description_changed",
        "faction_renamed",
    ]
    # the staff stays anonymous in the feed
    assert events[0]["actor_name"] is None
    assert events[1]["detail"] == "on_request"
    assert (events[3]["target_name"], events[3]["detail"]) == ("Alpha Prime", "Alpha")


def test_creating_a_faction_starts_its_feed(fenv):
    r = fenv.client.post(
        "/factions/create", json={"name": "Gamma"}, headers=fenv.h("newbie")
    )
    assert r.status_code == 201, r.text
    faction_id = r.json()["faction_id"]
    events = _feed(fenv, "newbie", faction_id)
    assert [(e["kind"], e["actor_name"]) for e in events] == [
        ("faction_created", "newbie")
    ]


def test_leadership_transfer(fenv):
    s = fenv.Session()
    s.add(Role(role_id=33, name="Chef Adjoint", faction_id=1))
    s.commit()
    s.close()
    r = fenv.client.post(
        "/factions/transfer/1", json={"user_id": 12}, headers=fenv.h("alice")
    )
    assert r.status_code == 200, r.text
    event = _feed(fenv, "rory")[0]
    assert event["kind"] == "leadership_transferred"
    assert (event["actor_name"], event["target_name"]) == ("alice", "rory")


def test_offers_of_the_faction(fenv):
    offer_id = _offer(fenv)
    r = fenv.client.put(
        f"/offers/update/{offer_id}", json={"quantity": 5}, headers=fenv.h("alice")
    )
    assert r.status_code == 202, r.text
    r = fenv.client.post(
        f"/offers/accept/{offer_id}",
        json={"buyer_faction_id": 2, "quantity": 2},
        headers=fenv.h("bob"),
    )
    assert r.status_code == 202, r.text

    events = _feed(fenv)
    assert [e["kind"] for e in events] == [
        "offer_sold",
        "offer_updated",
        "offer_created",
    ]
    assert events[0]["actor_name"] == "bob"
    assert events[0]["target_name"] == "épée"
    assert events[0]["detail"] == "2 × 2.0 Diamant"
    bought = _feed(fenv, "bob", 2)
    assert [(e["kind"], e["target_name"]) for e in bought] == [("offer_bought", "épée")]

    r = fenv.client.delete(f"/offers/delete/{offer_id}", headers=fenv.h("alice"))
    assert r.status_code == 204
    assert _kinds(fenv)[0] == "offer_cancelled"


def test_a_personal_offer_is_in_no_feed(fenv):
    r = fenv.client.post(
        "/offers/create",
        json={
            "offer_type": "SELL",
            "item_description": "pain",
            "currency_name": "Diamant",
            "price_per_unit": 1,
            "quantity": 1,
            "user_id": 12,
        },
        headers=fenv.h("rory"),
    )
    assert r.status_code == 201, r.text
    assert _kinds(fenv) == []


def test_an_admin_cancelling_an_offer_stays_anonymous(fenv):
    offer_id = _offer(fenv)
    r = fenv.client.post(
        f"/admin/offers/{offer_id}/cancel",
        json={"reason": "prix abusif"},
        headers=fenv.h("root"),
    )
    assert r.status_code == 200, r.text
    event = _feed(fenv)[0]
    assert event["kind"] == "offer_cancelled_by_admin"
    assert event["actor_name"] is None
    assert event["detail"] == "prix abusif"


def test_documents(fenv):
    r = fenv.client.post(
        "/documents/create",
        json={"title": "Règlement", "content": "Soyez sages."},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 201, r.text
    r = fenv.client.put(
        "/documents/faction/1/reglement",
        json={"title": "Règlement intérieur", "content": "Soyez sages."},
        headers=fenv.h("alice"),
    )
    assert r.status_code == 200, r.text
    r = fenv.client.delete(
        "/documents/faction/1/reglement_interieur", headers=fenv.h("alice")
    )
    assert r.status_code == 204, r.text

    events = _feed(fenv)
    assert [(e["kind"], e["target_name"]) for e in events] == [
        ("document_deleted", "Règlement intérieur"),
        ("document_updated", "Règlement intérieur"),
        ("document_created", "Règlement"),
    ]


def test_sans_faction_has_no_feed(fenv):
    r = fenv.client.post("/users/leave", headers=fenv.h("rory"))
    assert r.status_code == 200
    # rory is now in "Sans Faction": nothing was written there
    assert _feed(fenv, "rory", 3) == []


def test_the_feed_is_paged_newest_first(fenv):
    for i in range(5):
        _offer(fenv, item_description=f"objet {i}")
    first = _feed(fenv, limit=2)
    assert [e["target_name"] for e in first] == ["objet 4", "objet 3"]
    rest = _feed(fenv, limit=10, before=first[-1]["event_id"])
    assert [e["target_name"] for e in rest] == ["objet 2", "objet 1", "objet 0"]
    r = fenv.client.get(
        "/factions/1/activity", params={"limit": 101}, headers=fenv.h("alice")
    )
    assert r.status_code == 422
