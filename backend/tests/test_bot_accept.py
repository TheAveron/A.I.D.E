"""Accepting a public offer from Discord (bot/commands.py)."""

from test_bot_offer import ALICE, NEWBIE, RORY, SITE, oenv  # noqa: F401

from app import discord_commands as commands
from app.database import AddressCode, DiscordOutbox, Offer, Transaction
from bot import commands as bot_commands
from bot.client import build_view


def _publish(env, who="alice", **kw):
    body = {
        "offer_type": "SELL",
        "item_description": "Fer",
        "currency_name": "Diamant",
        "price_per_unit": 2.5,
        "quantity": 10,
        "faction_id": 1,
    }
    body.update(kw)
    r = env.client.post("/offers/create", json=body, headers=env.h(who))
    assert r.status_code == 201, r.text
    return r.json()["offer_id"]


def _left(env, offer_id):
    s = env.Session()
    try:
        return s.get(Offer, offer_id).quantity
    finally:
        s.close()


def test_public_offers_carry_an_accept_button(oenv):  # noqa: F811
    offer_id = _publish(oenv)
    s = oenv.Session()
    message = s.query(DiscordOutbox).filter_by(feed="public_offers").one()
    payload = message.payload
    s.close()
    (button,) = build_view(payload).children
    assert button.custom_id == f"aide:offer:{offer_id}" and button.label == "Accepter"
    assert bot_commands.parse_offer_button(button.custom_id) == offer_id
    assert bot_commands.parse_offer_button("aide:offer:x") is None
    assert bot_commands.parse_offer_button("aide:join:1:accept") is None


def test_accepting_for_oneself(oenv):  # noqa: F811
    offer_id = _publish(oenv)
    options = oenv.run(commands.offer_to_accept, SITE, NEWBIE, offer_id)
    assert options.for_me and not options.for_faction  # newbie: no faction
    assert options.remaining == 10
    assert "10 disponible(s) à 2.5 Diamant" in options.reply.text
    assert _left(oenv, offer_id) == 10  # nothing done yet
    reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, " 4 ")
    assert reply.text.startswith("✅ Offre acceptée pour vous : 4 × 2.5 = 10 Diamant")
    assert _left(oenv, offer_id) == 6
    s = oenv.Session()
    (deal,) = s.query(Transaction).all()
    assert deal.quantity == 4
    s.close()


def test_refusals(oenv):  # noqa: F811
    offer_id = _publish(oenv)
    # The faction's own members: not for the faction, and alice's own offer
    options = oenv.run(commands.offer_to_accept, SITE, RORY, offer_id)
    assert options.for_me and not options.for_faction
    reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, "11")
    assert "Il n'en reste pas autant" in reply.text
    for bad in ("0", "-1", "abc", ""):
        reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, bad)
        assert "nombre entier" in reply.text, bad
    reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, True, "1")
    assert reply.text.startswith("❌")
    reply = oenv.run(commands.accept_offer, SITE, 899, offer_id, False, "1")
    assert "lié" in reply.text
    assert _left(oenv, offer_id) == 10
    # Everything taken: gone
    oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, "10")
    options = oenv.run(commands.offer_to_accept, SITE, NEWBIE, offer_id)
    assert "plus disponible" in options.reply.text
    assert not (options.for_me or options.for_faction)


def test_one_s_own_offer_cannot_be_accepted(oenv):  # noqa: F811
    offer_id = _publish(oenv, who="newbie", faction_id=None, user_id=2)
    options = oenv.run(commands.offer_to_accept, SITE, NEWBIE, offer_id)
    assert "propre offre" in options.reply.text
    assert not (options.for_me or options.for_faction)


def test_a_private_offer_is_never_offered(oenv):  # noqa: F811
    offer_id = _publish(oenv, allowed_user_ids=[2])
    options = oenv.run(commands.offer_to_accept, SITE, NEWBIE, offer_id)
    assert "plus disponible" in options.reply.text
    reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, "1")
    assert "plus disponible" in reply.text
    assert _left(oenv, offer_id) == 10


def test_accepting_for_one_s_faction(oenv):  # noqa: F811
    offer_id = _publish(oenv, who="newbie", faction_id=None, user_id=2)
    options = oenv.run(commands.offer_to_accept, SITE, ALICE, offer_id)
    assert options.for_me and options.for_faction  # alice leads Alpha
    reply = oenv.run(commands.accept_offer, SITE, ALICE, offer_id, True, "2")
    assert reply.text.startswith("✅ Offre acceptée pour votre faction")
    s = oenv.Session()
    (deal,) = s.query(Transaction).all()
    assert (deal.buyer_faction_id, deal.buyer_user_id, deal.quantity) == (1, None, 2)
    s.close()


def test_selling_to_a_buy_offer_shows_where_to_deliver(oenv):  # noqa: F811
    s = oenv.Session()
    s.add(AddressCode(code="07", faction_id=1))
    s.commit()
    s.close()
    offer_id = _publish(oenv, offer_type="BUY", delivery_address="07-gare")
    reply = oenv.run(commands.accept_offer, SITE, NEWBIE, offer_id, False, "1")
    assert reply.text.startswith("✅")
    assert "À livrer à 07-gare." in reply.text
