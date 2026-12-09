"""Server and faction events: rights, checks, notifications, Discord."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import discord
import pytest
from test_announcements import aenv  # noqa: F401  (pytest fixture)
from test_hardening import env  # noqa: F401  (pytest fixture)

from app.api import events
from app.core import settings
from app.crud import discord as crud_discord
from app.crud.discord_bot import event_changes, event_fields
from app.database import (AuditLog, DiscordFeedChannel, DiscordOutbox,
                          Notification, ServerEvent)
from app.database.clock import utcnow
from bot.embeds import GREY, ORANGE, build_embed
from bot.events import EventSync

SITE = "https://aide.example"
EVENTS_CHANNEL = "100000000000000050"


@pytest.fixture
def venv(aenv):  # noqa: F811
    """aenv: alice leads Alpha, dora may write its announcements, bob is a
    plain member, carl leads Beta, root is an admin."""
    aenv.client.app.include_router(events.router)
    return aenv


def _iso(delta):
    return (utcnow() + delta).isoformat() + "Z"


def _post(env, who="alice", **extra):
    body = {
        "title": "Course de wagons",
        "description": "Départ **gare centrale**",
        "starts_at": _iso(timedelta(days=2)),
        "ends_at": _iso(timedelta(days=2, hours=2)),
        "faction_id": 1,
    }
    body.update(extra)
    return env.client.post("/events", json=body, headers=env.h(who))


def _feed(env, enabled=True):
    s = env.Session()
    s.add(DiscordFeedChannel(feed="events", channel_id=EVENTS_CHANNEL, enabled=enabled))
    s.commit()
    s.close()


def _outbox(env):
    s = env.Session()
    try:
        return [
            o.payload for o in s.query(DiscordOutbox).order_by(DiscordOutbox.outbox_id)
        ]
    finally:
        s.close()


# --- who may write ---------------------------------------------------------


def test_the_leader_and_an_announcer_create_for_their_faction(venv):
    for who in ("alice", "dora"):
        r = _post(venv, who)
        assert r.status_code == 201, r.text
        assert r.json()["faction_name"] == "Alpha"
        assert r.json()["can_manage"] is True


def test_a_plain_member_another_faction_or_anonymous_cannot(venv):
    r = _post(venv, "bob")
    assert r.status_code == 403
    r = _post(venv, "carl")
    assert r.status_code == 403
    r = venv.client.post("/events", json={})
    assert r.status_code == 401


def test_only_admins_create_server_events(venv):
    r = _post(venv, "alice", faction_id=None)
    assert r.status_code == 403
    r = _post(venv, "root", faction_id=None)
    assert r.status_code == 201
    assert r.json()["faction_id"] is None


def test_an_unknown_faction_is_a_404(venv):
    r = _post(venv, "root", faction_id=999)
    assert r.status_code == 404


def test_times_and_place_are_checked(venv):
    bad = [
        {"starts_at": _iso(-timedelta(hours=1))},
        {"starts_at": _iso(timedelta(days=400)), "ends_at": _iso(timedelta(days=401))},
        {"ends_at": _iso(timedelta(days=1))},
        {"ends_at": _iso(timedelta(days=40))},
        {"x": 10},
        {"dimension": "moon"},
        {"title": "   "},
    ]
    for extra in bad:
        r = _post(venv, **extra)
        assert r.status_code == 422, extra
    r = _post(venv, place="  Gare  ", x=10, z=-20, dimension="nether")
    assert r.status_code == 201
    assert (r.json()["place"], r.json()["x"], r.json()["z"]) == ("Gare", 10, -20)


def test_everybody_reads_and_only_managers_see_can_manage(venv):
    eid = _post(venv).json()["event_id"]
    listed = venv.client.get("/events").json()
    assert [e["event_id"] for e in listed] == [eid]
    assert listed[0]["can_manage"] is False
    assert listed[0]["author_name"] == "alice"
    mine = venv.client.get(f"/events/{eid}", headers=venv.h("dora")).json()
    assert mine["can_manage"] is True
    other = venv.client.get(f"/events/{eid}", headers=venv.h("carl")).json()
    assert other["can_manage"] is False
    r = venv.client.get("/events/999")
    assert r.status_code == 404


def test_old_events_drop_off_the_list(venv):
    s = venv.Session()
    s.add(
        ServerEvent(
            title="Vieux",
            starts_at=utcnow() - timedelta(days=40),
            ends_at=utcnow() - timedelta(days=39),
        )
    )
    s.add(
        ServerEvent(
            title="Récent",
            starts_at=utcnow() - timedelta(days=3),
            ends_at=utcnow() - timedelta(days=2),
        )
    )
    s.commit()
    s.close()
    titles = [e["title"] for e in venv.client.get("/events").json()]
    assert titles == ["Récent"]


# --- changing and cancelling -----------------------------------------------


def test_update_and_cancel_follow_the_same_rights(venv):
    eid = _post(venv).json()["event_id"]
    r = venv.client.put(
        f"/events/{eid}", json={"title": "Grande course"}, headers=venv.h("bob")
    )
    assert r.status_code == 403
    r = venv.client.put(
        f"/events/{eid}", json={"title": "Grande course"}, headers=venv.h("dora")
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Grande course"
    r = venv.client.put(f"/events/{eid}", json={"title": None}, headers=venv.h("dora"))
    assert r.status_code == 422
    r = venv.client.put(
        f"/events/{eid}",
        json={"ends_at": _iso(timedelta(days=1))},
        headers=venv.h("dora"),
    )
    assert r.status_code == 422
    r = venv.client.delete(f"/events/{eid}", headers=venv.h("carl"))
    assert r.status_code == 403
    r = venv.client.delete(f"/events/{eid}", headers=venv.h("alice"))
    assert r.status_code == 204
    event = venv.client.get(f"/events/{eid}").json()
    assert event["cancelled_at"] is not None
    # A cancelled event stays as it is
    r = venv.client.put(f"/events/{eid}", json={"title": "x"}, headers=venv.h("alice"))
    assert r.status_code == 409


def test_moving_the_start_reminds_again(venv):
    eid = _post(venv).json()["event_id"]
    s = venv.Session()
    s.get(ServerEvent, eid).reminded_at = utcnow()
    s.commit()
    s.close()
    r = venv.client.put(
        f"/events/{eid}",
        json={
            "starts_at": _iso(timedelta(days=3)),
            "ends_at": _iso(timedelta(days=3, hours=1)),
        },
        headers=venv.h("alice"),
    )
    assert r.status_code == 200, r.text
    s = venv.Session()
    assert s.get(ServerEvent, eid).reminded_at is None
    s.close()


def test_a_finished_event_cannot_be_changed(venv):
    s = venv.Session()
    s.add(
        ServerEvent(
            event_id=50,
            faction_id=1,
            title="Fini",
            starts_at=utcnow() - timedelta(days=2),
            ends_at=utcnow() - timedelta(days=1),
        )
    )
    s.commit()
    s.close()
    r = venv.client.put("/events/50", json={"title": "x"}, headers=venv.h("alice"))
    assert r.status_code == 409


def test_an_admin_acting_for_a_faction_is_audited(venv):
    eid = _post(venv, "root").json()["event_id"]
    venv.client.delete(f"/events/{eid}", headers=venv.h("root"))
    _post(venv, "root", faction_id=None)
    s = venv.Session()
    actions = [(a.actor_name, a.action) for a in s.query(AuditLog)]
    s.close()
    assert actions == [("root", "event_changed"), ("root", "event_changed")]


# --- notifications ---------------------------------------------------------


def _notified(env):
    s = env.Session()
    try:
        rows = s.query(Notification).filter_by(kind="event")
        return sorted(n.user_id for n in rows)
    finally:
        s.close()


def test_a_faction_event_notifies_its_members_but_not_its_author(venv):
    eid = _post(venv, "alice").json()["event_id"]
    assert _notified(venv) == [3, 4]
    s = venv.Session()
    n = s.query(Notification).filter_by(user_id=3).one()
    assert n.link == f"/evenements#evenement-{eid}"
    s.close()


def test_a_server_event_notifies_everybody_and_can_be_switched_off(venv):
    r = venv.client.put(
        "/notifications/settings/event", json={"site": False}, headers=venv.h("bob")
    )
    assert r.status_code == 200, r.text
    _post(venv, "root", faction_id=None)
    assert _notified(venv) == [1, 2, 4, 5]


# --- Discord: messages -----------------------------------------------------


def test_nothing_goes_to_discord_without_the_events_channel(venv):
    _post(venv)
    assert _outbox(venv) == []


def test_creating_and_cancelling_post_on_the_events_channel(venv):
    _feed(venv)
    eid = _post(venv, x=10, z=-20, place="Gare").json()["event_id"]
    venv.client.delete(f"/events/{eid}", headers=venv.h("alice"))
    created, cancelled = _outbox(venv)
    assert created["type"] == "event"
    assert created["path"] == f"/evenements#evenement-{eid}"
    assert created["faction"]["name"] == "Alpha"
    assert created["map"] == {"dim": "overworld", "x": 10, "z": -20}
    assert created["fields"] == [{"name": "Lieu", "value": "Gare (Overworld 10 / -20)"}]
    assert cancelled["type"] == "event_cancelled"
    assert cancelled["title"] == "Annulé : Course de wagons"


def test_reminders_go_once_an_hour_before(venv):
    _feed(venv)
    s = venv.Session()
    soon = ServerEvent(
        title="Bientôt",
        starts_at=utcnow() + timedelta(minutes=30),
        ends_at=utcnow() + timedelta(hours=2),
    )
    later = ServerEvent(
        title="Plus tard",
        starts_at=utcnow() + timedelta(hours=3),
        ends_at=utcnow() + timedelta(hours=4),
    )
    gone = ServerEvent(
        title="Annulé",
        starts_at=utcnow() + timedelta(minutes=20),
        ends_at=utcnow() + timedelta(hours=1),
        cancelled_at=utcnow(),
    )
    s.add_all([soon, later, gone])
    s.commit()
    queued = crud_discord.queue_event_reminders(s)
    assert queued == 1
    queued = crud_discord.queue_event_reminders(s)
    assert queued == 0
    s.close()
    (reminder,) = _outbox(venv)
    assert reminder["type"] == "event_reminder"
    assert reminder["title"] == "Bientôt : Bientôt"


def test_the_embed_has_its_colour_and_a_map_link():
    payload = {
        "type": "event_reminder",
        "title": "Bientôt : Course",
        "path": "/evenements#evenement-1",
        "starts_at": "2026-12-12T20:00:00Z",
        "map": {"dim": "nether", "x": 10, "z": -20},
    }
    embed = build_embed(payload, SITE)
    assert embed.color.value == ORANGE
    fields = {f.name: f.value for f in embed.fields}
    assert "Début" in fields
    assert f"{SITE}/actual?dim=nether&x=10&z=-20" in fields["Carte"]
    cancelled = build_embed({**payload, "type": "event_cancelled"}, SITE)
    assert cancelled.color.value == GREY


# --- Discord: native events ------------------------------------------------


def _not_found():
    return discord.NotFound(SimpleNamespace(status=404, reason="x"), "gone")


def _forbidden():
    return discord.Forbidden(SimpleNamespace(status=403, reason="x"), "no")


class FakeScheduled:
    def __init__(self, guild, event_id):
        self.guild, self.id = guild, event_id

    async def edit(self, **kw):
        self.guild.edits.append((self.id, kw))

    async def delete(self):
        self.guild.events.pop(self.id, None)
        self.guild.deleted.append(self.id)


class FakeGuild:
    def __init__(self, forbidden=False):
        self.events, self.edits, self.deleted = {}, [], []
        self.forbidden = forbidden
        self.next_id = 900000000000000000

    async def create_scheduled_event(self, **kw):
        if self.forbidden:
            raise _forbidden()
        self.next_id += 1
        self.events[self.next_id] = kw
        return SimpleNamespace(id=self.next_id)

    async def fetch_scheduled_event(self, event_id):
        if event_id not in self.events:
            raise _not_found()
        return FakeScheduled(self, event_id)


def _sync(bot_api, guild, monkeypatch):
    # The site writes its own address in the Discord events
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    return EventSync(bot_api, lambda: guild), bot_api.make_session


def _stored(make_session, eid):
    with make_session() as db:
        event = db.get(ServerEvent, eid)
        return event.discord_event_id, event.discord_hash


def test_discord_events_follow_the_site(venv, bot_api, monkeypatch):
    guild = FakeGuild()
    sync, make_session = _sync(bot_api, guild, monkeypatch)
    eid = _post(venv, place="Gare", x=1, z=2).json()["event_id"]
    # Without the events channel, the bot leaves Discord's events alone
    done = asyncio.run(sync.refresh())
    assert done["created"] == 0
    _feed(venv)
    done = asyncio.run(sync.refresh())
    assert done["created"] == 1
    ((discord_id, created),) = guild.events.items()
    assert created["name"] == "Course de wagons"
    assert created["entity_type"] == discord.EntityType.external
    assert created["privacy_level"] == discord.PrivacyLevel.guild_only
    assert "Organisé par Alpha" in created["description"]
    assert created["description"].endswith(f"{SITE}/evenements#evenement-{eid}")
    assert created["location"] == "Gare (Overworld 1 / 2)"
    assert _stored(make_session, eid)[0] == str(discord_id)

    # Nothing changed: nothing sent
    done = asyncio.run(sync.refresh())
    assert done == {
        "reminded": 0,
        "created": 0,
        "edited": 0,
        "deleted": 0,
        "failed": 0,
    }
    venv.client.put(
        f"/events/{eid}", json={"title": "Grande course"}, headers=venv.h("alice")
    )
    done = asyncio.run(sync.refresh())
    assert done["edited"] == 1
    assert guild.edits[-1][1]["name"] == "Grande course"

    # Deleted by hand on Discord: made again at the next change
    guild.events.clear()
    venv.client.put(f"/events/{eid}", json={"place": "Port"}, headers=venv.h("alice"))
    done = asyncio.run(sync.refresh())
    assert done["created"] == 1

    venv.client.delete(f"/events/{eid}", headers=venv.h("alice"))
    done = asyncio.run(sync.refresh())
    assert done["deleted"] == 1
    assert guild.events == {}
    assert _stored(make_session, eid)[0] is None
    done = asyncio.run(sync.refresh())
    assert done["deleted"] == 0


def test_without_manage_events_the_bot_stops_and_warns_once(
    venv, bot_api, monkeypatch, caplog
):
    _feed(venv)
    _post(venv)
    _post(venv, title="Autre")
    sync, make_session = _sync(bot_api, FakeGuild(forbidden=True), monkeypatch)
    with caplog.at_level("WARNING", logger="aide.bot"):
        done = asyncio.run(sync.refresh())
        assert done["failed"] == 1
        done = asyncio.run(sync.refresh())
        assert done["failed"] == 1
    assert sum("Manage Events" in r.message for r in caplog.records) == 1
    # Both still waiting for the permission
    with make_session() as db:
        assert len(event_changes(db, SITE)) == 2


def test_event_fields_cut_long_texts(venv):
    s = venv.Session()
    event = ServerEvent(
        event_id=7,
        title="T" * 100,
        description="d" * 5000,
        starts_at=utcnow() + timedelta(days=1),
        ends_at=utcnow() + timedelta(days=1, hours=1),
    )
    s.add(event)
    s.commit()
    fields = event_fields(event, SITE)
    s.close()
    assert len(fields["description"]) <= 1000
    assert fields["description"].endswith(f"{SITE}/evenements#evenement-7")
    assert fields["location"] == "Cube Crusader"
    assert "Événement du serveur" in fields["description"]
