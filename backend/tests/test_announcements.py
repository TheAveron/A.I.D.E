"""Server and faction announcements."""

from datetime import timedelta

import pytest
from conftest import PW_HASH

from app.api import admin, announcements, notifications, preferences
from app.crud.faction_role import create_default_faction_roles
from app.database import (Announcement, AuditLog, Faction, Notification, Role,
                          User)
from app.database.clock import utcnow


@pytest.fixture
def aenv(env):
    """alice is the Chef of Alpha; dora has a role with manage_announcements;
    bob is a plain Alpha member; carl is in Beta (Chef); root is an admin."""
    for module in (announcements, admin, preferences, notifications):
        env.client.app.include_router(module.router)
    s = env.Session()
    s.add(Faction(faction_id=2, name="Beta", is_approved=True))
    s.commit()
    s.add_all(
        [
            Role(role_id=30, name="Membre", faction_id=1),
            Role(role_id=31, name="Heraut", faction_id=1, manage_announcements=True),
            Role(role_id=32, name="Chef", faction_id=2),
        ]
    )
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
            User(
                user_id=4,
                username="dora",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=31,
            ),
            User(
                user_id=5,
                username="carl",
                hashed_password=PW_HASH,
                faction_id=2,
                role_id=32,
            ),
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
        ]
    )
    s.commit()
    s.close()
    return env


def _post(env, who="alice", **extra):
    body = {"title": "Réunion", "content": "Samedi **20h**", "faction_id": 1}
    body.update(extra)
    return env.client.post("/announcements", json=body, headers=env.h(who))


def _audit(env):
    s = env.Session()
    try:
        return [(a.actor_name, a.action, a.detail) for a in s.query(AuditLog)]
    finally:
        s.close()


def _notified(env, kind):
    s = env.Session()
    try:
        return sorted(n.user_id for n in s.query(Notification).filter_by(kind=kind))
    finally:
        s.close()


# --- who may write ---------------------------------------------------------


def test_the_leader_and_a_manage_announcements_member_write_for_their_faction(aenv):
    for who in ("alice", "dora"):
        r = _post(aenv, who)
        assert r.status_code == 201, r.text
        assert r.json()["faction_id"] == 1
        assert r.json()["author_name"] == who


def test_a_plain_member_or_another_faction_cannot_write(aenv):
    r = _post(aenv, "bob")
    assert r.status_code == 403
    r = _post(aenv, "carl")
    assert r.status_code == 403
    r = _post(aenv, "newbie")
    assert r.status_code == 403


def test_the_leader_role_works_without_the_permission_flag(aenv):
    # carl's "Chef" role has no manage_announcements, yet leads Beta
    r = _post(aenv, "carl", faction_id=2)
    assert r.status_code == 201


def test_only_admins_write_server_announcements(aenv):
    r = _post(aenv, "alice", faction_id=None)
    assert r.status_code == 403
    r = _post(aenv, "dora", faction_id=None)
    assert r.status_code == 403
    r = _post(aenv, "root", faction_id=None)
    assert r.status_code == 201
    assert r.json()["faction_id"] is None


def test_an_unknown_faction_is_a_404_and_anonymous_is_refused(aenv):
    r = _post(aenv, "root", faction_id=999)
    assert r.status_code == 404
    r = aenv.client.post("/announcements", json={"title": "a", "content": "b"})
    assert r.status_code in (401, 403)


def test_input_is_validated(aenv):
    r = _post(aenv, title="  ")
    assert r.status_code == 422
    r = _post(aenv, content="")
    assert r.status_code == 422
    r = _post(aenv, title="x" * 121)
    assert r.status_code == 422
    r = _post(aenv, content="x" * 5001)
    assert r.status_code == 422
    past = (utcnow() - timedelta(hours=1)).isoformat()
    r = _post(aenv, ends_at=past)
    assert r.status_code == 422


# --- reading ---------------------------------------------------------------


def test_server_announcements_are_public_pinned_first_and_expiry_hides_them(aenv):
    _post(aenv, "root", faction_id=None, title="Ancienne")
    _post(aenv, "root", faction_id=None, title="Épinglée", pinned=True)
    _post(aenv, "root", faction_id=None, title="Récente")
    s = aenv.Session()
    s.add(
        Announcement(
            title="Périmée",
            content="x",
            ends_at=utcnow() - timedelta(minutes=1),
        )
    )
    s.commit()
    s.close()

    r = aenv.client.get("/announcements")  # no account
    assert r.status_code == 200
    assert [a["title"] for a in r.json()] == ["Épinglée", "Récente", "Ancienne"]

    # the admins managing them see the expired one too
    r = aenv.client.get("/announcements/all")
    assert r.status_code in (401, 403)
    assert (
        aenv.client.get("/announcements/all", headers=aenv.h("alice")).status_code
        == 403
    )
    r = aenv.client.get("/announcements/all", headers=aenv.h("root"))
    assert "Périmée" in [a["title"] for a in r.json()]


def test_faction_announcements_are_for_its_members_and_admins(aenv):
    _post(aenv, "alice", title="Interne")
    for who in ("alice", "bob", "root"):
        r = aenv.client.get("/announcements/faction/1", headers=aenv.h(who))
        assert r.status_code == 200, who
        assert [a["title"] for a in r.json()] == ["Interne"]
    # the others only read its public ones (tests/test_follows.py)
    for who in ("carl", "newbie"):
        r = aenv.client.get("/announcements/faction/1", headers=aenv.h(who))
        assert r.status_code == 200, who
        assert r.json() == [], who
    r = aenv.client.get("/announcements/faction/1")
    assert r.status_code in (401, 403)
    # and they don't leak into the server list
    r = aenv.client.get("/announcements")
    assert r.json() == []


def test_expired_faction_announcements_only_for_those_who_write_them(aenv):
    s = aenv.Session()
    s.add(
        Announcement(
            faction_id=1,
            title="Périmée",
            content="x",
            ends_at=utcnow() - timedelta(minutes=1),
        )
    )
    s.commit()
    s.close()
    url = "/announcements/faction/1"
    r = aenv.client.get(url, headers=aenv.h("bob"))
    assert r.json() == []
    r = aenv.client.get(url + "?include_expired=true", headers=aenv.h("bob"))
    assert r.status_code == 403
    r = aenv.client.get(url + "?include_expired=true", headers=aenv.h("dora"))
    assert [a["title"] for a in r.json()] == ["Périmée"]


# --- editing and deleting --------------------------------------------------


def test_update_and_delete_follow_the_same_rights(aenv):
    aid = _post(aenv, "alice").json()["announcement_id"]
    put = lambda who, **b: aenv.client.put(  # noqa: E731
        f"/announcements/{aid}", json=b, headers=aenv.h(who)
    )
    r = put("bob", title="Hack")
    assert r.status_code == 403
    r = put("carl", title="Hack")
    assert r.status_code == 403

    r = put("dora", title="Nouveau titre", pinned=True, ends_at=None)
    assert r.status_code == 200
    assert r.json()["title"] == "Nouveau titre"
    assert r.json()["pinned"] is True
    r = put("alice", title=None)
    assert r.status_code == 422

    delete = lambda who: aenv.client.delete(  # noqa: E731
        f"/announcements/{aid}", headers=aenv.h(who)
    )
    r = delete("bob")
    assert r.status_code == 403
    r = delete("dora")
    assert r.status_code == 204
    r = delete("dora")
    assert r.status_code == 404
    assert _audit(aenv) == []  # members acting on their own faction: no trail


def test_a_server_announcement_cannot_be_changed_by_a_faction_leader(aenv):
    aid = _post(aenv, "root", faction_id=None).json()["announcement_id"]
    r = aenv.client.put(
        f"/announcements/{aid}", json={"title": "x"}, headers=aenv.h("alice")
    )
    assert r.status_code == 403
    r = aenv.client.delete(f"/announcements/{aid}", headers=aenv.h("alice"))
    assert r.status_code == 403
    r = aenv.client.delete(f"/announcements/{aid}", headers=aenv.h("root"))
    assert r.status_code == 204
    assert _audit(aenv) == []  # server announcements are the admins' own


# --- audit -----------------------------------------------------------------


def test_an_admin_acting_on_a_faction_announcement_is_audited(aenv):
    r = _post(aenv, "root", title="Du staff")
    assert r.status_code == 201
    aid = r.json()["announcement_id"]
    r = aenv.client.put(
        f"/announcements/{aid}", json={"pinned": True}, headers=aenv.h("root")
    )
    assert r.status_code == 200
    r = aenv.client.delete(f"/announcements/{aid}", headers=aenv.h("root"))
    assert r.status_code == 204
    assert [(a, b) for a, b, _ in _audit(aenv)] == [
        ("root", "announcement_changed"),
        ("root", "announcement_changed"),
        ("root", "announcement_deleted"),
    ]


def test_an_admin_who_leads_the_faction_is_not_audited(aenv):
    s = aenv.Session()
    s.get(User, 40).faction_id = 1
    s.get(User, 40).role_id = 31
    s.commit()
    s.close()
    r = _post(aenv, "root")
    assert r.status_code == 201
    assert _audit(aenv) == []


# --- notifications ---------------------------------------------------------


def test_a_faction_announcement_notifies_its_members_but_not_its_author(aenv):
    _post(aenv, "alice")
    # alice (1) wrote it; bob (3), dora (4) are told; Beta and newbie are not
    assert _notified(aenv, "faction_announcement") == [3, 4]
    s = aenv.Session()
    n = s.query(Notification).filter_by(user_id=3).one()
    assert n.link == "/faction/1"
    assert "Alpha" in n.message and "Réunion" in n.message
    s.close()


def test_faction_announcement_notifications_can_be_switched_off(aenv):
    r = aenv.client.put(
        "/notifications/settings/faction_announcement",
        json={"site": False},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 200, r.text
    _post(aenv, "alice")
    assert _notified(aenv, "faction_announcement") == [4]


def test_a_server_announcement_notifies_everybody_but_its_author(aenv):
    _post(aenv, "root", faction_id=None)
    assert _notified(aenv, "server_announcement") == [1, 2, 3, 4, 5]


def test_editing_does_not_notify_again(aenv):
    aid = _post(aenv, "alice").json()["announcement_id"]
    before = _notified(aenv, "faction_announcement")
    aenv.client.put(
        f"/announcements/{aid}", json={"title": "Autre"}, headers=aenv.h("alice")
    )
    assert _notified(aenv, "faction_announcement") == before


# --- roles -----------------------------------------------------------------


def test_default_roles_and_the_role_api_know_the_permission(aenv):
    s = aenv.Session()
    s.add(Faction(faction_id=7, name="Gamma", is_approved=True))
    s.add(User(user_id=70, username="gus", hashed_password=PW_HASH))
    s.commit()
    create_default_faction_roles(s, 7, 70)
    granted = {
        r.name: r.manage_announcements for r in s.query(Role).filter_by(faction_id=7)
    }
    s.close()
    assert granted == {
        "Chef": True,
        "Chef Adjoint": True,
        "Trésorier": False,
        "Marchand": False,
        "Membre": False,
    }
    r = aenv.client.get("/roles/faction/1", headers=aenv.h("alice"))
    assert all("manage_announcements" in role for role in r.json())


def test_a_role_cannot_hand_out_manage_announcements_it_lacks(aenv):
    # alice's Chef role in this fixture does not hold the flag: she can't grant it
    r = aenv.client.put(
        "/roles/update/30",
        json={"manage_announcements": True},
        headers=aenv.h("alice"),
    )
    assert r.status_code == 403
