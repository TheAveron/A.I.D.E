"""Which notifications arrive, and where: on the site, and as a private
message of the Discord bot (crud/notification_settings.py)."""

import asyncio

import pytest
from sqlalchemy.orm import sessionmaker
from test_bot import SITE, FakeChannel, _row
from test_hardening import env  # noqa: F401  (pytest fixture)

from app.api import notifications
from app.crud import discord as crud_discord
from app.crud import notification_settings as crud_settings
from app.crud.notification import notify
from app.database import DiscordAccount, DiscordOutbox
from bot import commands
from bot.client import Courier

ALICE_DISCORD = "100000000000000501"


@pytest.fixture
def nenv(env):  # noqa: F811
    env.client.app.include_router(notifications.router)
    return env


def _link(env, user_id=1, discord_id=ALICE_DISCORD):
    s = env.Session()
    s.add(DiscordAccount(user_id=user_id, discord_id=discord_id, discord_username="a"))
    s.commit()
    s.close()


def _set(env, who, kind, **body):
    return env.client.put(
        f"/notifications/settings/{kind}", json=body, headers=env.h(who)
    )


def _send(env, user_id, kind, message="x", link=None):
    s = env.Session()
    notify(s, user_id, kind, message, link)
    s.commit()
    s.close()


def _site(env, who):
    r = env.client.get("/notifications", headers=env.h(who))
    return [n["kind"] for n in r.json()]


def _dms(env):
    s = env.Session()
    rows = (
        s.query(DiscordOutbox)
        .filter(DiscordOutbox.feed == crud_discord.DIRECT_MESSAGE)
        .order_by(DiscordOutbox.outbox_id)
        .all()
    )
    out = [(r.channel_id, r.payload) for r in rows]
    s.close()
    return out


def test_every_kind_is_on_the_site_and_off_on_discord_by_default(nenv):
    r = nenv.client.get("/notifications/settings", headers=nenv.h("alice"))
    assert r.status_code == 200
    body = r.json()
    assert body["discord_linked"] is False
    kinds = [s["kind"] for s in body["settings"]]
    # Without the admin role, the staff notices are not listed
    assert kinds == [k.kind for k in crud_settings.KINDS if not k.staff_only]
    assert all(s["site"] and not s["discord"] for s in body["settings"])
    security = {s["kind"] for s in body["settings"] if not s["optional"]}
    assert security == {"password_reset", "discord_account"}


def test_the_settings_need_a_login(nenv):
    assert nenv.client.get("/notifications/settings").status_code == 401
    r = nenv.client.put("/notifications/settings/kicked", json={"site": False})
    assert r.status_code == 401


def test_unknown_kinds_and_security_notices_cannot_be_changed(nenv):
    assert _set(nenv, "alice", "nothing", site=False).status_code == 404
    r = _set(nenv, "alice", "password_reset", site=False)
    assert r.status_code == 409
    r = _set(nenv, "alice", "discord_account", discord=True)
    assert r.status_code == 409


def test_each_kind_is_switched_on_its_own(nenv):
    r = _set(nenv, "alice", "offer_accepted", site=False)
    assert r.status_code == 200
    changed = {s["kind"]: s for s in r.json()["settings"]}
    assert changed["offer_accepted"]["site"] is False
    assert changed["offer_expired"]["site"] is True
    _send(nenv, 1, "offer_accepted")
    _send(nenv, 1, "offer_expired")
    _send(nenv, 1, "kicked")
    _send(nenv, 2, "offer_accepted")  # somebody who kept the default
    assert _site(nenv, "alice") == ["kicked", "offer_expired"]
    assert _site(nenv, "newbie") == ["offer_accepted"]
    # And back on
    _set(nenv, "alice", "offer_accepted", site=True)
    _send(nenv, 1, "offer_accepted")
    assert _site(nenv, "alice")[0] == "offer_accepted"


def test_security_notices_always_arrive_on_the_site_never_on_discord(nenv):
    _link(nenv)
    _send(nenv, 1, "password_reset")
    assert _site(nenv, "alice") == ["password_reset"]
    assert _dms(nenv) == []
    # Even with a row written by hand
    s = nenv.Session()
    crud_settings.change(s, 1, "password_reset", site=False, discord=True)
    s.commit()
    s.close()
    _send(nenv, 1, "password_reset")
    assert _site(nenv, "alice") == ["password_reset", "password_reset"]
    assert _dms(nenv) == []


def test_a_private_message_goes_to_a_linked_account_that_wants_it(nenv):
    r = _set(nenv, "alice", "join_request", discord=True)
    assert r.status_code == 200
    # Not linked yet: nothing to send to
    _send(nenv, 1, "join_request", "Bob veut entrer", "/faction/1")
    assert _dms(nenv) == []
    _link(nenv)
    r = nenv.client.get("/notifications/settings", headers=nenv.h("alice"))
    assert r.json()["discord_linked"] is True
    _send(nenv, 1, "join_request", "Bob veut entrer", "/faction/1")
    ((channel, payload),) = _dms(nenv)
    assert channel == ALICE_DISCORD
    assert payload["type"] == "notification"
    assert payload["text"] == "Bob veut entrer"
    assert payload["path"] == "/faction/1"
    assert payload["title"] == crud_settings.BY_KIND["join_request"].label
    # Still on the site too, unless switched off there
    assert _site(nenv, "alice") == ["join_request", "join_request"]
    _set(nenv, "alice", "join_request", site=False)
    _send(nenv, 1, "join_request")
    assert len(_dms(nenv)) == 2
    assert len(_site(nenv, "alice")) == 2
    # Other kinds stay off on Discord
    _send(nenv, 1, "role_changed")
    assert len(_dms(nenv)) == 2


def test_failed_private_messages_stay_out_of_the_admin_view(nenv):
    _link(nenv)
    _set(nenv, "alice", "kicked", discord=True)
    _send(nenv, 1, "kicked")
    s = nenv.Session()
    for row in s.query(DiscordOutbox):
        row.status = "failed"
    s.commit()
    assert crud_discord.failures(s) == []
    assert crud_discord.outbox_counts(s).get("failed", 0) == 0
    s.close()


# The bot's side


def test_the_courier_sends_a_private_message(nenv, db_engine):
    make_session = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    _link(nenv)
    _set(nenv, "alice", "kicked", discord=True)
    _send(nenv, 1, "kicked", "Vous êtes retiré", "/factions")
    s = nenv.Session()
    outbox_id = s.query(DiscordOutbox.outbox_id).scalar()
    s.close()
    asked, dm = [], FakeChannel()

    async def no_channel(channel_id):
        raise AssertionError("a private message is not posted in a channel")

    async def find_user(user_id):
        asked.append(user_id)
        return dm

    courier = Courier(make_session, SITE, no_channel, find_user)
    assert asyncio.run(courier.run_once()) == 1
    assert asked == [int(ALICE_DISCORD)]
    ((sent),) = dm.sent
    assert sent["embed"].description == "Vous êtes retiré"
    assert sent["embed"].url == SITE + "/factions"
    assert "/notification" in sent["embed"].footer.text
    assert _row(make_session, outbox_id).status == "sent"


def test_a_private_message_nobody_can_receive_is_given_up(nenv, db_engine):
    make_session = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    _link(nenv)
    _set(nenv, "alice", "kicked", discord=True)
    _send(nenv, 1, "kicked")

    async def find_user(user_id):
        return None  # left Discord, or private messages closed

    courier = Courier(make_session, SITE, lambda _: None, find_user)
    assert asyncio.run(courier.run_once()) == 0
    s = nenv.Session()
    assert s.query(DiscordOutbox).one().status == "failed"
    s.close()


def _run(env, function, *args, **kw):
    s = env.Session()
    try:
        return function(s, SITE, *args, **kw)
    finally:
        s.close()


def test_the_notification_command(nenv):
    stranger = int(ALICE_DISCORD) + 1
    reply = _run(nenv, commands.notification_list, stranger)
    assert "lié" in reply.text
    _link(nenv)
    me = int(ALICE_DISCORD)
    reply = _run(nenv, commands.notification_set, me, "offer_watch", True)
    assert reply.text.startswith("✅") and "message privé" in reply.text
    reply = _run(nenv, commands.notification_set, me, "offer_watch", False, "site")
    assert "sur le site" in reply.text
    r = nenv.client.get("/notifications/settings", headers=nenv.h("alice"))
    watch = next(s for s in r.json()["settings"] if s["kind"] == "offer_watch")
    assert watch["discord"] is True and watch["site"] is False
    # All at once
    _run(nenv, commands.notification_set, me, commands.ALL_KINDS, True)
    r = nenv.client.get("/notifications/settings", headers=nenv.h("alice"))
    for s in r.json()["settings"]:
        assert s["discord"] is s["optional"]
    # Security notices and unknown kinds are refused
    reply = _run(nenv, commands.notification_set, me, "password_reset", True)
    assert reply.text.startswith("❌")
    reply = _run(nenv, commands.notification_set, me, "nothing", True)
    assert reply.text.startswith("❌")
    # The list shows the switchable kinds
    reply = _run(nenv, commands.notification_list, me)
    assert "Annonce du serveur" in reply.text
    assert "Mot de passe" not in reply.text


def test_the_notification_choices():
    choices = commands.notification_choices("")
    assert choices[0] == ("Toutes les notifications", commands.ALL_KINDS)
    assert all(kind != "password_reset" for _, kind in choices)
    found = commands.notification_choices("adhésion")
    assert {kind for _, kind in found} == {
        "join_request",
        "join_accepted",
        "join_refused",
    }
