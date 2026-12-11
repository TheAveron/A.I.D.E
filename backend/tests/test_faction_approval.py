"""What the staff's approval of a faction (factions.is_approved) unlocks.

An unapproved faction runs itself (members, roles, documents) but acts on
nothing other players see or use: no currency, no market, no map, no Discord
channel, no trains or lines. Withdrawing the approval freezes it the same
way, without deleting anything: its open offers leave the market and come
back with the approval.
"""

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import (currencies, faction, lines, map_overlay, notifications,
                     offer)
from app.database import (Currency, CurrencyFaction, Faction, Notification,
                          Offer, Role, User)
from app.misc import FACTION_NOT_APPROVED, OfferStatus, OfferType

SQUARE = [[0, 0], [100, 0], [100, 100], [0, 100]]
MAP = "OAOS_zoom"


def _chef(role_id: int, faction_id: int) -> Role:
    return Role(
        role_id=role_id,
        name="Chef",
        faction_id=faction_id,
        accept_offers=True,
        create_offers=True,
        manage_funds=True,
        handle_members=True,
        manage_roles=True,
        manage_trains=True,
        manage_territory=True,
        manage_announcements=True,
    )


@pytest.fixture
def aenv(env):  # noqa: F811
    """Alpha (1, approved, alice) as in test_hardening; Beta (2, never
    approved, bob); root is an admin."""
    for module in (lines, map_overlay, notifications):
        env.client.app.include_router(module.router)
    s = env.Session()
    s.add(Faction(faction_id=2, name="Beta", is_approved=False))
    s.commit()
    s.add(_chef(2, 2))
    s.commit()
    s.add_all(
        [
            User(
                user_id=3,
                username="bob",
                hashed_password=PW_HASH,
                faction_id=2,
                role_id=2,
            ),
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
        ]
    )
    s.add(
        Currency(
            currency_id=2,
            name="Fer",
            total_in_circulation=0,
            links=[CurrencyFaction(faction_id=2, is_issuer=True)],
        )
    )
    s.commit()
    s.close()
    return env


def _faction_offer(env, who="alice", faction_id=1, currency="Diamant"):
    return env.client.post(
        "/offers/create",
        json={
            "offer_type": OfferType.SELL.value,
            "item_description": "Bois",
            "currency_name": currency,
            "price_per_unit": 2.5,
            "quantity": 10,
            "faction_id": faction_id,
        },
        headers=env.h(who),
    )


def _set_approval(env, faction_id, value, note=None, who="root"):
    body = {"is_approved": value}
    if note is not None:
        body["approval_note"] = note
    return env.client.put(
        f"/factions/update/{faction_id}", json=body, headers=env.h(who)
    )


def _notifications(env, user_id):
    s = env.Session()
    try:
        return [
            (n.kind, n.message)
            for n in s.query(Notification).filter(Notification.user_id == user_id)
        ]
    finally:
        s.close()


# ---- what an unapproved faction may not do ----


def test_an_unapproved_faction_creates_no_currency(aenv):
    r = aenv.client.post(
        "/currencies/create",
        json={"name": "Cuivre", "faction_id": 2},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403
    assert r.json()["detail"] == FACTION_NOT_APPROVED


def test_an_unapproved_faction_changes_no_currency(aenv):
    r = aenv.client.put(
        "/currencies/update/2",
        json={"total_in_circulation": 1000},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403


def test_an_unapproved_faction_publishes_no_offer(aenv):
    r = _faction_offer(aenv, "bob", 2, "Fer")
    assert r.status_code == 403


def test_its_members_still_trade_in_their_own_name(aenv):
    r = aenv.client.post(
        "/offers/create",
        json={
            "offer_type": OfferType.BUY.value,
            "item_description": "Pain",
            "currency_name": "Diamant",
            "price_per_unit": 1,
            "quantity": 3,
            "user_id": 3,
        },
        headers=aenv.h("bob"),
    )
    assert r.status_code == 201, r.text


def test_an_unapproved_faction_accepts_no_offer(aenv):
    r = _faction_offer(aenv)
    assert r.status_code == 201
    r = aenv.client.post(
        f"/offers/accept/{r.json()['offer_id']}",
        json={"buyer_faction_id": 2, "quantity": 1},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403


def test_an_unapproved_faction_draws_nothing_on_the_map(aenv):
    r = aenv.client.post(
        "/map/territories",
        json={"map_name": MAP, "faction_id": 2, "name": "Fief", "points": SQUARE},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403
    r = aenv.client.post(
        "/map/markers",
        json={"map_name": MAP, "faction_id": 2, "label": "Camp", "x": 0, "z": 0},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403


def test_an_admin_still_draws_for_it(aenv):
    r = aenv.client.post(
        "/map/territories",
        json={"map_name": MAP, "faction_id": 2, "name": "Fief", "points": SQUARE},
        headers=aenv.h("root"),
    )
    assert r.status_code == 201, r.text


def test_an_unapproved_faction_owns_no_line(aenv):
    r = aenv.client.post(
        "/lines", json={"code": "B", "owner_faction_id": 2}, headers=aenv.h("bob")
    )
    assert r.status_code == 403
    assert r.json()["detail"] == FACTION_NOT_APPROVED
    _set_approval(aenv, 2, True)
    r = aenv.client.post(
        "/lines", json={"code": "B", "owner_faction_id": 2}, headers=aenv.h("bob")
    )
    assert r.status_code == 201, r.text


def test_its_internal_life_goes_on(aenv):
    r = aenv.client.put(
        "/factions/update/2",
        json={"description": "Nous attendons", "requires_approval": True},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 202, r.text


def test_me_says_whether_the_faction_is_approved(aenv):
    r = aenv.client.get("/users/me", headers=aenv.h("bob"))
    assert r.json()["faction_approved"] is False
    r = aenv.client.get("/users/me", headers=aenv.h("alice"))
    assert r.json()["faction_approved"] is True


# ---- creation and approval ----


def test_a_new_faction_waits_and_the_admins_hear_of_it(aenv):
    s = aenv.Session()
    s.add(User(user_id=5, username="carol", hashed_password=PW_HASH, faction_id=3))
    s.commit()
    s.close()
    r = aenv.client.post(
        "/factions/create", json={"name": "Gamma"}, headers=aenv.h("carol")
    )
    assert r.status_code == 201, r.text
    assert r.json()["is_approved"] is False
    assert ("faction_pending", "Nouvelle faction à approuver : Gamma") in (
        _notifications(aenv, 40)
    )
    assert _notifications(aenv, 1) == []  # not an admin
    r = aenv.client.get(
        f"/factions/{r.json()['faction_id']}/approval", headers=aenv.h("carol")
    )
    assert r.json()["state"] == "pending"


def test_only_admins_see_the_staff_notice_in_their_settings(aenv):
    def kinds(who):
        r = aenv.client.get("/notifications/settings", headers=aenv.h(who))
        return {s["kind"] for s in r.json()["settings"]}

    assert "faction_pending" in kinds("root")
    assert "faction_pending" not in kinds("alice")
    r = aenv.client.put(
        "/notifications/settings/faction_pending",
        json={"site": False},
        headers=aenv.h("alice"),
    )
    assert r.status_code == 404


def test_approval_unlocks_the_faction_and_tells_its_leaders(aenv):
    r = _set_approval(aenv, 2, True)
    assert r.status_code == 202, r.text
    assert any(kind == "faction_approval" for kind, _ in _notifications(aenv, 3))
    r = _faction_offer(aenv, "bob", 2, "Fer")
    assert r.status_code == 201, r.text


def test_only_an_admin_writes_the_note(aenv):
    r = aenv.client.put(
        "/factions/update/1",
        json={"approval_note": "Je me suspends moi-même"},
        headers=aenv.h("alice"),
    )
    assert r.status_code == 403


# ---- withdrawing the approval: a reversible freeze ----


def _market_ids(env, who=None):
    headers = env.h(who) if who else {}
    r = env.client.get("/offers/list?status=OPEN", headers=headers)
    assert r.status_code == 200
    return {o["offer_id"] for o in r.json()}


def test_a_withdrawn_approval_freezes_the_faction_without_deleting(aenv):
    offer_id = _faction_offer(aenv).json()["offer_id"]
    assert offer_id in _market_ids(aenv)

    r = _set_approval(aenv, 1, False, "  Arnaque signalée  ")
    assert r.status_code == 202, r.text

    # Off the market, except for its own members
    assert offer_id not in _market_ids(aenv)
    assert offer_id not in _market_ids(aenv, "bob")
    assert offer_id in _market_ids(aenv, "alice")
    # Nobody may accept it, the offer is not cancelled
    r = aenv.client.post(
        f"/offers/accept/{offer_id}",
        json={"buyer_user_id": 3, "quantity": 1},
        headers=aenv.h("bob"),
    )
    assert r.status_code == 403
    s = aenv.Session()
    assert s.get(Offer, offer_id).status == OfferStatus.OPEN
    s.close()
    # The faction may withdraw it, not change it
    r = aenv.client.put(
        f"/offers/update/{offer_id}",
        json={"price_per_unit": 1},
        headers=aenv.h("alice"),
    )
    assert r.status_code == 403
    # Its members read why
    r = aenv.client.get("/factions/1/approval", headers=aenv.h("alice"))
    assert r.json()["state"] == "suspended"
    assert r.json()["note"] == "Arnaque signalée"
    assert (
        "faction_approval",
        "L'équipe a retiré l'approbation de Alpha : Arnaque signalée",
    ) in _notifications(aenv, 1)
    # ... other players don't
    r = aenv.client.get("/factions/1/approval", headers=aenv.h("bob"))
    assert r.status_code == 403

    # Approved again: the offer is back
    r = _set_approval(aenv, 1, True)
    assert r.status_code == 202
    assert offer_id in _market_ids(aenv)
    r = aenv.client.get("/factions/1/approval", headers=aenv.h("alice"))
    assert r.json() == {
        "state": "approved",
        "note": None,
        "since": r.json()["since"],
    }


def test_a_frozen_faction_may_still_cancel_its_offers(aenv):
    offer_id = _faction_offer(aenv).json()["offer_id"]
    _set_approval(aenv, 1, False)
    r = aenv.client.delete(f"/offers/delete/{offer_id}", headers=aenv.h("alice"))
    assert r.status_code == 204
