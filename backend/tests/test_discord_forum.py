"""The schematics forum of Discord, copied to the site: posts and versions
published on Discord, their changes and deletions, the ghosts of those who
have no account yet, and what the bot sends (bot/forum.py)."""

import asyncio
import base64
from types import SimpleNamespace

import pytest
from conftest import LocalApi, internal_app
from fastapi.testclient import TestClient
from test_discord_auth import ALICE_DISCORD, _link, _login
from test_hardening import env  # noqa: F401  (pytest fixture)
from test_schematics import senv, structure  # noqa: F401  (pytest fixture)

from app.api import auth, discord_auth
from app.core import bot_auth, discord_oauth, settings
from app.database import (DiscordAccount, DiscordBotStatus, DiscordFeedChannel,
                          DiscordGhost, DiscordOutbox, DiscordThread,
                          Schematic)
from bot.config import ConfigError, load_config
from bot.forum import NO_FILE, ForumWatch

SITE = "https://aide.example"
GUILD = "300000000000000001"
FORUM = "100000000000000050"
POST = "400000000000000001"
GHOST = "200000000000000009"  # on Discord, no site account
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


@pytest.fixture
def fenv(senv, db_engine, monkeypatch):  # noqa: F811
    """senv + the bot's internal API, the schematics forum switched on."""
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    app, Session = internal_app(db_engine)
    s = senv.Session()
    s.add(DiscordFeedChannel(feed="schematics", channel_id=FORUM, enabled=True))
    key = bot_auth.new_key(s)
    s.flush()
    s.get(DiscordBotStatus, 1).guild_id = GUILD
    s.commit()
    s.close()
    senv.bot = TestClient(app, client=("127.0.0.1", 50000))
    senv.key = key

    def message(**fields):
        body = {
            "forum_id": FORUM,
            "thread_id": POST,
            "message_id": POST,
            "thread_owner_id": GHOST,
            "author_id": GHOST,
            "author_name": "Fantôme",
            "thread_title": "Gare de Discord",
            "thread_tags": ["Gare", "pas_valide!", "fret"],
            "starter_text": "Une gare à deux quais",
            "text": None,
            "file": {"name": "gare.nbt", "data": _b64(structure())},
            **fields,
        }
        r = senv.bot.post(
            "/internal/bot/forum/messages",
            json=body,
            headers={"Authorization": f"Bot {key}"},
        )
        assert r.status_code == 200, r.text
        return r.json()

    def change(thread_id=POST, **fields):
        r = senv.bot.patch(
            f"/internal/bot/forum/posts/{thread_id}",
            json={"forum_id": FORUM, **fields},
            headers={"Authorization": f"Bot {key}"},
        )
        assert r.status_code == 200, r.text
        return r.json()

    def deleted(thread_id=POST):
        r = senv.bot.delete(
            f"/internal/bot/forum/posts/{thread_id}",
            params={"forum_id": FORUM},
            headers={"Authorization": f"Bot {key}"},
        )
        assert r.status_code == 200, r.text
        return r.json()

    senv.message = message
    senv.change = change
    senv.deleted = deleted
    return senv


def _b64(data):
    return base64.b64encode(data).decode()


def _ghosts(env):
    s = env.Session()
    try:
        return {(g.discord_id, g.discord_username) for g in s.query(DiscordGhost)}
    finally:
        s.close()


def _outbox(env):
    s = env.Session()
    try:
        return s.query(DiscordOutbox).count()
    finally:
        s.close()


def _get(env, sid, who="alice"):
    return env.client.get(f"/schematics/{sid}", headers=env.h(who))


# A post becomes a schematic


def test_a_post_with_a_file_becomes_a_schematic_of_a_ghost(fenv):
    answer = fenv.message(preview={"name": "a.png", "data": _b64(PNG)})
    assert answer["status"] == "created"
    sid = answer["schematic_id"]
    assert f"{SITE}/schematique/{sid}" in answer["reply"]
    assert "Crée ton compte" in answer["reply"]

    r = _get(fenv, sid)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["title"] == "Gare de Discord"
    assert got["description"] == "Une gare à deux quais"
    assert got["tags"] == ["fret", "gare"]  # an invalid tag is left out
    assert got["origin"] == "discord"
    assert got["has_preview"] is True
    assert got["author_user_id"] is None
    assert got["author_name"] == "Fantôme"
    assert got["author_discord_only"] is True
    assert got["versions"][0]["uploaded_by_name"] == "Fantôme"
    assert got["versions"][0]["uploaded_by_discord_only"] is True
    assert got["discord_thread_url"] == f"https://discord.com/channels/{GUILD}/{POST}"
    assert got["can_edit_text"] is False
    # Only the name and the id of the ghost are kept
    assert _ghosts(fenv) == {(GHOST, "Fantôme")}
    # Already on Discord: nothing to post there
    assert _outbox(fenv) == 0


def test_the_author_with_a_linked_account_publishes_as_themself(fenv):
    s = fenv.Session()
    s.add(DiscordAccount(user_id=1, discord_id=GHOST, discord_username="alice"))
    s.commit()
    s.close()
    answer = fenv.message()
    assert answer["status"] == "created"
    assert "Crée ton compte" not in answer["reply"]
    got = _get(fenv, answer["schematic_id"]).json()
    assert got["author_user_id"] == 1 and got["author_discord_only"] is False
    assert got["can_edit"] is True  # alice is user 1
    assert _ghosts(fenv) == set()


def test_a_post_opened_without_a_file_waits_for_its_author(fenv):
    # Someone else's file in the post: nothing
    other = "200000000000000077"
    answer = fenv.message(message_id="400000000000000005", author_id=other)
    assert answer == {"status": "ignored", "reply": None, "schematic_id": None}
    # The author's: the post becomes a schematic, described by its first message
    answer = fenv.message(
        message_id="400000000000000006", text="voici le fichier", starter_text="Desc"
    )
    assert answer["status"] == "created"
    got = _get(fenv, answer["schematic_id"]).json()
    assert got["description"] == "Desc"
    assert _ghosts(fenv) == {(GHOST, "Fantôme")}


def test_an_unreadable_file_is_refused_and_keeps_nothing(fenv):
    answer = fenv.message(file={"name": "gare.nbt", "data": _b64(b"not nbt")})
    assert answer["status"] == "refused"
    assert "n'a pas pu être lu" in answer["reply"]
    answer = fenv.message(file=None, file_too_large=True)
    assert answer["status"] == "refused" and "Mo" in answer["reply"]
    assert _ghosts(fenv) == set()
    s = fenv.Session()
    assert s.query(Schematic).count() == 0
    s.close()


def test_another_forum_or_the_feed_off_changes_nothing(fenv):
    got = fenv.message(forum_id="100000000000000099")["status"]
    assert got == "ignored"
    s = fenv.Session()
    s.get(DiscordFeedChannel, "schematics").enabled = False
    s.commit()
    s.close()
    got = fenv.message()["status"]
    assert got == "ignored"
    assert _ghosts(fenv) == set()


def test_bad_file_data_is_refused(fenv):
    r = fenv.bot.post(
        "/internal/bot/forum/messages",
        json={
            "forum_id": FORUM,
            "thread_id": POST,
            "message_id": POST,
            "author_id": GHOST,
            "author_name": "x",
            "thread_title": "x",
            "file": {"name": "a.nbt", "data": "%%%"},
        },
        headers={"Authorization": f"Bot {fenv.key}"},
    )
    assert r.status_code == 422


# Versions


def test_the_author_adds_versions_in_their_post(fenv):
    sid = fenv.message()["schematic_id"]
    v2 = "400000000000000010"
    answer = fenv.message(
        message_id=v2,
        text="Quai allongé",
        file={"name": "v2.nbt", "data": _b64(structure(size=(4, 2, 5)))},
    )
    assert answer["status"] == "version" and "Version 2" in answer["reply"]
    # The same message again (the bot sent it twice): once only
    got = fenv.message(message_id=v2)["status"]
    assert got == "ignored"
    # Somebody else's file
    answer = fenv.message(
        message_id="400000000000000011", author_id="200000000000000077"
    )
    assert answer["status"] == "refused" and "Seul l'auteur" in answer["reply"]
    got = _get(fenv, sid).json()
    assert [v["number"] for v in got["versions"]] == [2, 1]
    assert got["versions"][0]["comment"] == "Quai allongé"
    assert got["versions"][0]["size_x"] == 4


def test_a_site_schematic_takes_versions_from_its_linked_author(fenv):
    r = fenv.upload()
    assert r.status_code == 201, r.text
    sid = r.json()["schematic_id"]
    s = fenv.Session()
    s.add(
        DiscordThread(thread_key=f"schematic:{sid}", channel_id=FORUM, thread_id=POST)
    )
    s.add(DiscordAccount(user_id=1, discord_id=GHOST, discord_username="alice"))
    s.commit()
    s.close()
    answer = fenv.message(message_id="400000000000000012")
    assert answer["status"] == "version"
    got = _get(fenv, sid).json()
    assert got["origin"] == "site" and got["version_count"] == 2
    assert got["versions"][0]["uploaded_by_user_id"] == 1


# Changes and deletions


def test_changes_on_discord_reach_the_site_and_the_site_cannot_edit(fenv):
    sid = fenv.message()["schematic_id"]
    got = fenv.change(title="Gare renommée", tags=["Voyageurs"])["status"]
    assert got == "updated"
    got = fenv.change(description="Nouvelle description")["status"]
    assert got == "updated"
    got = _get(fenv, sid).json()
    assert got["title"] == "Gare renommée"
    assert got["tags"] == ["voyageurs"]
    assert got["description"] == "Nouvelle description"
    # On the site, even an admin changes it on Discord
    r = fenv.client.put(
        f"/schematics/{sid}", json={"title": "Autre"}, headers=fenv.h("root")
    )
    assert r.status_code == 409


def test_a_site_schematic_is_not_changed_from_discord(fenv):
    sid = fenv.upload().json()["schematic_id"]
    s = fenv.Session()
    s.add(
        DiscordThread(thread_key=f"schematic:{sid}", channel_id=FORUM, thread_id=POST)
    )
    s.commit()
    s.close()
    got = fenv.change(title="Piraté")["status"]
    assert got == "ignored"
    got = _get(fenv, sid).json()["title"]
    assert got == "Gare de passage"


def test_a_post_deleted_on_discord_hides_the_schematic(fenv):
    sid = fenv.message()["schematic_id"]
    got = fenv.deleted()["status"]
    assert got == "hidden"
    got = _get(fenv, sid).status_code
    assert got == 404
    listed = fenv.client.get("/schematics", headers=fenv.h("alice")).json()
    assert listed == []
    # Admins see it, among the hidden ones, and show it again
    r = _get(fenv, sid, "root")
    assert r.status_code == 200 and r.json()["hidden"] is True
    hidden = fenv.client.get("/schematics?hidden=true", headers=fenv.h("root")).json()
    assert [h["schematic_id"] for h in hidden] == [sid]
    # Not for the others
    r = fenv.client.get("/schematics?hidden=true", headers=fenv.h("alice"))
    assert r.json() == []
    r = fenv.client.post(f"/schematics/{sid}/restore", headers=fenv.h("alice"))
    assert r.status_code == 403
    r = fenv.client.post(f"/schematics/{sid}/restore", headers=fenv.h("root"))
    assert r.status_code == 200 and r.json()["hidden"] is False
    assert r.json()["discord_thread_url"] is None  # its post is gone
    got = _get(fenv, sid).status_code
    assert got == 200


def test_deleting_its_last_schematic_forgets_the_ghost(fenv):
    sid = fenv.message()["schematic_id"]
    r = fenv.client.delete(f"/schematics/{sid}", headers=fenv.h("root"))
    assert r.status_code == 204
    assert _ghosts(fenv) == set()
    s = fenv.Session()
    assert s.query(DiscordThread).count() == 0
    s.close()


# The ghost's history goes to the account


@pytest.fixture
def lenv(fenv, monkeypatch):
    """fenv + linking Discord (as in test_discord_auth: Discord answers
    ALICE_DISCORD for the code "alice")."""
    fenv.client.app.include_router(discord_auth.router)
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "123")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "secret")
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", "")
    monkeypatch.setattr(discord_oauth, "identify", lambda code: ALICE_DISCORD)
    discord_auth.callback_limiter.clear()
    fenv.web = TestClient(
        fenv.client.app, base_url="https://testserver", follow_redirects=False
    )
    return fenv


def test_linking_discord_takes_back_what_the_ghost_published(lenv):
    answer = lenv.message(author_id=ALICE_DISCORD.discord_id, thread_owner_id=None)
    sid = answer["schematic_id"]
    assert _ghosts(lenv) == {(ALICE_DISCORD.discord_id, "Fantôme")}
    r = _link(lenv)
    assert r.headers["location"] == "/parametres?discord=lie", r.headers["location"]
    assert _ghosts(lenv) == set()
    got = _get(lenv, sid).json()
    assert got["author_user_id"] == 1 and got["author_name"] == "alice"
    assert got["author_discord_only"] is False
    assert got["versions"][0]["uploaded_by_user_id"] == 1
    assert got["can_edit"] is True


# The bot's side


class FakeApi:
    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer or {"status": "ignored", "reply": None}

    async def call(self, method, path, json=None, params=None):
        self.calls.append((method, path, json, params))
        return self.answer


class FakeAttachment:
    def __init__(self, filename, data, content_type=None):
        self.filename = filename
        self.data = data
        self.size = len(data)
        self.content_type = content_type

    async def read(self):
        return self.data


def _thread(parent=int(FORUM), owner=7):
    return SimpleNamespace(
        id=int(POST),
        parent_id=parent,
        owner_id=owner,
        name="Gare",
        applied_tags=[SimpleNamespace(name="Gare")],
        guild=SimpleNamespace(id=int(GUILD)),
        starter_message=SimpleNamespace(content="Description"),
    )


def _message(thread, mid=None, author=7, bot=False, content="", attachments=()):
    replies = []

    async def reply(text, **kw):
        replies.append((text, kw))

    message = SimpleNamespace(
        id=mid or thread.id,
        channel=thread,
        author=SimpleNamespace(id=author, bot=bot, name="joueur", global_name="Joueur"),
        content=content,
        attachments=list(attachments),
        reply=reply,
    )
    message.replies = replies
    return message


def _watch(api):
    watch = ForumWatch(api, int(GUILD))
    watch.forum_id = int(FORUM)
    return watch


def test_answers_without_a_file_never_leave_discord():
    api = FakeApi()
    watch = _watch(api)
    thread = _thread()
    answer = _message(thread, mid=999, author=8, content="Super gare !")
    got = asyncio.run(watch.on_message(answer))
    assert got is None
    assert api.calls == []
    # The first message of a post without a file: a hint, nothing sent
    starter = _message(thread, content="Ma gare")
    got = asyncio.run(watch.on_message(starter))
    assert got == NO_FILE
    assert api.calls == []
    assert starter.replies[0][1]["mention_author"] is False


def test_bots_other_channels_and_no_forum_are_left_alone():
    api = FakeApi()
    watch = _watch(api)
    nbt = FakeAttachment("a.nbt", b"x")
    for message in (
        _message(_thread(), bot=True, attachments=[nbt]),
        _message(_thread(parent=123), attachments=[nbt]),
    ):
        got = asyncio.run(watch.on_message(message))
        assert got is None
    watch.forum_id = None
    got = asyncio.run(watch.on_message(_message(_thread(), attachments=[nbt])))
    assert got is None
    assert api.calls == []


def test_a_file_goes_to_the_site_and_its_answer_to_the_post():
    api = FakeApi({"status": "version", "reply": "Version 2 ajoutée"})
    watch = _watch(api)
    thread = _thread()
    message = _message(
        thread,
        mid=1234,
        content="Quai allongé",
        attachments=[
            FakeAttachment("photo.png", PNG, "image/png"),
            FakeAttachment("Gare.NBT", b"nbt-data"),
        ],
    )
    got = asyncio.run(watch.on_message(message))
    assert got == "Version 2 ajoutée"
    ((method, path, body, _),) = api.calls
    assert (method, path) == ("POST", "/internal/bot/forum/messages")
    assert body["file"] == {"name": "Gare.NBT", "data": _b64(b"nbt-data")}
    assert body["preview"]["data"] == _b64(PNG)
    assert body["text"] == "Quai allongé"
    assert body["starter_text"] == "Description"  # its author: maybe the first file
    assert body["thread_tags"] == ["Gare"] and body["author_name"] == "Joueur"
    assert body["forum_id"] == FORUM and body["message_id"] == "1234"


def test_a_file_too_large_is_not_downloaded():
    api = FakeApi()
    watch = _watch(api)
    big = FakeAttachment("a.nbt", b"")
    big.size = 6 * 1024 * 1024
    asyncio.run(watch.on_message(_message(_thread(), attachments=[big])))
    body = api.calls[0][2]
    assert body["file_too_large"] is True and "file" not in body


def test_changes_and_deletions_of_posts():
    api = FakeApi()
    watch = _watch(api)
    before, after = _thread(), _thread()
    got = asyncio.run(watch.on_thread_update(before, after))
    assert got is False
    after.name = "Gare renommée"
    got = asyncio.run(watch.on_thread_update(before, after))
    assert got is True
    assert api.calls[-1][2] == {
        "forum_id": FORUM,
        "title": "Gare renommée",
        "tags": ["Gare"],
    }
    got = asyncio.run(watch.on_starter_edit(after, {"content": "Nouveau"}))
    assert got is True
    assert api.calls[-1][2] == {"forum_id": FORUM, "description": "Nouveau"}
    # An edit that is not of the text (an embed shown by Discord)
    got = asyncio.run(watch.on_starter_edit(after, {"embeds": []}))
    assert got is False
    got = asyncio.run(watch.on_thread_delete(int(POST), 123))
    assert got is False
    got = asyncio.run(watch.on_thread_delete(int(POST), int(FORUM)))
    assert got is True
    assert api.calls[-1][:2] == ("DELETE", f"/internal/bot/forum/posts/{POST}")


def test_end_to_end_through_the_internal_api(fenv):
    api = LocalApi(fenv.bot, fenv.key)
    watch = _watch(api)
    thread = _thread(owner=int(GHOST))
    starter = _message(
        thread,
        author=int(GHOST),
        content="Gare de test",
        attachments=[FakeAttachment("gare.nbt", structure())],
    )
    reply = asyncio.run(watch.on_message(starter))
    assert reply.startswith("Ajouté à la galerie du site")
    assert _ghosts(fenv) == {(GHOST, "Joueur")}


def test_the_forum_import_setting():
    base = {
        "DISCORD_BOT_TOKEN": "t",
        "DISCORD_GUILD_ID": GUILD,
        "AIDE_BOT_API_KEY": "k",
    }
    got = load_config(base).forum_import
    assert got is False
    got = load_config({**base, "DISCORD_FORUM_IMPORT": "1"}).forum_import
    assert got is True
    with pytest.raises(ConfigError):
        load_config({**base, "DISCORD_FORUM_IMPORT": "peut-être"})


def test_signing_up_with_discord_takes_back_the_ghost_s_history(lenv, monkeypatch):
    sid = lenv.message(author_id=ALICE_DISCORD.discord_id, thread_owner_id=None)[
        "schematic_id"
    ]
    s = lenv.Session()
    s.query(DiscordAccount).delete()
    s.commit()
    s.close()
    monkeypatch.setattr(settings, "DISCORD_GUILD_ID", GUILD)
    monkeypatch.setattr(discord_oauth, "is_guild_member", lambda account: True)
    auth.register_limiter.clear()
    r = _login(lenv, code="alice")
    assert r.headers["location"] == "/inscription/discord", r.headers["location"]
    r = lenv.web.post("/auth/discord/signup", json={"username": "fantome"})
    assert r.status_code == 201, r.text
    assert _ghosts(lenv) == set()
    got = _get(lenv, sid).json()
    assert got["author_name"] == "fantome" and got["author_discord_only"] is False
