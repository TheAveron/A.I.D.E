"""Discord: the discord admins' settings, and what the site queues for the bot."""

from datetime import timedelta

import pytest
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)
from test_line_notices import nenv  # noqa: F401  (pytest fixture)
from test_trains import tenv  # noqa: F401  (pytest fixture, used by nenv)

from app.api import announcements, discord
from app.database import (DiscordBotStatus, DiscordGuildChannel, DiscordOutbox,
                          Faction, User)
from app.database.clock import utcnow

NEWS = "100000000000000001"
RAILS = "100000000000000002"
MARKET = "100000000000000003"
LOCKED = "100000000000000004"


@pytest.fixture
def denv(nenv):  # noqa: F811
    """nenv (lines A and B, notices) + announcements and Discord; "disco" is
    a discord admin, and the bot has seen four channels (it may not post in
    the last one)."""
    for module in (announcements, discord):
        nenv.client.app.include_router(module.router)
    s = nenv.Session()
    s.add(User(user_id=60, username="disco", hashed_password=PW_HASH))
    s.add_all(
        [
            DiscordGuildChannel(channel_id=NEWS, name="annonces", position=0),
            DiscordGuildChannel(
                channel_id=RAILS, name="réseau", category="Jeu", position=1
            ),
            DiscordGuildChannel(
                channel_id=MARKET, name="marché", category="Jeu", position=2
            ),
            DiscordGuildChannel(
                channel_id=LOCKED, name="staff", position=3, can_post=False
            ),
        ]
    )
    s.commit()
    s.close()
    r = nenv.client.put("/global-roles/60/discord_admin", headers=nenv.h("root"))
    assert r.status_code == 200, r.text

    def feed(name, channel_id, enabled=True, who="disco"):
        return nenv.client.put(
            f"/discord/feeds/{name}",
            json={"channel_id": channel_id, "enabled": enabled},
            headers=nenv.h(who),
        )

    nenv.feed = feed
    return nenv


def _outbox(env):
    s = env.Session()
    try:
        return [
            (m.feed, m.channel_id, m.payload)
            for m in s.query(DiscordOutbox).order_by(DiscordOutbox.outbox_id)
        ]
    finally:
        s.close()


def _settings(env, who="disco"):
    r = env.client.get("/discord/settings", headers=env.h(who))
    assert r.status_code == 200, r.text
    return r.json()


def _announce(env, **kw):
    body = {"title": "Mise à jour", "content": "Le serveur redémarre."}
    body.update(kw)
    return env.client.post("/announcements", json=body, headers=env.h("root"))


# Who may see and change the settings


def test_only_discord_admins_reach_the_settings(denv):
    assert denv.client.get("/discord/settings").status_code == 401
    # Being an admin (or a train admin) is not enough
    for who in ("root", "rails", "alice"):
        r = denv.client.get("/discord/settings", headers=denv.h(who))
        assert r.status_code == 403, who
        r = denv.feed("line_notices", RAILS, who=who)
        assert r.status_code == 403, who
    settings = _settings(denv)
    assert [f["feed"] for f in settings["feeds"]] == [
        "server_announcements",
        "line_notices",
        "public_offers",
        "schematics",
        "network_board",
        "events",
        "site_status",
    ]
    assert all(not f["enabled"] and f["channel_id"] is None for f in settings["feeds"])
    # Channels without a category first, then by position
    assert [c["name"] for c in settings["channels"]] == [
        "annonces",
        "staff",
        "réseau",
        "marché",
    ]
    assert settings["bot"] == {
        "running": False,
        "guild_name": None,
        "last_seen_at": None,
        "key_created_at": None,
    }
    assert (settings["pending"], settings["failed"]) == (0, 0)


def test_choosing_a_channel(denv):
    r = denv.feed("line_notices", RAILS)
    assert r.status_code == 200, r.text
    assert r.json()["channel_name"] == "réseau" and r.json()["enabled"] is True
    assert r.json()["updated_by"] == "disco"
    (feed,) = [f for f in _settings(denv)["feeds"] if f["feed"] == "line_notices"]
    assert feed["channel_id"] == RAILS and feed["enabled"] is True

    # Switched off, the channel is kept
    r = denv.feed("line_notices", RAILS, enabled=False)
    assert r.status_code == 200 and r.json()["channel_id"] == RAILS


def test_a_channel_must_be_one_the_bot_can_post_in(denv):
    assert denv.feed("line_notices", "100000000000000999").status_code == 422
    r = denv.feed("line_notices", LOCKED)
    assert r.status_code == 422 and "not allowed" in r.json()["detail"]
    assert denv.feed("line_notices", None).status_code == 422  # on, but where?
    assert denv.feed("line_notices", None, enabled=False).status_code == 200
    # Not a Discord id
    assert denv.feed("line_notices", "#réseau").status_code == 422
    assert denv.feed("line_notices", "12").status_code == 422
    assert denv.feed("nope", RAILS).status_code == 422


def test_changes_go_to_the_trail_that_discord_admins_read(denv):
    assert denv.feed("server_announcements", NEWS).status_code == 200
    r = denv.client.get("/admin/audit", headers=denv.h("disco"))
    assert r.status_code == 200, r.text
    # The role grant (target "user") is not theirs to read
    assert [(e["action"], e["target_name"], e["detail"]) for e in r.json()] == [
        ("discord_feed_changed", "Annonces du serveur", "#annonces, activé")
    ]
    # A train admin does not see it
    r = denv.client.get("/admin/audit", headers=denv.h("rails"))
    assert "discord_feed_changed" not in {e["action"] for e in r.json()}


# What the site queues


def test_a_server_announcement_is_queued_signed(denv):
    assert _announce(denv).status_code == 201  # feed not set up
    assert _outbox(denv) == []
    assert denv.feed("server_announcements", NEWS).status_code == 200
    assert _announce(denv, content="x" * 3000).status_code == 201
    ((feed, channel, payload),) = _outbox(denv)
    assert (feed, channel) == ("server_announcements", NEWS)
    assert payload["type"] == "announcement"
    assert payload["title"] == "Mise à jour"
    assert payload["author"] == {"user_id": 40, "username": "root"}
    assert payload["path"] == "/"
    # Cut, the link leads to the rest
    assert len(payload["text"]) == 1500 and payload["text"].endswith("…")
    assert _settings(denv)["pending"] == 1


def test_switching_a_feed_off_queues_nothing(denv):
    assert denv.feed("server_announcements", NEWS, enabled=False).status_code == 200
    assert _announce(denv).status_code == 201
    assert _outbox(denv) == []


def _faction_announce(env, who="alice"):
    return env.client.post(
        "/announcements",
        json={"title": "Réunion", "content": "Ce soir", "faction_id": 1},
        headers=env.h(who),
    )


def _give_channel(env, channel_id, faction_id=1, who="disco"):
    return env.client.put(
        f"/discord/factions/{faction_id}/channel",
        json={"channel_id": channel_id},
        headers=env.h(who),
    )


def _switch(env, enabled, who="alice", faction_id=1):
    return env.client.put(
        f"/discord/factions/{faction_id}/enabled",
        json={"enabled": enabled},
        headers=env.h(who),
    )


def test_a_faction_announcement_goes_to_the_faction_channel_once_switched_on(denv):
    assert denv.feed("server_announcements", NEWS).status_code == 200
    assert _faction_announce(denv).status_code == 201
    assert _outbox(denv) == []  # no channel: never on the server's one

    r = _give_channel(denv, RAILS)
    assert r.status_code == 200, r.text
    assert r.json()["enabled"] is False  # until the faction says so
    assert _faction_announce(denv).status_code == 201
    assert _outbox(denv) == []

    r = _switch(denv, True)
    assert r.status_code == 200, r.text
    assert r.json()["enabled"] is True and r.json()["channel_name"] == "réseau"
    assert _faction_announce(denv).status_code == 201
    ((feed, channel, payload),) = _outbox(denv)
    assert (feed, channel) == ("faction_announcements", RAILS)
    assert payload["type"] == "faction_announcement"
    assert payload["faction"]["name"] == "Alpha"
    assert payload["author"]["username"] == "alice"
    assert payload["path"] == "/faction/1"

    # Another channel: off again
    r = _give_channel(denv, MARKET)
    assert r.json()["enabled"] is False


def test_who_may_set_up_a_faction_channel(denv):
    # Giving the channel: discord admins only
    for who in ("alice", "root", "rails"):
        assert _give_channel(denv, RAILS, who=who).status_code == 403, who
    assert _give_channel(denv, RAILS).status_code == 200
    # Switching it on: who writes the announcements, an admin, a discord admin
    assert _switch(denv, True, who="newbie").status_code == 403
    assert _switch(denv, True, who="mina").status_code == 403  # no permission
    r = denv.client.get("/discord/factions/1", headers=denv.h("newbie"))
    assert r.status_code == 403
    r = denv.client.get("/discord/factions/1", headers=denv.h("alice"))
    assert r.status_code == 200 and r.json()["channel_name"] == "réseau"
    for who in ("alice", "root", "disco"):
        assert _switch(denv, True, who=who).status_code == 200, who
    # Staff acting for the faction goes to the trail, the faction itself not
    r = denv.client.get("/admin/audit", headers=denv.h("disco"))
    trail = [(e["actor_name"], e["detail"]) for e in r.json()]
    assert trail == [
        ("disco", "Publication activée"),
        ("root", "Publication activée"),
        ("disco", "#réseau"),
    ]
    # Unknown faction, or the faction of those without one
    assert _give_channel(denv, MARKET, faction_id=99).status_code == 404
    assert _give_channel(denv, MARKET, faction_id=3).status_code == 404


def test_a_faction_without_channel_cannot_switch_on_or_test(denv):
    assert _switch(denv, True).status_code == 409
    r = denv.client.post("/discord/factions/1/test", headers=denv.h("alice"))
    assert r.status_code == 409
    assert _give_channel(denv, RAILS).status_code == 200
    r = denv.client.post("/discord/factions/1/test", headers=denv.h("alice"))
    assert r.status_code == 202, r.text
    r = denv.client.post("/discord/factions/1/test", headers=denv.h("alice"))
    assert r.status_code == 409  # one at a time
    ((feed, channel, payload),) = _outbox(denv)
    assert payload["type"] == "test" and channel == RAILS
    # Taking the channel back switches posting off
    assert _switch(denv, True).status_code == 200
    r = _give_channel(denv, None)
    assert r.status_code == 200 and r.json()["enabled"] is False


def test_a_channel_serves_one_faction_or_one_feed(denv):
    s = denv.Session()
    s.add(Faction(faction_id=2, name="Beta", is_approved=True))
    s.commit()
    s.close()
    assert _give_channel(denv, RAILS).status_code == 200
    r = _give_channel(denv, RAILS, faction_id=2)
    assert r.status_code == 409 and "another faction" in r.json()["detail"]
    assert denv.feed("line_notices", RAILS).status_code == 409
    assert denv.feed("line_notices", MARKET).status_code == 200
    assert _give_channel(denv, MARKET, faction_id=2).status_code == 409
    assert _give_channel(denv, LOCKED, faction_id=2).status_code == 422
    # Giving a faction its own channel again is fine
    assert _give_channel(denv, RAILS).status_code == 200
    factions = _settings(denv)["factions"]
    assert [(f["faction_name"], f["channel_name"]) for f in factions] == [
        ("Alpha", "réseau"),
        ("Beta", None),
    ]


def test_line_notices_are_queued_when_published_and_closed(denv):
    assert denv.feed("line_notices", RAILS).status_code == 200
    r = denv.notice()
    assert r.status_code == 201, r.text
    notice_id = r.json()["notice_id"]
    r = denv.client.post(f"/lines/A/notices/{notice_id}/close", headers=denv.h("mina"))
    assert r.status_code == 200, r.text
    opened, closed = _outbox(denv)
    assert opened[1] == RAILS
    assert opened[2]["type"] == "line_notice"
    assert opened[2]["title"] == "Ligne A"
    assert opened[2]["text"] == "Signal failure"
    assert opened[2]["status"] == "DISRUPTED"
    assert opened[2]["path"] == "/line/A"
    assert opened[2]["author"]["username"] == "mina"
    assert closed[2]["type"] == "line_notice_closed"
    assert closed[2]["status"] == "NORMAL"
    assert "Signal failure" in closed[2]["text"]


def test_only_public_offers_are_queued(denv):
    assert denv.feed("public_offers", MARKET).status_code == 200
    offer = {
        "offer_type": "SELL",
        "item_description": "épée",
        "currency_name": "Diamant",
        "price_per_unit": 1.5,
        "quantity": 10,
        "user_id": 1,
    }
    r = denv.client.post("/offers/create", json=offer, headers=denv.h("alice"))
    assert r.status_code == 201, r.text
    r = denv.client.post(
        "/offers/create",
        json={**offer, "allowed_user_ids": [2]},
        headers=denv.h("alice"),
    )
    assert r.status_code == 201, r.text
    ((feed, channel, payload),) = _outbox(denv)
    assert (feed, channel) == ("public_offers", MARKET)
    assert payload["title"] == "Vente : épée"
    assert payload["author"]["username"] == "alice"
    assert payload["fields"] == [
        {"name": "Quantité", "value": "10"},
        {"name": "Prix unitaire", "value": "1.5 Diamant"},
    ]


def test_a_test_message(denv):
    r = denv.client.post("/discord/feeds/line_notices/test", headers=denv.h("disco"))
    assert r.status_code == 409  # no channel yet
    assert denv.feed("line_notices", RAILS, enabled=False).status_code == 200
    # Sent even when the feed is off: that is how one checks it first
    r = denv.client.post("/discord/feeds/line_notices/test", headers=denv.h("disco"))
    assert r.status_code == 202, r.text
    r = denv.client.post("/discord/feeds/line_notices/test", headers=denv.h("disco"))
    assert r.status_code == 409  # one at a time
    ((feed, channel, payload),) = _outbox(denv)
    assert payload["type"] == "test" and channel == RAILS
    r = denv.client.post("/discord/feeds/line_notices/test", headers=denv.h("root"))
    assert r.status_code == 403


def test_a_failed_message_can_be_tried_again(denv):
    s = denv.Session()
    s.add(
        DiscordOutbox(
            outbox_id=7,
            feed="line_notices",
            channel_id=RAILS,
            payload={"title": "Ligne A"},
            status="failed",
            attempts=8,
            last_error="403 Missing Access",
        )
    )
    s.add(
        DiscordOutbox(
            outbox_id=8,
            feed="line_notices",
            channel_id=RAILS,
            payload={"title": "Ligne B"},
            status="sent",
        )
    )
    s.commit()
    s.close()
    settings = _settings(denv)
    assert settings["failed"] == 1
    (failure,) = settings["failures"]
    assert failure["title"] == "Ligne A"
    assert failure["last_error"] == "403 Missing Access"

    r = denv.client.post("/discord/outbox/8/retry", headers=denv.h("disco"))
    assert r.status_code == 404  # not failed
    r = denv.client.post("/discord/outbox/7/retry", headers=denv.h("root"))
    assert r.status_code == 403
    r = denv.client.post("/discord/outbox/7/retry", headers=denv.h("disco"))
    assert r.status_code == 204
    settings = _settings(denv)
    assert (settings["pending"], settings["failed"]) == (1, 0)


def test_the_bot_is_running_while_it_reports(denv):
    s = denv.Session()
    s.add(
        DiscordBotStatus(status_id=1, guild_name="Cube Crusader", last_seen_at=utcnow())
    )
    s.commit()
    bot = _settings(denv)["bot"]
    assert bot["running"] is True and bot["guild_name"] == "Cube Crusader"
    s.get(DiscordBotStatus, 1).last_seen_at = utcnow() - timedelta(minutes=10)
    s.commit()
    s.close()
    assert _settings(denv)["bot"]["running"] is False
