"""Following a line, a station or a faction, and the notifications it brings."""

from datetime import timedelta

import pytest

from app.api import events, follows, line_notices, notifications
from app.database import (DiscordAccount, DiscordOutbox, Faction, Follow,
                          Notification)
from app.database.clock import utcnow


def _iso(delta):
    return (utcnow() + delta).isoformat() + "Z"


@pytest.fixture
def fenv(tenv):
    """tenv + follows, notices, notifications and events; line A (Alpha)
    stops at Nord and Sud, line B at Sud only; faction 5 Beta."""
    for module in (follows, line_notices, notifications, events):
        tenv.client.app.include_router(module.router)
    s = tenv.Session()
    s.add(Faction(faction_id=5, name="Beta", is_approved=True))
    s.commit()
    s.close()
    ids = {}
    for name in ("Nord", "Sud"):
        r = tenv.client.post(
            "/stations", json={"name": name, "x": 1, "z": 1}, headers=tenv.h("rails")
        )
        assert r.status_code == 201, r.text
        ids[name] = r.json()["station_id"]
    for code, stops, faction in (("A", ["Nord", "Sud"], 1), ("B", ["Sud"], None)):
        r = tenv.line(code, owner_faction_id=faction)
        assert r.status_code == 201, r.text
        r = tenv.client.put(
            f"/lines/{code}/stops",
            json={"station_ids": [ids[n] for n in stops]},
            headers=tenv.h("rails"),
        )
        assert r.status_code == 200, r.text
    tenv.stations = ids

    def follow(target, key, who="newbie"):
        return tenv.client.put(f"/follows/{target}/{key}", headers=tenv.h(who))

    def notice(code="A", who="mina", **kw):
        body = {"status": "WORKS", "message": "Voie fermée"}
        body.update(kw)
        return tenv.client.post(
            f"/lines/{code}/notices", json=body, headers=tenv.h(who)
        )

    tenv.follow = follow
    tenv.notice = notice
    return tenv


def _notified(env, kind):
    s = env.Session()
    rows = s.query(Notification).filter_by(kind=kind).all()
    out = sorted((n.user_id, n.message, n.link) for n in rows)
    s.close()
    return out


def test_follow_list_and_unfollow(fenv):
    nord = fenv.stations["Nord"]
    assert fenv.client.put("/follows/line/A").status_code == 401
    assert fenv.follow("line", "a").status_code == 200  # code in any case
    assert fenv.follow("line", "A").status_code == 200  # twice: no change
    assert fenv.follow("station", nord).status_code == 200
    assert fenv.follow("faction", 5).status_code == 200
    r = fenv.client.get("/follows", headers=fenv.h("newbie"))
    assert r.status_code == 200, r.text
    assert [(f["target"], f["key"], f["link"]) for f in r.json()] == [
        ("line", "A", "/line/A"),
        ("station", str(nord), f"/station/{nord}"),
        ("faction", "5", "/faction/5"),
    ]
    r = fenv.client.get("/follows/line/A", headers=fenv.h("newbie"))
    assert r.json() == {"following": True}
    r = fenv.client.get("/follows/line/A", headers=fenv.h("rory"))
    assert r.json() == {"following": False}

    r = fenv.client.delete("/follows/line/A", headers=fenv.h("newbie"))
    assert r.status_code == 204
    r = fenv.client.delete("/follows/line/A", headers=fenv.h("newbie"))
    assert r.status_code == 204
    r = fenv.client.get("/follows", headers=fenv.h("newbie"))
    assert [f["target"] for f in r.json()] == ["station", "faction"]


def test_unknown_targets(fenv):
    assert fenv.follow("line", "Z").status_code == 404
    assert fenv.follow("station", 999).status_code == 404
    assert fenv.follow("station", "abc").status_code == 404
    assert fenv.follow("faction", 999).status_code == 404
    assert fenv.follow("train", 1).status_code == 422


def test_deleted_faction_is_left_out(fenv):
    assert fenv.follow("faction", 5).status_code == 200
    s = fenv.Session()
    s.get(Faction, 5).deleted_at = utcnow()
    s.commit()
    s.close()
    assert fenv.client.get("/follows", headers=fenv.h("newbie")).json() == []
    assert fenv.follow("faction", 5).status_code == 404


def test_deleting_a_line_drops_its_follows(fenv):
    assert fenv.follow("line", "B").status_code == 200
    r = fenv.client.delete("/lines/B", headers=fenv.h("rails"))
    assert r.status_code == 204, r.text
    s = fenv.Session()
    assert s.query(Follow).count() == 0
    s.close()


def test_a_notice_reaches_followers_of_the_line_and_its_stations(fenv):
    assert fenv.follow("line", "A", who="newbie").status_code == 200
    assert fenv.follow("station", fenv.stations["Sud"], who="rory").status_code == 200
    assert fenv.follow("station", fenv.stations["Nord"], who="rory").status_code == 200
    assert fenv.follow("line", "B", who="alice").status_code == 200
    # the author is not told of their own notice
    assert fenv.follow("line", "A", who="mina").status_code == 200
    r = fenv.notice()
    assert r.status_code == 201, r.text
    message = "Travaux sur la ligne A : Voie fermée"
    assert _notified(fenv, "followed_line") == [
        (2, message, "/line/A"),
        (44, message, "/line/A"),
    ]


def test_closing_a_notice_tells_the_return_to_normal(fenv):
    assert fenv.follow("line", "A").status_code == 200
    first = fenv.notice(status="DISRUPTED").json()
    second = fenv.notice(status="CLOSED").json()
    r = fenv.client.post(
        f"/lines/A/notices/{first['notice_id']}/close", headers=fenv.h("mina")
    )
    assert r.status_code == 200, r.text
    r = fenv.client.post(
        f"/lines/A/notices/{second['notice_id']}/close", headers=fenv.h("mina")
    )
    assert r.status_code == 200, r.text
    messages = [m for (_, m, _) in _notified(fenv, "followed_line")]
    assert sorted(messages) == sorted(
        [
            "Perturbation sur la ligne A : Voie fermée",
            "Fermeture sur la ligne A : Voie fermée",
            "Ligne A : fin de l'avis « Perturbation », d'autres avis restent "
            "en cours",
            "Ligne A : fin de l'avis « Fermeture », retour à la normale",
        ]
    )


def test_an_upcoming_notice_says_so(fenv):
    assert fenv.follow("line", "A").status_code == 200
    r = fenv.notice(starts_at=_iso(timedelta(days=1)))
    assert r.status_code == 201, r.text
    ((_, message, _),) = _notified(fenv, "followed_line")
    assert message == "Travaux à venir sur la ligne A : Voie fermée"


def test_discord_messages_are_off_by_default(fenv):
    s = fenv.Session()
    s.add(DiscordAccount(user_id=2, discord_id="222", discord_username="n"))
    s.commit()
    s.close()
    assert fenv.follow("line", "A").status_code == 200
    assert fenv.notice().status_code == 201

    def direct_messages():
        s = fenv.Session()
        n = s.query(DiscordOutbox).filter_by(channel_id="222").count()
        s.close()
        return n

    assert direct_messages() == 0
    r = fenv.client.put(
        "/notifications/settings/followed_line",
        json={"discord": True},
        headers=fenv.h("newbie"),
    )
    assert r.status_code == 200, r.text
    assert fenv.notice().status_code == 201
    assert direct_messages() == 1


def test_a_faction_event_reaches_its_followers_but_not_twice_its_members(fenv):
    assert fenv.follow("faction", 1, who="newbie").status_code == 200
    # a member already gets the events of their faction
    assert fenv.follow("faction", 1, who="rory").status_code == 200
    r = fenv.client.post(
        "/events",
        json={
            "title": "Course",
            "starts_at": _iso(timedelta(days=2)),
            "ends_at": _iso(timedelta(days=2, hours=2)),
            "faction_id": 1,
        },
        headers=fenv.h("alice"),
    )
    assert r.status_code == 201, r.text
    eid = r.json()["event_id"]
    assert _notified(fenv, "followed_faction") == [
        (2, "Alpha organise « Course »", f"/evenements#evenement-{eid}")
    ]
    s = fenv.Session()
    assert s.query(Notification).filter_by(user_id=44, kind="event").count() == 1
    s.close()
