"""Offer alerts: who is told about a new offer, and who never is."""

from datetime import timedelta

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app.api import notifications, offer, offer_watches, preferences
from app.database import Currency, Notification, OfferWatch, User
from app.database.clock import utcnow


@pytest.fixture
def wenv(env):  # noqa: F811
    """alice (Alpha) publishes; newbie (Sans Faction) and wally watch."""
    for module in (offer, offer_watches, notifications, preferences):
        env.client.app.include_router(module.router)
    s = env.Session()
    s.add(Currency(currency_id=2, name="Fer", total_in_circulation=0))
    s.add(User(user_id=7, username="wally", hashed_password=PW_HASH))
    s.commit()
    s.close()
    return env


def watch(env, who, keyword="laser", **extra):
    return env.client.post(
        "/offer_watches", json={"keyword": keyword, **extra}, headers=env.h(who)
    )


def publish(env, item="Laser Gun", who="alice", **over):
    body = {
        "offer_type": "SELL",
        "item_description": item,
        "currency_name": "Diamant",
        "price_per_unit": 5,
        "quantity": 3,
        "faction_id": 1,
        **over,
    }
    r = env.client.post("/offers/create", json=body, headers=env.h(who))
    assert r.status_code == 201, r.text
    return r.json()


def alerts(env, who):
    r = env.client.get("/notifications", headers=env.h(who))
    return [n for n in r.json() if n["kind"] == "offer_watch"]


def test_a_matching_offer_notifies_ignoring_case_and_accents(wenv):
    assert watch(wenv, "newbie", "  LÀSER ").status_code == 201
    publish(wenv, "laser gun")
    notes = alerts(wenv, "newbie")
    assert len(notes) == 1 and "laser gun" in notes[0]["message"]
    assert notes[0]["link"] == "/offers"


def test_a_non_matching_offer_does_not(wenv):
    watch(wenv, "newbie", "diamond")
    publish(wenv, "Laser Gun")
    assert alerts(wenv, "newbie") == []


def test_type_and_currency_narrow_the_alert(wenv):
    watch(wenv, "newbie", "laser", offer_type="BUY")
    watch(wenv, "wally", "laser", currency_name="Fer")
    publish(wenv, "Laser Gun")  # a SELL, paid in Diamant
    assert alerts(wenv, "newbie") == [] and alerts(wenv, "wally") == []
    publish(wenv, "Laser Gun", offer_type="BUY", currency_name="Fer")
    assert len(alerts(wenv, "newbie")) == 1
    assert len(alerts(wenv, "wally")) == 1


def test_never_for_your_own_offers_or_your_factions(wenv):
    watch(wenv, "alice", "laser")
    publish(wenv, "Laser Gun")
    assert alerts(wenv, "alice") == []
    # a personal offer by the watcher
    r = wenv.client.post(
        "/offers/create",
        json={
            "offer_type": "SELL",
            "item_description": "Laser",
            "currency_name": "Diamant",
            "price_per_unit": 1,
            "quantity": 1,
            "user_id": 1,
        },
        headers=wenv.h("alice"),
    )
    assert r.status_code == 201
    assert alerts(wenv, "alice") == []


def test_a_private_offer_only_reaches_its_addressees(wenv):
    watch(wenv, "newbie", "laser")
    watch(wenv, "wally", "laser")
    publish(wenv, "Laser Gun", allowed_user_ids=[7])
    assert len(alerts(wenv, "wally")) == 1
    assert alerts(wenv, "newbie") == []
    # a private offer for a faction reaches its members
    publish(wenv, "Laser Rifle", allowed_faction_ids=[3])
    assert len(alerts(wenv, "newbie")) == 1


def test_at_most_one_notification_per_alert_and_hour(wenv):
    watch(wenv, "newbie", "laser")
    publish(wenv, "Laser A")
    publish(wenv, "Laser B")
    assert len(alerts(wenv, "newbie")) == 1
    s = wenv.Session()
    for w in s.query(OfferWatch):
        w.last_notified_at = utcnow() - timedelta(hours=2)
    s.commit()
    s.close()
    publish(wenv, "Laser C")
    assert len(alerts(wenv, "newbie")) == 2


def test_two_alerts_of_one_person_notify_once(wenv):
    watch(wenv, "newbie", "laser")
    watch(wenv, "newbie", "gun")
    publish(wenv, "Laser Gun")
    assert len(alerts(wenv, "newbie")) == 1


def test_the_preference_switches_alerts_off(wenv):
    watch(wenv, "newbie", "laser")
    r = wenv.client.put(
        "/preferences", json={"notify_watches": False}, headers=wenv.h("newbie")
    )
    assert r.status_code == 200 and r.json()["notify_watches"] is False
    publish(wenv, "Laser Gun")
    assert alerts(wenv, "newbie") == []
    s = wenv.Session()
    assert s.query(Notification).filter_by(kind="offer_watch").count() == 0
    s.close()


def test_at_most_twenty_alerts_and_no_duplicates(wenv):
    for i in range(20):
        assert watch(wenv, "newbie", f"word{chr(97 + i)}").status_code == 201
    r = watch(wenv, "newbie", "onemore")
    assert r.status_code == 400 and "at most 20" in r.json()["detail"]
    assert watch(wenv, "wally", "laser").status_code == 201
    assert watch(wenv, "wally", "LASER").status_code == 409


def test_bad_alerts_are_refused(wenv):
    assert watch(wenv, "newbie", "   ").status_code == 422
    assert watch(wenv, "newbie", "!!!").status_code == 400
    assert watch(wenv, "newbie", "x", currency_name="Nope").status_code == 400
    assert watch(wenv, "newbie", "x", offer_type="TRADE").status_code == 422
    assert watch(wenv, "newbie", "x" * 101).status_code == 422


def test_alerts_are_private_to_their_owner(wenv):
    wid = watch(wenv, "newbie", "laser").json()["watch_id"]
    assert wenv.client.get("/offer_watches").status_code == 401
    assert wenv.client.get("/offer_watches", headers=wenv.h("wally")).json() == []
    r = wenv.client.delete(f"/offer_watches/{wid}", headers=wenv.h("wally"))
    assert r.status_code == 404
    mine = wenv.client.get("/offer_watches", headers=wenv.h("newbie")).json()
    assert [w["keyword"] for w in mine] == ["laser"]
    r = wenv.client.delete(f"/offer_watches/{wid}", headers=wenv.h("newbie"))
    assert r.status_code == 204
    assert wenv.client.get("/offer_watches", headers=wenv.h("newbie")).json() == []
