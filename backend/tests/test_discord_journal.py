"""A faction's activity feed on its Discord channel, group by group."""

from test_discord import (MARKET, RAILS, _give_channel, _outbox,  # noqa: F401
                          denv)
from test_hardening import env  # noqa: F401  (pytest fixture)
from test_line_notices import nenv  # noqa: F401  (pytest fixture)
from test_trains import tenv  # noqa: F401  (pytest fixture)

from app.crud import discord as crud_discord
from app.crud.faction_event import RESTRICTED_KINDS, FactionEventKind, record
from app.database import DiscordOutbox, User


def _journal(env, groups, private=True, who="alice"):
    return env.client.put(
        "/discord/factions/1/journal",
        json={"groups": groups, "private": private},
        headers=env.h(who),
    )


def _event(env, kind, actor="alice", target="newbie", detail=None):
    s = env.Session()
    a = s.query(User).filter_by(username=actor).one() if actor else None
    t = s.query(User).filter_by(username=target).one() if target else None
    record(s, 1, kind, actor=a, target_user=t, detail=detail)
    s.commit()
    s.close()


def _journal_messages(env):
    return [(c, p) for f, c, p in _outbox(env) if f == "faction_journal"]


def test_nothing_is_posted_until_a_group_is_switched_on(denv):
    _give_channel(denv, RAILS)
    _event(denv, FactionEventKind.MEMBER_JOINED)
    assert _journal_messages(denv) == []
    r = denv.client.get("/discord/factions/1", headers=denv.h("alice"))
    body = r.json()
    assert body["journal_groups"] == []
    assert [c["group"] for c in body["journal_choices"]] == [
        "members",
        "roles",
        "faction",
        "offers",
        "documents",
        "join_requests",
    ]


def test_switched_on_groups_are_posted_and_the_others_not(denv):
    _give_channel(denv, RAILS)
    r = _journal(denv, ["members", "documents"])
    assert r.status_code == 200, r.text
    assert r.json()["journal_groups"] == ["members", "documents"]
    _event(denv, FactionEventKind.MEMBER_JOINED, actor=None)
    _event(denv, FactionEventKind.MEMBER_ROLE_CHANGED, detail="Trésorier")
    _event(denv, FactionEventKind.OFFER_CREATED, target=None, detail="x")
    _event(denv, FactionEventKind.ROLE_CREATED, target=None)
    (channel, first), (_, second) = _journal_messages(denv)
    assert channel == RAILS
    assert first["type"] == "faction_event"
    assert first["text"] == "newbie a rejoint la faction"
    assert first["faction"]["name"] == "Alpha"
    assert first["path"] == "/faction/1"
    assert second["text"] == "alice a donné le rôle « Trésorier » à newbie"


def test_join_requests_are_never_posted(denv):
    _give_channel(denv, RAILS)
    _journal(denv, list(crud_discord.JOURNAL_GROUPS))
    _event(denv, FactionEventKind.JOIN_REQUESTED, actor=None)
    _event(denv, FactionEventKind.JOIN_REFUSED)
    assert _journal_messages(denv) == []
    for _, kinds in crud_discord.JOURNAL_GROUPS.values():
        assert not kinds & {k.value for k in RESTRICTED_KINDS}


def test_every_kind_has_a_sentence_and_a_group(denv):
    for kind in FactionEventKind.__members__.values():
        if kind.value.startswith("join_"):
            continue
        assert crud_discord.journal_group_of(kind.value), kind
        s = denv.Session()
        event = record(s, 1, kind, detail="d", target_name="t")
        assert crud_discord.describe_event(event) != kind.value, kind
        s.rollback()
        s.close()


def test_switching_on_needs_a_member_who_says_the_channel_is_private(denv):
    assert _journal(denv, ["members"]).status_code == 409  # no channel yet
    _give_channel(denv, RAILS)
    r = _journal(denv, ["members"], private=False)
    assert r.status_code == 422 and "Confirm" in r.json()["detail"]
    r = _journal(denv, ["nothing"])
    assert r.status_code == 422
    # Neither staff nor a discord admin may switch it on for the faction
    for who in ("root", "disco"):
        assert _journal(denv, ["members"], who=who).status_code == 403, who
    # Nor a member without the right, nor somebody else
    assert _journal(denv, ["members"], who="mina").status_code == 403
    assert _journal(denv, ["members"], who="newbie").status_code == 403
    assert _journal(denv, ["members"]).status_code == 200
    # Switching off is for anybody allowed here, without a word
    r = _journal(denv, [], private=False, who="disco")
    assert r.status_code == 200 and r.json()["journal_groups"] == []
    r = denv.client.get("/admin/audit", headers=denv.h("disco"))
    assert r.json()[0]["detail"] == "Journal : désactivé"


def test_a_new_channel_switches_the_journal_off(denv):
    _give_channel(denv, RAILS)
    _journal(denv, ["members"])
    r = _give_channel(denv, MARKET)
    assert r.json()["journal_groups"] == []
    _event(denv, FactionEventKind.MEMBER_LEFT, target=None)
    assert _journal_messages(denv) == []


def test_failed_journal_messages_stay_out_of_the_admin_view(denv):
    _give_channel(denv, RAILS)
    _journal(denv, ["members"])
    _event(denv, FactionEventKind.MEMBER_LEFT, target=None)
    s = denv.Session()
    message = s.query(DiscordOutbox).one()
    message.status = "failed"
    s.commit()
    outbox_id = message.outbox_id
    s.close()
    r = denv.client.get("/discord/settings", headers=denv.h("disco"))
    assert r.json()["failures"] == []
    r = denv.client.post(f"/discord/outbox/{outbox_id}/retry", headers=denv.h("disco"))
    assert r.status_code == 404
