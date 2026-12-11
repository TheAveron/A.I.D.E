"""Join requests on the faction's Discord channel, answered with buttons."""

import pytest
from test_discord import RAILS, _give_channel, _outbox, denv  # noqa: F401
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)
from test_line_notices import nenv  # noqa: F401  (pytest fixture)
from test_trains import tenv  # noqa: F401  (pytest fixture)

from app import discord_commands as commands
from app.api import join_requests
from app.database import DiscordAccount, Faction, JoinRequest, Role, User
from bot import commands as bot_commands
from bot.client import build_view

SITE = "https://aide.example"
ALICE, PEN, ROOT, NEWBIE = 701, 702, 703, 704


@pytest.fixture
def jenv(denv):  # noqa: F811
    """denv + Alpha asks for approval and has a "Membre" role; "pen" writes
    Alpha's announcements but does not handle members. alice, pen, root and
    newbie are linked to Discord."""
    denv.client.app.include_router(join_requests.router)
    s = denv.Session()
    s.get(Faction, 1).requires_approval = True
    s.add(Role(role_id=60, name="Membre", faction_id=1))
    s.add(Role(role_id=61, name="Plume", faction_id=1, manage_announcements=True))
    s.commit()
    s.add(
        User(
            user_id=70,
            username="pen",
            hashed_password=PW_HASH,
            faction_id=1,
            role_id=61,
        )
    )
    s.commit()
    for user_id, discord_id in ((1, ALICE), (70, PEN), (40, ROOT), (2, NEWBIE)):
        s.add(
            DiscordAccount(
                user_id=user_id, discord_id=str(discord_id), discord_username="d"
            )
        )
    s.commit()
    s.close()

    def run(function, *args):
        session = denv.Session()
        try:
            return function(session, *args)
        finally:
            session.close()

    denv.run = run
    return denv


def _groups(env, groups, who="alice", private=True):
    return env.client.put(
        "/discord/factions/1/journal",
        json={"groups": groups, "private": private},
        headers=env.h(who),
    )


def _ask(env, who="newbie", message="Je sais miner"):
    r = env.client.post(
        "/join_requests",
        json={"faction_id": 1, "message": message},
        headers=env.h(who),
    )
    assert r.status_code == 201, r.text
    return r.json()["request_id"]


def _status(env, request_id):
    s = env.Session()
    try:
        return s.get(JoinRequest, request_id).status
    finally:
        s.close()


def test_a_request_is_posted_with_buttons_once_switched_on(jenv):
    _give_channel(jenv, RAILS)
    _ask(jenv)
    assert _outbox(jenv) == []  # not switched on
    s = jenv.Session()
    s.query(JoinRequest).delete()
    s.commit()
    s.close()
    r = _groups(jenv, ["join_requests"])
    assert r.status_code == 200, r.text
    request_id = _ask(jenv)
    ((feed, channel, payload),) = _outbox(jenv)
    assert (feed, channel) == ("faction_journal", RAILS)
    assert payload["type"] == "join_request"
    assert "newbie demande à rejoindre" in payload["text"]
    assert "> Je sais miner" in payload["text"]
    ids = [b["custom_id"] for b in payload["buttons"]]
    assert ids == [f"aide:join:{request_id}:accept", f"aide:join:{request_id}:refuse"]
    view = build_view(payload)
    assert [b.custom_id for b in view.children] == ids
    assert [b.label for b in view.children] == ["Accepter", "Refuser"]


def test_only_a_member_handling_members_switches_requests_on(jenv):
    _give_channel(jenv, RAILS)
    assert _groups(jenv, ["join_requests"], who="pen").status_code == 403
    assert _groups(jenv, ["members"], who="pen").status_code == 200
    assert _groups(jenv, ["members", "join_requests"]).status_code == 200


def test_buttons_with_odd_ids_are_left_out():
    assert build_view({"buttons": [{"custom_id": "other:1", "label": "x"}]}) is None
    assert build_view({}) is None
    assert bot_commands.parse_join_button("aide:join:12:accept") == (12, True)
    assert bot_commands.parse_join_button("aide:join:12:refuse") == (12, False)
    for bad in ("aide:join:x:accept", "aide:join:12:maybe", "aide:join:12"):
        assert bot_commands.parse_join_button(bad) is None


def test_accepting_from_discord(jenv):
    request_id = _ask(jenv)
    decision = jenv.run(commands.answer_join_request, SITE, ALICE, request_id, True)
    assert decision.reply.text == "✅ newbie a rejoint la faction."
    assert decision.outcome == f"✅ Acceptée par <@{ALICE}>"
    assert _status(jenv, request_id) == "ACCEPTED"
    s = jenv.Session()
    assert s.get(User, 2).faction_id == 1
    s.close()
    # A second click: already settled
    decision = jenv.run(commands.answer_join_request, SITE, ALICE, request_id, False)
    assert "déjà été traitée" in decision.reply.text
    assert decision.outcome == "Demande déjà traitée sur le site"


def test_refusing_from_discord(jenv):
    request_id = _ask(jenv)
    decision = jenv.run(commands.answer_join_request, SITE, ALICE, request_id, False)
    assert decision.outcome == f"❌ Refusée par <@{ALICE}>"
    assert _status(jenv, request_id) == "REFUSED"


def test_who_cannot_answer(jenv):
    request_id = _ask(jenv)
    # Not linked
    decision = jenv.run(commands.answer_join_request, SITE, 799, request_id, True)
    assert "lié" in decision.reply.text and decision.outcome is None
    # Linked, but no right: pen (announcements only), root (admin, not a member)
    for who in (PEN, ROOT):
        decision = jenv.run(commands.answer_join_request, SITE, who, request_id, True)
        assert "droit" in decision.reply.text and decision.outcome is None, who
    assert _status(jenv, request_id) == "PENDING"
    # Withdrawn meanwhile
    r = jenv.client.delete(f"/join_requests/{request_id}", headers=jenv.h("newbie"))
    assert r.status_code == 204
    decision = jenv.run(commands.answer_join_request, SITE, ALICE, request_id, True)
    assert decision.outcome is not None
