"""The slash commands on the site's side (app/discord_commands.py)."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import discord
import pytest
from discord import app_commands
from test_hardening import env  # noqa: F401  (pytest fixture, used by tenv)
from test_trains import tenv  # noqa: F401  (pytest fixture)

from app import discord_commands as commands
from app.api import announcements, line_notices
from app.database import (Announcement, DiscordAccount, DiscordFeedChannel,
                          DiscordOutbox, Faction, LineNotice, Offer, User)
from app.database.clock import utcnow
from app.misc import OfferStatus, OfferType
from bot import commands as bot_commands
from bot import slash

SITE = "https://aide.example"
# Discord ids of the players of tenv
ALICE, ROOT, MINA, RORY, RAILS = 501, 502, 503, 504, 505
STRANGER = 599


@pytest.fixture
def cenv(tenv):  # noqa: F811
    """tenv + lines A (Alpha's) and B + Discord accounts linked to alice
    (leader of Alpha), root (admin), mina (Alpha, manage_trains), rory
    (Alpha, no rights) and rails (train admin)."""
    for module in (announcements, line_notices):
        tenv.client.app.include_router(module.router)
    for code, owner in (("A", 1), ("B", None)):
        kw = {"owner_faction_id": owner} if owner else {}
        r = tenv.line(code, name=f"Ligne {code}", **kw)
        assert r.status_code == 201, r.text
    ids = {}
    for name, x in (("Nord", 0), ("Centre", 100), ("Est", 200), ("Sud", 300)):
        r = tenv.client.post(
            "/stations", json={"name": name, "x": x, "z": 0}, headers=tenv.h("rails")
        )
        assert r.status_code == 201, r.text
        ids[name] = r.json()["station_id"]
    for code, names in (("A", ["Nord", "Centre", "Est"]), ("B", ["Est", "Sud"])):
        r = tenv.client.put(
            f"/lines/{code}/stops",
            json={"station_ids": [ids[n] for n in names]},
            headers=tenv.h("rails"),
        )
        assert r.status_code == 200, r.text
    tenv.ids = ids
    s = tenv.Session()
    for user_id, discord_id in ((1, ALICE), (40, ROOT), (43, MINA), (44, RORY)):
        s.add(
            DiscordAccount(
                user_id=user_id,
                discord_id=str(discord_id),
                discord_username=f"d{user_id}",
            )
        )
    s.add(DiscordAccount(user_id=42, discord_id=str(RAILS), discord_username="r"))
    s.add(DiscordFeedChannel(feed="server_announcements", channel_id="7", enabled=True))
    s.add(DiscordFeedChannel(feed="line_notices", channel_id="8", enabled=True))
    s.commit()
    s.close()

    def run(function, *args):
        session = tenv.Session()
        try:
            return function(session, *args)
        finally:
            session.close()

    def notice(code="A", who="mina", **kw):
        body = {"status": "DISRUPTED", "message": "Signal failure"}
        body.update(kw)
        return tenv.client.post(
            f"/lines/{code}/notices", json=body, headers=tenv.h(who)
        )

    tenv.run = run
    tenv.notice = notice
    return tenv


def _outbox(env):
    s = env.Session()
    try:
        return [
            m.payload for m in s.query(DiscordOutbox).order_by(DiscordOutbox.outbox_id)
        ]
    finally:
        s.close()


# /carte


def test_a_map_link():
    reply = bot_commands.map_link(SITE, 120, -340, "nether", "  Ma\n base ")
    assert reply.public
    url = urlparse(reply.text)
    assert f"{url.scheme}://{url.netloc}{url.path}" == f"{SITE}/actual"
    assert parse_qs(url.query) == {
        "dim": ["nether"],
        "x": ["120"],
        "z": ["-340"],
        "nom": ["Ma base"],
    }
    # The overworld is the default: no dim
    assert bot_commands.map_link(SITE, 1, 2).text == f"{SITE}/actual?x=1&z=2"


def test_a_map_link_out_of_the_world():
    assert not bot_commands.map_link(SITE, 40_000_000, 0).public
    assert not bot_commands.map_link(SITE, 0, 0, "aether").public


# /ligne


def test_line_suggestions(cenv):
    assert cenv.run(commands.line_choices, "") == [
        ("A · Ligne A", "A"),
        ("B · Ligne B", "B"),
    ]
    assert cenv.run(commands.line_choices, "b") == [("B · Ligne B", "B")]


def test_the_state_of_a_line(cenv):
    reply = cenv.run(commands.line_state, SITE, "a")
    assert reply.public and reply.title == "🟢 A · Ligne A"
    assert reply.text == "Aucune perturbation en cours."
    assert reply.url == f"{SITE}/line/A"

    r = cenv.notice(status="WORKS", message="Rails changed")
    assert r.status_code == 201, r.text
    r = cenv.notice(status="CLOSED", message="Bridge down")
    assert r.status_code == 201, r.text
    r = cenv.notice(
        status="DISRUPTED",
        message="Later",
        starts_at=(utcnow() + timedelta(days=1)).isoformat() + "Z",
    )
    assert r.status_code == 201, r.text
    reply = cenv.run(commands.line_state, SITE, "A")
    assert reply.title == "🔴 A · Ligne A"  # the worst one
    assert "Rails changed" in reply.text and "Bridge down" in reply.text
    assert "Later" not in reply.text
    assert reply.fields[0][0] == "À venir"


def test_an_unknown_line(cenv):
    reply = cenv.run(commands.line_state, SITE, "ZZ")
    assert not reply.public and "ZZ" in reply.text


# /itineraire


def test_station_suggestions(cenv):
    names = [label for label, _ in cenv.run(commands.station_choices, "")]
    assert names[0] == "Centre (Overworld)" and len(names) == 4
    # The start of the name first, then the inside
    assert cenv.run(commands.station_choices, "e") == [
        ("Est (Overworld)", str(cenv.ids["Est"])),
        ("Centre (Overworld)", str(cenv.ids["Centre"])),
    ]


def test_a_route_between_two_stations(cenv):
    reply = cenv.run(
        commands.route_plan, SITE, str(cenv.ids["Nord"]), "sud"  # picked, typed
    )
    assert reply.public and reply.title == "Nord → Sud"
    assert reply.text.splitlines() == [
        "**1.** Ligne **A** (omnibus) : Nord → Est, 2 arrêts",
        "**2.** Ligne **B** (omnibus) : Est → Sud, 1 arrêt",
    ]
    assert reply.fields == [("Trajet", "1 correspondance, 3 arrêts, 300 blocs")]
    assert reply.url == f"{SITE}/network?de={cenv.ids['Nord']}&a={cenv.ids['Sud']}"


def test_a_route_warns_of_disruptions(cenv):
    r = cenv.notice(code="B", who="rails", status="CLOSED", message="Pont fermé")
    assert r.status_code == 201, r.text
    reply = cenv.run(commands.route_plan, SITE, "Nord", "Sud")
    assert "🔴 Fermé : Pont fermé" in reply.text


def test_route_errors(cenv):
    assert "Atlantide" in cenv.run(commands.route_plan, SITE, "Atlantide", "Sud").text
    assert "différentes" in cenv.run(commands.route_plan, SITE, "Sud", "sud").text
    r = cenv.client.post(
        "/stations", json={"name": "Isolée", "x": 5, "z": 5}, headers=cenv.h("rails")
    )
    assert r.status_code == 201, r.text
    reply = cenv.run(commands.route_plan, SITE, "Isolée", "Sud")
    assert reply.text.startswith("Aucune ligne")


# "Ouvrir sur la carte"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Ma base est en 120 64 -340", (120, -340, "overworld")),
        ("x: 120, z: -340 au nether", (120, -340, "nether")),
        ("X=5 Y=70 Z=-6", (5, -6, "overworld")),
        ("rdv 120, -340 dans l'end", (120, -340, "end")),
        ("120/-340", (120, -340, "overworld")),
        ("il est 12h30, rien à voir", None),
        ("version 1.20.4", None),
        ("", None),
    ],
)
def test_coordinates_in_a_message(text, expected):
    assert bot_commands.coordinates_in(text) == expected


def test_open_a_message_on_the_map():
    reply = bot_commands.map_link_in_message(SITE, "base en 120 64 -340")
    assert reply.public and reply.text == f"{SITE}/actual?x=120&z=-340"
    assert not bot_commands.map_link_in_message(SITE, "bonjour").public


# /faction et /profil


def test_a_faction_card(cenv):
    s = cenv.Session()
    alpha = s.get(Faction, 1)
    alpha.description = "Les premiers."
    alpha.color = "#123456"
    alpha.emblem_token = "abc"
    s.commit()
    s.close()
    assert cenv.run(commands.faction_choices, "al") == [("Alpha", "1")]
    reply = cenv.run(commands.faction_card, SITE, "1")
    assert reply.public and reply.title == "Alpha"
    assert reply.text == "Les premiers."
    assert reply.url == f"{SITE}/faction/1" and reply.color == "#123456"
    assert reply.thumbnail == f"{SITE}/factions/emblem/1?v=abc"
    fields = dict(reply.fields)
    assert fields["Chef"] == "alice"
    assert fields["Membres"] == "3"  # alice, mina and rory
    assert cenv.run(commands.faction_card, SITE, "alpha").title == "Alpha"
    assert not cenv.run(commands.faction_card, SITE, "Beta").public


def test_a_profile_card(cenv):
    s = cenv.Session()
    alice = s.get(User, 1)
    alice.mc_username = "Alice_MC"
    alice.bio = "Marchande."
    s.commit()
    s.close()
    assert cenv.run(commands.user_choices, "AL") == [("alice", "1")]
    assert cenv.run(commands.user_choices, "") == []
    assert cenv.run(commands.user_choices, "%") == []  # not a wildcard
    reply = cenv.run(commands.profile_card, SITE, STRANGER, "alice")
    assert reply.public and reply.title == "alice" and reply.text == "Marchande."
    fields = dict(reply.fields)
    assert fields["Faction"] == f"[Alpha]({SITE}/faction/1)"
    assert fields["Pseudo Minecraft (déclaré)"] == "Alice_MC"
    # By Discord member, or one's own
    assert cenv.run(commands.profile_card, SITE, STRANGER, None, ALICE).title == "alice"
    assert cenv.run(commands.profile_card, SITE, ALICE).title == "alice"
    assert "parametres" in cenv.run(commands.profile_card, SITE, STRANGER).text
    reply = cenv.run(commands.profile_card, SITE, ALICE, None, STRANGER)
    assert reply.text == "Ce membre n'a pas lié de compte du site."
    assert not cenv.run(commands.profile_card, SITE, ALICE, "personne").public


# /offres


def test_recent_offers_are_public_and_open(cenv):
    reply = cenv.run(commands.recent_offers, SITE)
    assert reply.text == "Aucune offre publique en cours."
    s = cenv.Session()
    base = dict(
        user_id=1,
        currency_id=1,
        price_per_unit=2.5,
        quantity=3,
        init_quantity=3,
        status=OfferStatus.OPEN,
    )
    s.add_all(
        [
            Offer(offer_type=OfferType.SELL, item_description="Fer", **base),
            Offer(
                offer_type=OfferType.BUY,
                item_description="Secret",
                is_private=True,
                **base,
            ),
            Offer(
                offer_type=OfferType.BUY,
                item_description="Vieux",
                expires_at=utcnow() - timedelta(hours=1),
                **base,
            ),
        ]
    )
    s.commit()
    s.close()
    reply = cenv.run(commands.recent_offers, SITE)
    assert reply.text == "**Vente** · Fer · 3 × 2.5 Diamant"
    assert not reply.public


def test_recent_offers_skip_unapproved_factions(cenv):
    s = cenv.Session()
    s.add(Faction(faction_id=9, name="Gelée", is_approved=False))
    s.commit()
    base = dict(
        currency_id=1,
        price_per_unit=1,
        quantity=1,
        init_quantity=1,
        status=OfferStatus.OPEN,
        offer_type=OfferType.SELL,
    )
    s.add_all(
        [
            Offer(item_description="Gelé", faction_id=9, **base),
            Offer(item_description="Libre", faction_id=1, **base),
        ]
    )
    s.commit()
    s.close()
    reply = cenv.run(commands.recent_offers, SITE)
    assert reply.text == "**Vente** · Libre · 1 × 1 Diamant"


# /lier


def test_link_info(cenv):
    assert "aucun compte" in cenv.run(commands.link_info, SITE, STRANGER).text
    assert "**alice**" in cenv.run(commands.link_info, SITE, ALICE).text


# /annonce


def test_announcements_need_a_linked_account(cenv):
    reply = cenv.run(commands.check_announcement, SITE, STRANGER, "faction")
    assert f"{SITE}/parametres" in reply.text
    reply = cenv.run(
        commands.post_announcement, SITE, STRANGER, "serveur", "Titre", "Texte"
    )
    assert f"{SITE}/parametres" in reply.text


def test_announcements_follow_the_rights_on_the_site(cenv):
    # rory: no right in Alpha; alice: Alpha's leader, not an admin
    assert cenv.run(commands.check_announcement, SITE, RORY, "faction")
    assert cenv.run(commands.check_announcement, SITE, ALICE, "serveur")
    assert cenv.run(commands.check_announcement, SITE, ALICE, "faction") is None
    # rails: in no faction
    reply = cenv.run(commands.check_announcement, SITE, RAILS, "faction")
    assert "aucune faction" in reply.text
    reply = cenv.run(commands.post_announcement, SITE, RORY, "faction", "T", "X")
    assert reply.text.startswith("❌")
    s = cenv.Session()
    assert s.query(Announcement).count() == 0
    s.close()


def test_a_server_announcement_from_discord(cenv):
    reply = cenv.run(
        commands.post_announcement, SITE, ROOT, "serveur", " Maintenance ", "Ce soir"
    )
    assert reply.text.startswith("✅"), reply.text
    s = cenv.Session()
    announcement = s.query(Announcement).one()
    assert (announcement.title, announcement.author_user_id) == ("Maintenance", 40)
    assert announcement.faction_id is None
    s.close()
    (payload,) = _outbox(cenv)
    # Signed with both accounts, and marked as coming from Discord
    assert payload["author"] == {
        "user_id": 40,
        "username": "root",
        "discord_id": str(ROOT),
    }
    assert payload["via"] == "discord"


def test_a_faction_announcement_from_discord(cenv):
    reply = cenv.run(commands.post_announcement, SITE, ALICE, "faction", "T", "X")
    assert reply.text.startswith("✅")
    assert reply.url == f"{SITE}/faction/1"
    s = cenv.Session()
    assert s.query(Announcement).one().faction_id == 1
    s.close()


def test_a_blank_announcement_is_refused(cenv):
    reply = cenv.run(commands.post_announcement, SITE, ROOT, "serveur", "  ", "X")
    assert reply.text.startswith("❌")


def test_announcements_from_the_site_are_not_marked(cenv):
    r = cenv.client.post(
        "/announcements",
        json={"title": "Site", "content": "x"},
        headers=cenv.h("root"),
    )
    assert r.status_code == 201, r.text
    (payload,) = _outbox(cenv)
    assert "via" not in payload


# /perturbation


def test_disruptions_need_the_rights_on_the_line(cenv):
    reply = cenv.run(
        commands.post_disruption, SITE, STRANGER, "A", "DISRUPTED", "x", None
    )
    assert f"{SITE}/parametres" in reply.text
    reply = cenv.run(commands.post_disruption, SITE, RORY, "A", "DISRUPTED", "x")
    assert reply.text.startswith("❌")
    # mina looks after Alpha's line A, not line B
    reply = cenv.run(commands.post_disruption, SITE, MINA, "B", "DISRUPTED", "x")
    assert reply.text.startswith("❌")
    reply = cenv.run(commands.post_disruption, SITE, MINA, "ZZ", "DISRUPTED", "x")
    assert "ZZ" in reply.text
    s = cenv.Session()
    assert s.query(LineNotice).count() == 0
    s.close()


def test_a_disruption_from_discord(cenv):
    reply = cenv.run(
        commands.post_disruption, SITE, MINA, "a", "WORKS", "Rails changed", 3
    )
    assert reply.text.startswith("✅"), reply.text
    s = cenv.Session()
    notice = s.query(LineNotice).one()
    assert (notice.status, notice.message, notice.author_user_id) == (
        "WORKS",
        "Rails changed",
        43,
    )
    hours = (notice.ends_at - notice.starts_at).total_seconds() / 3600
    assert 2.9 < hours < 3.1
    s.close()
    (payload,) = _outbox(cenv)
    assert payload["via"] == "discord"
    # A train admin may too (on a line of a faction: audited, like on the site)
    reply = cenv.run(commands.post_disruption, SITE, RAILS, "A", "CLOSED", "Stop")
    assert reply.text.startswith("✅"), reply.text


def test_back_to_normal(cenv):
    for message in ("Un", "Deux"):
        r = cenv.notice(message=message)
        assert r.status_code == 201, r.text
    reply = cenv.run(commands.end_disruption, SITE, RORY, "A")
    assert reply.text.startswith("❌")
    reply = cenv.run(commands.end_disruption, SITE, STRANGER, "A")
    assert f"{SITE}/parametres" in reply.text
    reply = cenv.run(commands.end_disruption, SITE, MINA, "a")
    assert reply.text.startswith("✅ Ligne A : 2 avis clos"), reply.text
    s = cenv.Session()
    assert all(n.closed_at is not None for n in s.query(LineNotice))
    s.close()
    # The "back to normal" posts say where they came from
    closed = [p for p in _outbox(cenv) if p["type"] == "line_notice_closed"]
    assert len(closed) == 2 and all(p["via"] == "discord" for p in closed)
    reply = cenv.run(commands.end_disruption, SITE, MINA, "A")
    assert "aucun avis en cours" in reply.text


def test_a_bad_status_is_refused(cenv):
    reply = cenv.run(commands.post_disruption, SITE, MINA, "A", "PARTY", "x")
    assert reply.text.startswith("❌")


# Discord's side


def test_the_commands_are_registered_on_the_server_only():
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)
    slash.SlashCommands(tree, None, SITE, 123)
    names = {c.name for c in tree.get_commands(guild=discord.Object(id=123))}
    assert names == {
        "carte",
        "ligne",
        "itineraire",
        "offres",
        "lier",
        "annonce",
        "perturbation",
        "retour-normal",
        "faction",
        "adresse",
        "profil",
        "notification",
        "alerte",
        "offre",
        "Ouvrir sur la carte",
    }
    assert tree.get_commands() == []  # nothing global


def test_replies_never_ping_anybody():
    message = slash.to_message(bot_commands.Reply("<@1> @everyone"))
    assert message["ephemeral"] is True
    mentions = message["allowed_mentions"]
    assert not (mentions.everyone or mentions.users or mentions.roles)
    message = slash.to_message(
        bot_commands.Reply(
            "x", public=True, title="T", color="#ff0000", fields=[("a", "b")]
        )
    )
    assert message["ephemeral"] is False
    assert message["embed"].color.value == 0xFF0000


def test_a_post_from_discord_is_signed_with_both_accounts():
    from bot.embeds import build_embed

    embed = build_embed(
        {
            "type": "server_announcement",
            "title": "T",
            "text": "x",
            "author": {"user_id": 40, "username": "root", "discord_id": "502"},
            "via": "discord",
        },
        SITE,
    )
    assert embed.author.name == "root"
    assert ("Par", "<@502>") in [(f.name, f.value) for f in embed.fields]
    assert embed.footer.text.endswith("publié depuis Discord")
    # A forged id never makes a mention of something else
    embed = build_embed(
        {
            "title": "T",
            "author": {"user_id": 1, "username": "a", "discord_id": "<@&1>"},
        },
        SITE,
    )
    assert [f.name for f in embed.fields] == []
