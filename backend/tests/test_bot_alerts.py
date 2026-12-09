"""/alerte: offer alerts from Discord (bot/commands.py)."""

import pytest
from test_hardening import env  # noqa: F401  (pytest fixture)

from app import discord_commands as commands
from app.api import offer
from app.crud import notification_settings as crud_settings
from app.crud.offer_watch import MAX_WATCHES_PER_USER
from app.database import Currency, DiscordAccount, Notification, OfferWatch

SITE = "https://aide.example"
ALICE, NEWBIE, STRANGER = 601, 602, 699


@pytest.fixture
def aenv(env):  # noqa: F811
    """alice (1) publishes offers; newbie (2) watches; both linked."""
    env.client.app.include_router(offer.router)
    s = env.Session()
    s.add(Currency(currency_id=2, name="Fer", total_in_circulation=0))
    for user_id, discord_id in ((1, ALICE), (2, NEWBIE)):
        s.add(
            DiscordAccount(
                user_id=user_id, discord_id=str(discord_id), discord_username="d"
            )
        )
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


def _watches(env, user_id=2):
    s = env.Session()
    out = [
        (w.keyword, w.offer_type, w.currency_id)
        for w in s.query(OfferWatch).filter_by(user_id=user_id)
    ]
    s.close()
    return out


def test_an_alert_is_made_listed_and_deleted(aenv):
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "laser", "SELL", "Fer")
    assert reply.text.startswith("✅") and "« laser » · vente · en Fer" in reply.text
    assert "/notification" in reply.text  # DMs are off: the way to switch them on
    assert _watches(aenv) == [("laser", "SELL", 2)]

    reply = aenv.run(commands.alert_list, SITE, NEWBIE)
    assert "« laser » · vente · en Fer" in reply.text

    ((label, watch_id),) = aenv.run(commands.alert_choices, NEWBIE, "las")
    assert "laser" in label
    reply = aenv.run(commands.alert_delete, SITE, NEWBIE, watch_id)
    assert reply.text.startswith("✅")
    assert _watches(aenv) == []
    reply = aenv.run(commands.alert_list, SITE, NEWBIE)
    assert "aucune alerte" in reply.text


def test_the_alert_rings_on_the_site_and_in_private(aenv):
    aenv.run(commands.alert_add, SITE, NEWBIE, "laser")
    aenv.run(commands.notification_set, SITE, NEWBIE, "offer_watch", True)
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "gun", "BUY")
    assert "message privé" in reply.text and "/notification" not in reply.text
    body = {
        "offer_type": "SELL",
        "item_description": "Laser Gun",
        "currency_name": "Diamant",
        "price_per_unit": 5,
        "quantity": 3,
        "faction_id": 1,
    }
    r = aenv.client.post("/offers/create", json=body, headers=aenv.h("alice"))
    assert r.status_code == 201, r.text
    s = aenv.Session()
    assert s.query(Notification).filter_by(user_id=2, kind="offer_watch").count() == 1
    s.close()
    from test_notification_settings import _dms

    ((channel, payload),) = _dms(aenv)
    assert channel == str(NEWBIE) and "Laser Gun" in payload["text"]


def test_refusals(aenv):
    reply = aenv.run(commands.alert_add, SITE, STRANGER, "laser")
    assert "lié" in reply.text
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "laser", None, "Plomb")
    assert "Monnaie inconnue" in reply.text
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "!!!")
    assert "lettres ou des chiffres" in reply.text
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "   ")
    assert reply.text.startswith("❌")
    aenv.run(commands.alert_add, SITE, NEWBIE, "laser")
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "LASER")
    assert "déjà" in reply.text
    for i in range(MAX_WATCHES_PER_USER - 1):
        aenv.run(commands.alert_add, SITE, NEWBIE, f"mot{chr(97 + i)}")
    reply = aenv.run(commands.alert_add, SITE, NEWBIE, "encore")
    assert f"{MAX_WATCHES_PER_USER} alertes au plus" in reply.text
    assert len(_watches(aenv)) == MAX_WATCHES_PER_USER


def test_nobody_touches_the_alerts_of_another(aenv):
    aenv.run(commands.alert_add, SITE, ALICE, "laser")
    s = aenv.Session()
    (watch_id,) = s.query(OfferWatch.watch_id).filter_by(user_id=1).one()
    s.close()
    assert aenv.run(commands.alert_choices, NEWBIE, "") == []
    reply = aenv.run(commands.alert_delete, SITE, NEWBIE, str(watch_id))
    assert "introuvable" in reply.text
    reply = aenv.run(commands.alert_delete, SITE, NEWBIE, "abc")
    assert "introuvable" in reply.text
    assert _watches(aenv, 1) == [("laser", None, None)]
    assert aenv.run(commands.alert_choices, STRANGER, "") == []


def test_currency_choices(aenv):
    names = [n for n, _ in aenv.run(commands.currency_choices, "")]
    assert "Fer" in names
    assert [n for n, _ in aenv.run(commands.currency_choices, "fe")] == ["Fer"]
    assert crud_settings.BY_KIND["offer_watch"].optional
