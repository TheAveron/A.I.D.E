"""The slash commands through the site's internal API: the bot sends the
Discord id of whoever ran the command, the site acts with the rights of the
linked account (app/discord_commands.py), and only the commands of COMMANDS
exist. The bot itself has no access to the database."""

import ast
import asyncio
from dataclasses import asdict
from pathlib import Path

import discord
import pytest
from discord import app_commands
from test_bot_commands import ALICE, MINA, RORY, STRANGER, cenv  # noqa: F401
from test_bot_offer import ALICE as OFFER_ALICE
from test_bot_offer import _draft, oenv  # noqa: F401  (pytest fixture)
from test_hardening import env  # noqa: F401  (pytest fixture, used by tenv)
from test_trains import tenv  # noqa: F401  (pytest fixture, used by cenv)

from app import discord_commands
from app.core import settings
from app.database import Announcement, Offer
from bot import commands, slash
from bot.config import KEYS, read_settings

SITE = "https://aide.example"
BOT_DIR = Path(__file__).resolve().parent.parent / "bot"


@pytest.fixture
def senv(cenv, bot_api, monkeypatch):  # noqa: F811
    """cenv, and the bot's commands wired to the internal API."""
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    client = discord.Client(intents=discord.Intents.none())
    cenv.slash = slash.SlashCommands(
        app_commands.CommandTree(client), bot_api, SITE, 123
    )
    cenv.api = bot_api
    return cenv


def _post(bot_api, name, body):
    return bot_api.client.post(
        f"/internal/bot/commands/{name}",
        json=body,
        headers={"Authorization": f"Bot {bot_api.key}"},
    )


def test_a_command_answers_through_the_api(senv):
    reply = asyncio.run(senv.slash.reply("line_state", code="A"))
    assert reply.title and "A" in reply.title
    assert reply.url.startswith(SITE)
    found = asyncio.run(senv.slash.choices("line_choices", typed=""))
    assert {c.value for c in found} >= {"A", "B"}


def test_the_site_acts_with_the_rights_of_the_linked_account(senv):
    # rory has no right to announce for Alpha: refused by the site itself
    reply = asyncio.run(
        senv.slash.reply(
            "post_announcement", RORY, scope="faction", title="T", content="Texte"
        )
    )
    assert reply.text.startswith("❌")
    # alice leads Alpha
    reply = asyncio.run(
        senv.slash.reply(
            "post_announcement", ALICE, scope="faction", title="T", content="Texte"
        )
    )
    assert reply.text.startswith("✅"), reply.text
    with senv.Session() as db:
        announcement = db.query(Announcement).one()
        assert announcement.author_user_id == 1
    # Nobody linked: told to link, nothing done
    reply = asyncio.run(senv.slash.reply("link_info", STRANGER))
    assert "parametres" in reply.text


def test_a_refusal_before_the_form(senv):
    found = asyncio.run(senv.slash.ask("check_announcement", ALICE, scope="faction"))
    assert found is None
    found = asyncio.run(senv.slash.ask("check_announcement", MINA, scope="serveur"))
    assert commands.Reply.from_api(found).text.startswith("❌")


def test_only_the_listed_commands_exist(senv):
    for name in ("linked_user", "_refusal", "run", "settings", "../users"):
        r = _post(senv.api, name, {"discord_id": str(ALICE), "args": {}})
        assert r.status_code == 404, name
    assert "linked_user" not in discord_commands.COMMANDS


@pytest.mark.parametrize(
    "body",
    [
        # What the site gives itself
        {"discord_id": str(ALICE), "args": {"discord_id": 1}},
        {"args": {"code": "A", "site_url": "https://evil.example"}},
        {"args": {"code": "A", "db": None}},
        # Unknown argument, wrong type, missing one
        {"args": {"code": "A", "admin": True}},
        {"args": {"code": 12}},
        {"args": {}},
        # Too long
        {"args": {"code": "A" * 4001}},
        # Not a Discord id
        {"discord_id": "alice", "args": {"code": "A"}},
    ],
)
def test_bad_arguments_are_refused(senv, body):
    r = _post(senv.api, "line_state", body)
    assert r.status_code == 422, r.text


def test_a_command_for_somebody_needs_their_discord_id(senv):
    r = _post(senv.api, "link_info", {"args": {}})
    assert r.status_code == 422


def test_the_commands_need_the_bot_key(senv):
    r = senv.api.client.post(
        "/internal/bot/commands/line_state",
        json={"args": {"code": "A"}},
        headers={"Authorization": "Bot wrong"},
    )
    assert r.status_code == 403


def test_when_the_site_is_down(senv):
    senv.api.down = True
    reply = asyncio.run(senv.slash.reply("line_state", code="A"))
    assert reply.text == commands.SITE_DOWN
    assert asyncio.run(senv.slash.choices("line_choices", typed="")) == []


def test_an_offer_checked_then_published(oenv, bot_api, monkeypatch):  # noqa: F811
    """The draft travels as JSON and comes back as the site's dataclass."""
    monkeypatch.setattr(settings, "SITE_URL", SITE)
    client = discord.Client(intents=discord.Intents.none())
    bot = slash.SlashCommands(app_commands.CommandTree(client), bot_api, SITE, 123)
    # The bot's draft has the fields of the site's
    draft = asdict(commands.OfferDraft(**asdict(_draft(days=3))))
    check = commands.OfferCheck.from_api(
        asyncio.run(bot.ask("check_offer", OFFER_ALICE, draft=draft))
    )
    assert check.ok, check.reply.text
    reply = asyncio.run(bot.reply("publish_offer", OFFER_ALICE, draft=draft))
    assert reply.text.startswith("✅"), reply.text
    with oenv.Session() as db:
        assert db.query(Offer).one().item_description == "Fer brut"
    # Nobody linked: nothing to publish
    check = commands.OfferCheck.from_api(
        asyncio.run(bot.ask("check_offer", STRANGER, draft=draft))
    )
    assert not check.ok


def test_the_bot_does_not_import_the_site():
    """No database, no site code: the bot only knows the internal API."""
    for path in BOT_DIR.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                root = name.split(".")[0]
                # store.py: unused since this change, kept until its removal
                # is agreed
                if path.name == "store.py":
                    continue
                assert root not in ("app", "sqlalchemy", "psycopg"), (path, name)


def test_the_bot_reads_only_its_own_settings(tmp_path, monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)
    site = tmp_path / "site.env"
    site.write_text(
        "SECRET_KEY=site-secret\nDISCORD_CLIENT_SECRET=oauth\n"
        "DISCORD_BOT_TOKEN=from-site\nDISCORD_GUILD_ID=1\n"
    )
    own = tmp_path / "bot.env"
    # Until the bot has its own file: its keys only, from the site's file
    found = read_settings(own, site)
    assert found == {"DISCORD_BOT_TOKEN": "from-site", "DISCORD_GUILD_ID": "1"}
    # Its own file, once it exists: the site's is not read any more
    own.write_text("DISCORD_BOT_TOKEN=own\nAIDE_BOT_API_KEY=k\n")
    found = read_settings(own, site)
    assert found == {"DISCORD_BOT_TOKEN": "own", "AIDE_BOT_API_KEY": "k"}
    # The environment wins
    monkeypatch.setenv("AIDE_BOT_API_KEY", "env")
    assert read_settings(own, site)["AIDE_BOT_API_KEY"] == "env"
