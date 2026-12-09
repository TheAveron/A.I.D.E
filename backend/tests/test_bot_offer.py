"""/offre: an offer published from Discord after a summary (bot/commands.py)."""

import discord
import pytest
from discord import app_commands
from test_hardening import PW_HASH, env  # noqa: F401  (pytest fixture)

from app import discord_commands as commands
from app.api import offer
from app.database import (DiscordAccount, DiscordFeedChannel, DiscordOutbox,
                          Offer, Role, User)
from bot import slash

SITE = "https://aide.example"
ALICE, NEWBIE, RORY = 801, 802, 803


@pytest.fixture
def oenv(env):  # noqa: F811
    """alice leads Alpha; rory is in Alpha without create_offers; newbie
    has no faction. All three linked; public offers go to channel 9."""
    env.client.app.include_router(offer.router)
    s = env.Session()
    s.add(Role(role_id=51, name="Recrue", faction_id=1))
    s.commit()
    s.add(
        User(
            user_id=44,
            username="rory",
            hashed_password=PW_HASH,
            faction_id=1,
            role_id=51,
        )
    )
    s.commit()
    for user_id, discord_id in ((1, ALICE), (2, NEWBIE), (44, RORY)):
        s.add(
            DiscordAccount(
                user_id=user_id, discord_id=str(discord_id), discord_username="d"
            )
        )
    s.add(DiscordFeedChannel(feed="public_offers", channel_id="9", enabled=True))
    s.commit()
    s.close()

    def run(function, *args):
        session = env.Session()
        try:
            return function(session, *args)
        finally:
            session.close()

    env.run = run
    return env


def _draft(**kw):
    values = {
        "offer_type": "SELL",
        "item": "  Fer   brut ",
        "quantity": 64,
        "price": 0.5,
        "currency": "Diamant",
    }
    values.update(kw)
    return commands.OfferDraft(**values)


def _offers(env):
    s = env.Session()
    try:
        return [
            (o.item_description, o.user_id, o.faction_id, o.quantity, o.price_per_unit)
            for o in s.query(Offer).order_by(Offer.offer_id)
        ]
    finally:
        s.close()


def test_the_summary_writes_nothing(oenv):
    check = oenv.run(commands.check_offer, SITE, NEWBIE, _draft(days=3))
    assert check.offer is not None
    assert check.reply.title == "Publier cette offre ?"
    assert "**Vente** · Fer brut" in check.reply.text
    fields = dict(check.reply.fields)
    assert fields["Au nom de"] == "vous (newbie)"
    assert fields["Prix"] == "64 × 0.5 Diamant = 32 Diamant"
    assert fields["Expire"].startswith("<t:")
    assert _offers(oenv) == []


def test_publishing_goes_through_the_site(oenv):
    reply = oenv.run(commands.publish_offer, SITE, NEWBIE, _draft())
    assert reply.text.startswith("✅ Offre n° ")
    assert _offers(oenv) == [("Fer brut", 2, None, 64, 0.5)]
    # Public: on the market channel too, marked as coming from Discord
    s = oenv.Session()
    (message,) = s.query(DiscordOutbox).filter_by(feed="public_offers").all()
    assert message.payload["via"] == "discord"
    s.close()


def test_an_offer_of_the_faction(oenv):
    check = oenv.run(
        commands.check_offer, SITE, ALICE, _draft(for_faction=True, offer_type="BUY")
    )
    assert dict(check.reply.fields)["Au nom de"] == "la faction Alpha"
    assert "**Achat**" in check.reply.text
    oenv.run(commands.publish_offer, SITE, ALICE, _draft(for_faction=True))
    assert _offers(oenv) == [("Fer brut", None, 1, 64, 0.5)]


@pytest.mark.parametrize(
    "who, draft, refusal",
    [
        (899, _draft(), "lié"),
        (NEWBIE, _draft(for_faction=True), "aucune faction"),
        (RORY, _draft(for_faction=True), "ne permet pas"),
        (NEWBIE, _draft(currency="Plomb"), "Monnaie inconnue"),
        (NEWBIE, _draft(item="   "), "Valeurs refusées"),
        (NEWBIE, _draft(price=0), "Valeurs refusées"),
    ],
)
def test_refusals(oenv, who, draft, refusal):
    check = oenv.run(commands.check_offer, SITE, who, draft)
    assert check.offer is None and refusal in check.reply.text
    reply = oenv.run(commands.publish_offer, SITE, who, draft)
    assert refusal in reply.text
    assert _offers(oenv) == []


def test_the_command_is_registered():
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)
    slash.SlashCommands(tree, None, SITE, 123)
    names = {c.name for c in tree.get_commands(guild=discord.Object(id=123))}
    assert "offre" in names
