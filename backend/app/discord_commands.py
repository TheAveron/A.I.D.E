"""What the bot's slash commands and buttons do on the site.

The bot has no access to the database: it calls POST /internal/bot/commands
/<name> (api/bot_internal.py) with the Discord id of the person who ran the
command, and gets back what to answer. Only the functions of COMMANDS can
be called that way.

Reading commands (/ligne, /offres, /lier, ...) answer anybody on the server.
Writing commands (/annonce, /perturbation, /offre, ...) need a site account
linked to the Discord account, and act with that account's rights on the
site: they go through the very functions the site's API runs, so the
checks, notifications, audit log and Discord posts are the same.
"""

import inspect
import urllib.parse
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timedelta, timezone
from functools import cache
from typing import Any, Callable, Optional

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import ConfigDict, ValidationError, validate_call
from sqlalchemy.orm import Session

from .api import announcements as announcements_api
from .api import join_requests as join_requests_api
from .api import line_notices as line_notices_api
from .api import network as network_api
from .api import offer as offer_api
from .api import offer_watches as offer_watches_api
from .core import settings
from .core.discord_text import plain as _plain
from .crud import address_code as crud_address
from .crud import discord as crud_discord
from .crud import line_notice as crud_notice
from .crud import notification_settings as crud_settings
from .crud import offer_watch as crud_watch
from .crud.announcement import check_can_manage
from .crud.train import can_manage_line
from .database import (AddressCode, Currency, DiscordAccount, Faction, Line,
                       Offer, OfferWatch, Role, Station, User)
from .database.clock import utcnow
from .misc import (LEADER_ROLE_NAME, FactionPermission, LineStatus,
                   OfferStatus, OfferType)
from .schemas import AnnouncementCreate, LineNoticeCreate
from .schemas.offer import OfferAccept, OfferCreate
from .schemas.offer_watch import OfferWatchCreate

OFFERS_SHOWN = 5
LINES_SUGGESTED = 25  # Discord shows 25 choices at most

STATUS_LABELS = {
    "NORMAL": "Normal",
    "DISRUPTED": "Perturbé",
    "WORKS": "Travaux",
    "CLOSED": "Fermé",
}
DIMENSION_LABELS = {"overworld": "Overworld", "nether": "Nether", "end": "End"}
STATUS_ICONS = {"NORMAL": "🟢", "DISRUPTED": "🟠", "WORKS": "🟡", "CLOSED": "🔴"}
# From best to worst: a line shows its worst notice
_SEVERITY = {s.value: i for i, s in enumerate(LineStatus)}

NOT_LINKED = (
    "Votre compte Discord n'est lié à aucun compte du site. "
    "Liez-le dans Paramètres : {site}/parametres"
)


@dataclass
class Reply:
    """What the bot answers. `public`: seen by the whole channel, else only
    by the person who ran the command."""

    text: str
    public: bool = False
    title: Optional[str] = None
    url: Optional[str] = None
    color: Optional[str] = None  # "#rrggbb"
    thumbnail: Optional[str] = None
    fields: list[tuple[str, str]] = field(default_factory=list)
    # Link buttons under the message: (label, url)
    buttons: list[tuple[str, str]] = field(default_factory=list)


def linked_user(db: Session, discord_id: int) -> Optional[User]:
    link = (
        db.query(DiscordAccount)
        .filter(DiscordAccount.discord_id == str(discord_id))
        .first()
    )
    return db.get(User, link.user_id) if link else None


def _refusal(exc: Exception) -> str:
    """A refusal of the site, in the site's language."""
    if isinstance(exc, ValidationError):
        return "❌ Valeurs refusées : vérifiez le titre, le texte et les dates."
    if isinstance(exc, HTTPException):
        if exc.status_code == 403:
            return "❌ Votre compte du site n'a pas le droit de faire cela."
        if exc.status_code == 404:
            return "❌ Introuvable sur le site."
        if exc.status_code == 422:
            return "❌ Valeurs refusées par le site."
    return "❌ Le site a refusé l'opération."


# Reading


def line_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    """(label, code) of the lines whose code or name starts with `typed`."""
    typed = typed.strip().lower()
    lines = db.query(Line).order_by(Line.code).all()
    found = [
        (f"{line.code} · {line.name}"[:100], line.code)
        for line in lines
        if not typed
        or line.code.lower().startswith(typed)
        or line.name.lower().startswith(typed)
    ]
    return found[:LINES_SUGGESTED]


def line_state(db: Session, site_url: str, code: str) -> Reply:
    line = db.query(Line).filter(Line.code == code.strip().upper()).first()
    if line is None:
        return Reply(f"❌ Aucune ligne « {code[:20]} » sur le site.")
    notices = crud_notice.list_notices(db, line)
    active = [n for n in notices if n.active]
    worst = max((n.status.value for n in active), key=_SEVERITY.get, default="NORMAL")
    reply = Reply(
        text=(
            "Aucune perturbation en cours."
            if not active
            else "\n\n".join(
                f"{STATUS_ICONS[n.status.value]} **{STATUS_LABELS[n.status.value]}**"
                f" : {n.message}"
                for n in active
            )
        ),
        public=True,
        title=f"{STATUS_ICONS[worst]} {line.code} · {line.name}",
        url=f"{site_url}/line/{line.code}",
        color=line.color,
    )
    upcoming = [n for n in notices if not n.active]
    if upcoming:
        reply.fields.append(
            (
                "À venir",
                "\n".join(
                    f"{STATUS_LABELS[n.status.value]} : <t:{_epoch(n.starts_at)}:f>"
                    for n in upcoming[:5]
                ),
            )
        )
    return reply


def _epoch(moment: datetime) -> int:
    """A UTC date of the site, for Discord's <t:...> (shown in local time)."""
    return int(moment.replace(tzinfo=timezone.utc).timestamp())


def recent_offers(db: Session, site_url: str) -> Reply:
    """The latest public offers still open."""
    now = utcnow()
    offers = (
        db.query(Offer)
        .filter(
            Offer.status == OfferStatus.OPEN,
            Offer.is_private.is_(False),
            (Offer.expires_at.is_(None)) | (Offer.expires_at > now),
            # Off the market while their faction waits for the staff's approval
            Offer.faction_id.is_(None)
            | Offer.faction_id.not_in(
                db.query(Faction.faction_id).filter(Faction.is_approved.is_not(True))
            ),
        )
        .order_by(Offer.created_at.desc(), Offer.offer_id.desc())
        .limit(OFFERS_SHOWN)
        .all()
    )
    if not offers:
        return Reply("Aucune offre publique en cours.", url=f"{site_url}/offers")
    lines = []
    for offer in offers:
        kind = "Vente" if offer.offer_type.value == "SELL" else "Achat"
        lines.append(
            f"**{kind}** · {_short(offer.item_description)} · "
            f"{offer.quantity} × {offer.price_per_unit:g} {offer.currency_name}"
        )
    return Reply(
        "\n".join(lines),
        title="Dernières offres du marché",
        url=f"{site_url}/offers",
    )


def _short(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def link_info(db: Session, site_url: str, discord_id: int) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(
            "Votre compte Discord n'est lié à aucun compte du site.\n"
            f"• Vous avez un compte : Paramètres > Compte Discord ({site_url}/parametres)\n"
            f"• Pas encore de compte : « Se connecter avec Discord » ({site_url}/login)"
        )
    return Reply(
        f"Votre compte Discord est lié au compte du site **{user.username}**. "
        "Les commandes /annonce et /perturbation agissent avec ses droits."
    )


def station_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    """(label, station id) of the stations whose name holds `typed`."""
    typed = typed.strip().lower()
    stations = db.query(Station).order_by(Station.name).all()
    starts = [s for s in stations if s.name.lower().startswith(typed)]
    inside = [s for s in stations if typed in s.name.lower() and s not in starts]
    return [
        (
            f"{s.name} ({DIMENSION_LABELS.get(s.dimension, s.dimension)})"[:100],
            str(s.station_id),
        )
        for s in (starts + inside)[:LINES_SUGGESTED]
    ]


def _station_id(db: Session, value: str) -> Optional[int]:
    """A station picked in the list (its id) or typed by name."""
    value = value.strip()
    if value.isdigit() and db.get(Station, int(value)) is not None:
        return int(value)
    found = db.query(Station).filter(Station.name.ilike(value)).all()
    return found[0].station_id if len(found) == 1 else None


def route_plan(db: Session, site_url: str, origin: str, destination: str) -> Reply:
    """The route planner of the site (/network), for the whole channel."""
    start, end = _station_id(db, origin), _station_id(db, destination)
    if start is None or end is None:
        missing = origin if start is None else destination
        return Reply(
            f"❌ Gare « {missing[:60]} » introuvable : choisissez-la dans la liste."
        )
    if start == end:
        return Reply("❌ Choisissez deux gares différentes.")
    route = network_api.plan_route(origin=start, destination=end, db=db)
    url = f"{site_url}/network?{urllib.parse.urlencode({'de': start, 'a': end})}"
    title = f"{route.from_station.name} → {route.to_station.name}"
    if not route.found:
        return Reply(
            "Aucune ligne ne relie ces deux gares pour l'instant.",
            public=True,
            title=title,
            url=url,
        )
    lines = []
    for i, step in enumerate(route.steps, start=1):
        service = "express" if step.service.value == "E" else "omnibus"
        stops = f"{step.stops} arrêt" + ("s" if step.stops > 1 else "")
        text = (
            f"**{i}.** Ligne **{step.line_code}** ({service}) : "
            f"{step.from_station.name} → {step.to_station.name}, {stops}"
        )
        if step.line_status is not None and step.line_status.value != "NORMAL":
            label = STATUS_LABELS[step.line_status.value]
            text += f"\n{STATUS_ICONS[step.line_status.value]} {label}"
            if step.line_message:
                text += f" : {_short(step.line_message, 150)}"
        lines.append(text)
    changes = route.transfers
    summary = (
        "Sans correspondance"
        if changes == 0
        else f"{changes} correspondance" + ("s" if changes > 1 else "")
    )
    reply = Reply("\n".join(lines), public=True, title=title, url=url)
    reply.fields.append(
        ("Trajet", f"{summary}, {route.stops} arrêts, {route.distance:.0f} blocs")
    )
    return reply


def faction_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    typed = typed.strip().lower()
    factions = (
        db.query(Faction)
        .filter(Faction.deleted_at.is_(None))
        .order_by(Faction.name)
        .all()
    )
    starts = [f for f in factions if f.name.lower().startswith(typed)]
    inside = [f for f in factions if typed in f.name.lower() and f not in starts]
    return [(f.name[:100], str(f.faction_id)) for f in (starts + inside)][
        :LINES_SUGGESTED
    ]


def faction_card(db: Session, site_url: str, value: str) -> Reply:
    """The public card of a faction (what its page shows to anybody)."""
    value = value.strip()
    faction = None
    if value.isdigit():
        faction = db.get(Faction, int(value))
    if faction is None:
        faction = db.query(Faction).filter(Faction.name.ilike(value)).first()
    if faction is None or faction.deleted_at is not None:
        return Reply(f"❌ Aucune faction « {value[:60]} ».")
    members = db.query(User).filter(User.faction_id == faction.faction_id).count()
    leader = (
        db.query(User)
        .join(Role, Role.role_id == User.role_id)
        .filter(
            User.faction_id == faction.faction_id,
            Role.faction_id == faction.faction_id,
            Role.name == LEADER_ROLE_NAME,
        )
        .first()
    )
    reply = Reply(
        _short(faction.description or "", 600),
        public=True,
        title=faction.name,
        url=f"{site_url}/faction/{faction.faction_id}",
        color=faction.color,
    )
    if faction.emblem_token:
        reply.thumbnail = (
            f"{site_url}/factions/emblem/{faction.faction_id}?v={faction.emblem_token}"
        )
    reply.fields.append(("Membres", str(members)))
    if leader is not None:
        reply.fields.append(("Chef", leader.username))
    if not faction.is_approved:
        reply.fields.append(("Statut", "En attente d'approbation"))
    return reply


def address_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    """(label, code) of the codes in use whose code, holder or place
    matches `typed`."""
    code = crud_address.code_of_address(typed)
    entries = crud_address.list_codes(db)
    if code is not None:
        found = [e for e in entries if e.code == code]
    elif not typed.strip():
        found = entries  # the field just opened: the first codes
    else:
        found = [e for e in entries if crud_address.matches(e, typed)]
    return [
        (f"{e.code} · {crud_address.describe(e)}"[:100], e.code)
        for e in found[:LINES_SUGGESTED]
    ]


def _address_card(site_url: str, entry: AddressCode) -> Reply:
    reply = Reply(
        f"Les adresses de colis commencent par **{entry.code}-**.",
        public=True,
        title=f"Code d'adresse {entry.code} · {entry.holder or '?'}"[:256],
        url=f"{site_url}/codes-adresse?q={entry.code}",
    )
    reply.fields.append(("Titulaire", entry.holder or "?"))
    if entry.place_label:
        kind = "Projet" if entry.place_kind == "project" else "Territoire"
        place = f"{kind} {entry.place_label}"
        if entry.place_lost:
            place += " (supprimé de la carte)"
        reply.fields.append(("Lieu", place))
    if entry.note:
        reply.fields.append(("Note", entry.note))
    position = crud_address.map_position(entry)
    if position is not None:
        dimension, x, z = position
        params = {"x": x, "z": z, "zoom": 4, "nom": entry.place_label or entry.code}
        if dimension != "overworld":
            params = {"dim": dimension, **params}
        query = urllib.parse.urlencode(params)
        reply.buttons.append(("Ouvrir sur la carte", f"{site_url}/actual?{query}"))
    return reply


def address_lookup(db: Session, site_url: str, value: str) -> Reply:
    """/adresse: a code or an address ("06", "06-mairie") gives whose it is;
    a name gives the codes of that holder or place."""
    value = value.strip()
    code = crud_address.code_of_address(value)
    if code is not None:
        entry = next(
            (e for e in crud_address.list_codes(db, True) if e.code == code), None
        )
        if entry is None:
            return Reply(f"❌ Le code {code} n'est attribué à personne.")
        if entry.retired_at is not None:
            return Reply(
                f"Le code {code} est retiré : il n'est plus utilisé, "
                "mais reste réservé."
            )
        return _address_card(site_url, entry)
    found = [e for e in crud_address.list_codes(db) if crud_address.matches(e, value)]
    if not found:
        return Reply(f"❌ Aucun code d'adresse pour « {value[:60]} ».")
    if len(found) == 1:
        return _address_card(site_url, found[0])
    lines = [f"**{e.code}** · {crud_address.describe(e)}" for e in found[:15]]
    if len(found) > 15:
        lines.append(f"… et {len(found) - 15} autres")
    return Reply(
        "\n".join(lines),
        public=True,
        title=f"Codes d'adresse : « {value[:60]} »",
        url=f"{site_url}/codes-adresse?q={urllib.parse.quote(value[:60])}",
    )


def user_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    typed = typed.strip().lower()
    if not typed:
        return []
    users = (
        db.query(User)
        .filter(User.username.ilike(f"{_escape_like(typed)}%", escape="\\"))
        .order_by(User.username)
        .limit(LINES_SUGGESTED)
        .all()
    )
    return [(u.username[:100], str(u.user_id)) for u in users]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def profile_card(
    db: Session,
    site_url: str,
    discord_id: int,
    name: Optional[str] = None,
    member_discord_id: Optional[int] = None,
) -> Reply:
    """The public profile of a player: picked by name, by their Discord
    account (if they linked it), or one's own."""
    user = None
    if name:
        name = name.strip()
        if name.isdigit():
            user = db.get(User, int(name))
        if user is None:
            user = db.query(User).filter(User.username.ilike(name)).first()
        if user is None:
            return Reply(f"❌ Aucun joueur « {name[:50]} » sur le site.")
    else:
        target = member_discord_id or discord_id
        user = linked_user(db, target)
        if user is None:
            if target == discord_id:
                return Reply(NOT_LINKED.format(site=site_url))
            return Reply("Ce membre n'a pas lié de compte du site.")
    reply = Reply(
        _short(user.bio or "", 600),
        public=True,
        title=user.username,
        url=f"{site_url}/user/{user.user_id}",
    )
    faction = db.get(Faction, user.faction_id) if user.faction_id else None
    if faction is not None and faction.deleted_at is None:
        reply.color = faction.color
        reply.fields.append(
            (
                "Faction",
                f"[{_plain(faction.name)}]({site_url}/faction/{faction.faction_id})",
            )
        )
    if user.mc_username:
        reply.fields.append(("Pseudo Minecraft (déclaré)", user.mc_username))
    reply.fields.append(("Inscrit", f"<t:{_epoch(user.created_at)}:D>"))
    return reply


# Writing


def check_announcement(db: Session, site_url: str, discord_id: int, scope: str):
    """Before the form opens: a linked account allowed to write there.
    Returns a refusal, or None."""
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    faction_id = user.faction_id if scope == "faction" else None
    if scope == "faction" and faction_id is None:
        return Reply("❌ Votre compte du site n'est dans aucune faction.")
    try:
        check_can_manage(user, faction_id)
    except HTTPException as exc:
        return Reply(_refusal(exc))
    return None


def post_announcement(
    db: Session,
    site_url: str,
    discord_id: int,
    scope: str,
    title: str,
    content: str,
) -> Reply:
    refusal = check_announcement(db, site_url, discord_id, scope)
    if refusal:
        return refusal
    user = linked_user(db, discord_id)
    faction_id = user.faction_id if scope == "faction" else None
    token = crud_discord.published_via.set("discord")
    try:
        body = AnnouncementCreate(faction_id=faction_id, title=title, content=content)
        announcement = announcements_api.create_announcement(
            body=body, db=db, current_user=user
        )
    except (HTTPException, ValidationError) as exc:
        db.rollback()
        return Reply(_refusal(exc))
    finally:
        crud_discord.published_via.reset(token)
    path = f"/faction/{faction_id}" if faction_id else "/"
    return Reply(
        f"✅ Annonce publiée sur le site, signée {user.username} : {site_url}{path}",
        url=f"{site_url}{path}",
        title=announcement.title,
    )


def post_disruption(
    db: Session,
    site_url: str,
    discord_id: int,
    code: str,
    status: str,
    message: str,
    hours: Optional[int] = None,
) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    line = db.query(Line).filter(Line.code == code.strip().upper()).first()
    if line is None:
        return Reply(f"❌ Aucune ligne « {code[:20]} » sur le site.")
    if not can_manage_line(user, line):
        return Reply(
            "❌ Seuls un admin réseau et la faction responsable de la ligne "
            "peuvent publier un avis."
        )
    token = crud_discord.published_via.set("discord")
    try:
        body = LineNoticeCreate(
            status=status,
            message=message,
            ends_at=(
                utcnow() + timedelta(hours=hours) if hours and hours > 0 else None
            ),
        )
        line_notices_api.create_notice(
            code=line.code, notice_in=body, db=db, current_user=user
        )
    except (HTTPException, ValidationError) as exc:
        db.rollback()
        return Reply(_refusal(exc))
    finally:
        crud_discord.published_via.reset(token)
    label = STATUS_LABELS.get(status, status)
    end = f", jusqu'à <t:{_epoch(body.ends_at)}:f>" if body.ends_at else ""
    return Reply(
        f"✅ Avis publié sur la ligne {line.code} ({label}{end}) : "
        f"{site_url}/line/{line.code}"
    )


def end_disruption(db: Session, site_url: str, discord_id: int, code: str) -> Reply:
    """Close the notices of a line that apply now: back to normal."""
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    line = db.query(Line).filter(Line.code == code.strip().upper()).first()
    if line is None:
        return Reply(f"❌ Aucune ligne « {code[:20]} » sur le site.")
    if not can_manage_line(user, line):
        return Reply(
            "❌ Seuls un admin réseau et la faction responsable de la ligne "
            "peuvent clore un avis."
        )
    active = [n for n in crud_notice.list_notices(db, line) if n.active]
    if not active:
        return Reply(f"La ligne {line.code} n'a aucun avis en cours.")
    token = crud_discord.published_via.set("discord")
    try:
        for notice in active:
            line_notices_api.close_notice(
                code=line.code, notice_id=notice.notice_id, db=db, current_user=user
            )
    except HTTPException as exc:
        db.rollback()
        return Reply(_refusal(exc))
    finally:
        crud_discord.published_via.reset(token)
    count = len(active)
    closed = "1 avis clos" if count == 1 else f"{count} avis clos"
    return Reply(
        f"✅ Ligne {line.code} : {closed}, retour à la normale. {site_url}/line/{line.code}"
    )


# Notifications


ALL_KINDS = "*"


def notification_choices(typed: str) -> list[tuple[str, str]]:
    """(label, kind) of the kinds one may switch, "Toutes" first."""
    typed = typed.strip().lower()
    found = [
        (f"{k.group} · {k.label}"[:100], k.kind)
        for k in crud_settings.KINDS
        if k.optional and (not typed or typed in f"{k.group} {k.label}".lower())
    ]
    everything = [("Toutes les notifications", ALL_KINDS)]
    if typed and typed not in "toutes les notifications":
        everything = []
    return (everything + found)[:LINES_SUGGESTED]


def notification_list(db: Session, site_url: str, discord_id: int) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    lines = []
    for item in crud_settings.settings_of(db, user.user_id):
        if not item["optional"]:
            continue
        mp = "✅" if item["discord"] else "▫️"
        on_site = "✅" if item["site"] else "▫️"
        lines.append(f"{mp} MP · {on_site} site · {item['label']}")
    return Reply(
        "\n".join(lines),
        title="Vos notifications",
        url=f"{site_url}/parametres",
        fields=[
            (
                "Changer",
                "`/notification <type> <on|off>` (en message privé), "
                "`où: site` pour le site. Les avis de sécurité restent sur le site.",
            )
        ],
    )


def notification_set(
    db: Session,
    site_url: str,
    discord_id: int,
    kind: str,
    on: bool,
    where: str = "discord",
) -> Reply:
    """Switch one kind (or all) on or off, as a private message or on the site."""
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    if kind == ALL_KINDS:
        kinds = [k for k in crud_settings.KINDS if k.optional]
    else:
        known = crud_settings.BY_KIND.get(kind)
        if known is None:
            return Reply(
                "❌ Type de notification inconnu : choisissez-le dans la liste."
            )
        if not known.optional:
            return Reply(
                "❌ Les avis de sécurité arrivent toujours sur le site, jamais sur Discord."
            )
        kinds = [known]
    for k in kinds:
        if where == "site":
            crud_settings.change(db, user.user_id, k.kind, site=on)
        else:
            crud_settings.change(db, user.user_id, k.kind, discord=on)
    db.commit()
    what = "toutes les notifications" if kind == ALL_KINDS else f"« {kinds[0].label} »"
    place = "sur le site" if where == "site" else "en message privé"
    state = "activé" if on else "désactivé"
    return Reply(f"✅ {what} : {state} {place}.")


# Offer alerts

OFFER_TYPE_LABELS = {OfferType.SELL.value: "vente", OfferType.BUY.value: "achat"}


def currency_choices(db: Session, typed: str) -> list[tuple[str, str]]:
    query = db.query(Currency.name)
    if typed.strip():
        query = query.filter(Currency.name.ilike(f"%{_escape_like(typed.strip())}%"))
    return [(n, n) for (n,) in query.order_by(Currency.name).limit(LINES_SUGGESTED)]


def _alert_label(db: Session, watch: OfferWatch) -> str:
    parts = [f"« {_plain(watch.keyword)} »"]
    if watch.offer_type:
        parts.append(OFFER_TYPE_LABELS.get(watch.offer_type, watch.offer_type))
    if watch.currency_id:
        currency = db.get(Currency, watch.currency_id)
        if currency:
            parts.append(f"en {_plain(currency.name)}")
    return " · ".join(parts)


def alert_choices(db: Session, discord_id: int, typed: str) -> list[tuple[str, str]]:
    """(label, watch id) of the caller's own alerts."""
    user = linked_user(db, discord_id)
    if user is None:
        return []
    typed = typed.strip().lower()
    found = []
    for watch in crud_watch.list_watches(db, user.user_id):
        label = _alert_label(db, watch)
        if not typed or typed in label.lower():
            found.append((label[:100], str(watch.watch_id)))
    return found[:LINES_SUGGESTED]


def _dm_hint(db: Session, user: User) -> str:
    if crud_settings.wants_on_discord(db, user.user_id, "offer_watch"):
        return "Elle arrivera en message privé."
    return (
        "Elle arrivera sur le site. Pour la recevoir aussi en message privé : "
        "`/notification` « nouvelle offre », état on."
    )


def alert_list(db: Session, site_url: str, discord_id: int) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    watches = crud_watch.list_watches(db, user.user_id)
    if not watches:
        text = "Vous n'avez aucune alerte. Créez-en une avec `/alerte ajouter`."
    else:
        text = "\n".join(f"• {_alert_label(db, w)}" for w in watches)
    return Reply(
        text,
        title="Vos alertes sur les offres",
        url=f"{site_url}/offers",
        fields=[
            (
                "Fonctionnement",
                "Une nouvelle offre dont l'objet contient le mot-clé vous est "
                "signalée (une fois par heure et par alerte au plus). "
                + _dm_hint(db, user),
            )
        ],
    )


def alert_add(
    db: Session,
    site_url: str,
    discord_id: int,
    keyword: str,
    offer_type: Optional[str] = None,
    currency: Optional[str] = None,
) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    try:
        body = OfferWatchCreate(
            keyword=keyword, offer_type=offer_type, currency_name=currency or None
        )
        watch = offer_watches_api.create_watch(body=body, db=db, current_user=user)
    except ValidationError:
        db.rollback()
        return Reply("❌ Mot-clé refusé : 1 à 100 caractères.")
    except HTTPException as exc:
        db.rollback()
        detail = str(exc.detail)
        if exc.status_code == 409:
            return Reply("Vous avez déjà cette alerte.")
        if "at most" in detail:
            return Reply(
                f"❌ {crud_watch.MAX_WATCHES_PER_USER} alertes au plus : "
                "supprimez-en une avec `/alerte supprimer`."
            )
        if "currency" in detail:
            return Reply("❌ Monnaie inconnue : choisissez-la dans la liste.")
        if "keyword" in detail:
            return Reply("❌ Le mot-clé doit contenir des lettres ou des chiffres.")
        return Reply(_refusal(exc))
    return Reply(f"✅ Alerte créée : {_alert_label(db, watch)}. {_dm_hint(db, user)}")


def alert_delete(db: Session, site_url: str, discord_id: int, watch_id: str) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    watch = db.get(OfferWatch, int(watch_id)) if watch_id.isdigit() else None
    if watch is None or watch.user_id != user.user_id:
        return Reply("❌ Alerte introuvable : choisissez-la dans la liste.")
    label = _alert_label(db, watch)
    offer_watches_api.delete_watch(watch_id=watch.watch_id, db=db, current_user=user)
    return Reply(f"✅ Alerte supprimée : {label}.")


# Join requests, answered with the buttons of their message


@dataclass
class Decision:
    reply: Reply
    # What the message of the request shows once it is settled (its buttons
    # go); None: the request is still pending
    outcome: Optional[str] = None


def answer_join_request(
    db: Session, site_url: str, discord_id: int, request_id: int, accept: bool
) -> Decision:
    user = linked_user(db, discord_id)
    if user is None:
        return Decision(Reply(NOT_LINKED.format(site=site_url)))
    action = (
        join_requests_api.accept_join_request
        if accept
        else join_requests_api.refuse_join_request
    )
    try:
        request = action(request_id=request_id, db=db, current_user=user)
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 404:
            return Decision(
                Reply("Cette demande n'existe plus."), "Demande retirée par le joueur"
            )
        if exc.status_code == 409 and "already" in str(exc.detail):
            return Decision(
                Reply("Cette demande a déjà été traitée sur le site."),
                "Demande déjà traitée sur le site",
            )
        if exc.status_code == 409:
            return Decision(
                Reply("❌ Le joueur dirige maintenant une autre faction."),
                "Demande annulée : le joueur dirige une autre faction",
            )
        if exc.status_code == 403:
            return Decision(
                Reply(
                    "❌ Votre compte du site n'a pas le droit de gérer les "
                    "membres de cette faction."
                )
            )
        return Decision(Reply(_refusal(exc)))
    name = _plain(request.user.username) if request.user else "le joueur"
    if accept:
        return Decision(
            Reply(f"✅ {name} a rejoint la faction."),
            f"✅ Acceptée par <@{discord_id}>",
        )
    return Decision(
        Reply(f"Demande de {name} refusée."), f"❌ Refusée par <@{discord_id}>"
    )


# Publishing an offer: a summary first, then the "Publier" button


@dataclass
class OfferDraft:
    offer_type: str  # "SELL" | "BUY"
    item: str
    quantity: int
    price: float
    currency: str
    for_faction: bool = False
    days: Optional[int] = None


@dataclass
class OfferCheck:
    reply: Reply
    # The offer as the site would create it; None: refused
    offer: Optional[OfferCreate] = None


def _offer_body(user: User, draft: OfferDraft) -> OfferCreate:
    return OfferCreate(
        offer_type=draft.offer_type,
        item_description=" ".join(draft.item.split()),
        currency_name=draft.currency,
        price_per_unit=draft.price,
        quantity=draft.quantity,
        user_id=None if draft.for_faction else user.user_id,
        faction_id=user.faction_id if draft.for_faction else None,
        expires_at=(utcnow() + timedelta(days=draft.days)) if draft.days else None,
    )


def check_offer(db: Session, site_url: str, discord_id: int, draft: OfferDraft):
    """What would be published, with the same checks as the site, but
    nothing written: the person confirms with the button."""
    user = linked_user(db, discord_id)
    if user is None:
        return OfferCheck(Reply(NOT_LINKED.format(site=site_url)))
    if draft.for_faction:
        faction = db.get(Faction, user.faction_id) if user.faction_id else None
        if faction is None or faction.name == "Sans Faction":
            return OfferCheck(Reply("❌ Vous n'êtes dans aucune faction."))
        if not (
            user.role
            and user.role.faction_id == faction.faction_id
            and (
                user.role.name == LEADER_ROLE_NAME
                or user.role.has_permission(FactionPermission.CREATE_OFFERS.value)
            )
        ):
            return OfferCheck(
                Reply(
                    "❌ Votre rôle ne permet pas de publier des offres au nom "
                    "de la faction."
                )
            )
    if db.query(Currency).filter(Currency.name == draft.currency).first() is None:
        return OfferCheck(Reply("❌ Monnaie inconnue : choisissez-la dans la liste."))
    try:
        body = _offer_body(user, draft)
    except ValidationError:
        return OfferCheck(
            Reply("❌ Valeurs refusées : vérifiez l'objet, la quantité et le prix.")
        )
    kind = "Vente" if draft.offer_type == "SELL" else "Achat"
    owner = (
        f"la faction {_plain(db.get(Faction, user.faction_id).name)}"
        if draft.for_faction
        else f"vous ({_plain(user.username)})"
    )
    total = draft.price * draft.quantity
    fields = [
        ("Au nom de", owner),
        (
            "Prix",
            f"{draft.quantity} × {draft.price:g} {_plain(draft.currency)} "
            f"= {total:g} {_plain(draft.currency)}",
        ),
    ]
    if body.expires_at:
        fields.append(("Expire", f"<t:{_epoch(body.expires_at)}:f>"))
    return OfferCheck(
        Reply(
            f"**{kind}** · {_plain(body.item_description)}\n\n"
            "Vérifiez avant de publier : l'offre sera publique sur le marché.",
            title="Publier cette offre ?",
            url=f"{site_url}/offers",
            fields=fields,
        ),
        body,
    )


def publish_offer(
    db: Session, site_url: str, discord_id: int, draft: OfferDraft
) -> Reply:
    """Publish, through the site's own function (rights, history, alerts,
    faction journal, Discord feed)."""
    check = check_offer(db, site_url, discord_id, draft)
    if check.offer is None:
        return check.reply
    user = linked_user(db, discord_id)
    token = crud_discord.published_via.set("discord")
    try:
        offer = offer_api.create_offer(offer_in=check.offer, db=db, current_user=user)
    except HTTPException as exc:
        db.rollback()
        return Reply(_refusal(exc))
    finally:
        crud_discord.published_via.reset(token)
    return Reply(
        f"✅ Offre n° {offer.offer_id} publiée sur le marché : {site_url}/offers"
    )


# Accepting a public offer: who buys, how many, then the site's own function


@dataclass
class AcceptOptions:
    reply: Reply
    for_me: bool = False
    for_faction: bool = False
    remaining: int = 0


def _open_public_offer(db: Session, offer_id: int) -> Optional[Offer]:
    offer = db.get(Offer, offer_id)
    if (
        offer is None
        or offer.is_private
        or offer.status != OfferStatus.OPEN
        or offer.quantity <= 0
        or (offer.expires_at is not None and offer.expires_at <= utcnow())
    ):
        return None
    return offer


def _can_accept_for_faction(user: User, offer: Offer) -> bool:
    role = user.role
    faction = user.faction
    return bool(
        faction
        and faction.name != "Sans Faction"
        and role
        and role.faction_id == user.faction_id
        and offer.faction_id != user.faction_id
        and (
            role.name == LEADER_ROLE_NAME
            or role.has_permission(FactionPermission.ACCEPT_OFFERS.value)
        )
    )


def offer_to_accept(
    db: Session, site_url: str, discord_id: int, offer_id: int
) -> AcceptOptions:
    """The offer, and for whom the caller may accept it."""
    user = linked_user(db, discord_id)
    if user is None:
        return AcceptOptions(Reply(NOT_LINKED.format(site=site_url)))
    offer = _open_public_offer(db, offer_id)
    if offer is None:
        return AcceptOptions(Reply("Cette offre n'est plus disponible."))
    for_me = offer.user_id != user.user_id
    for_faction = _can_accept_for_faction(user, offer)
    if not (for_me or for_faction):
        return AcceptOptions(
            Reply("❌ Vous ne pouvez pas accepter votre propre offre.")
        )
    kind = "Vente" if offer.offer_type.value == "SELL" else "Achat"
    you = "achetez" if offer.offer_type.value == "SELL" else "vendez"
    return AcceptOptions(
        Reply(
            f"**{kind}** · {_plain(offer.item_description)}\n"
            f"{offer.quantity} disponible(s) à {offer.price_per_unit:g} "
            f"{_plain(offer.currency_name)} l'unité.\n\n"
            f"Choisissez pour qui vous {you}, puis la quantité. Rien n'est fait "
            "avant d'avoir validé la quantité.",
            title=f"Accepter l'offre n° {offer.offer_id} ?",
            url=f"{site_url}/offers",
        ),
        for_me=for_me,
        for_faction=for_faction,
        remaining=offer.quantity,
    )


def accept_offer(
    db: Session,
    site_url: str,
    discord_id: int,
    offer_id: int,
    for_faction: bool,
    quantity: str,
) -> Reply:
    user = linked_user(db, discord_id)
    if user is None:
        return Reply(NOT_LINKED.format(site=site_url))
    text = quantity.strip()
    if not text.isdigit() or int(text) <= 0:
        return Reply("❌ La quantité doit être un nombre entier positif.")
    if _open_public_offer(db, offer_id) is None:
        return Reply("Cette offre n'est plus disponible.")
    try:
        body = OfferAccept(
            buyer_user_id=None if for_faction else user.user_id,
            buyer_faction_id=user.faction_id if for_faction else None,
            quantity=int(text),
        )
        result = offer_api.accept_offer(
            offer_id=offer_id, acceptance=body, db=db, current_user=user
        )
    except ValidationError:
        return Reply("❌ Quantité refusée.")
    except HTTPException as exc:
        db.rollback()
        detail = str(exc.detail)
        if "Not enough quantity" in detail:
            return Reply("❌ Il n'en reste pas autant : relancez avec moins.")
        if "not available" in detail or exc.status_code == 404:
            return Reply("Cette offre n'est plus disponible.")
        if "own" in detail:
            return Reply("❌ Vous ne pouvez pas accepter votre propre offre.")
        return Reply(_refusal(exc))
    offer = db.get(Offer, offer_id)
    total = int(text) * offer.price_per_unit
    who = "votre faction" if for_faction else "vous"
    address = result.get("delivery_address")
    delivery = f" À livrer à {_plain(address)}." if address else ""
    return Reply(
        f"✅ Offre acceptée pour {who} : {int(text)} × {offer.price_per_unit:g} "
        f"= {total:g} {_plain(offer.currency_name)} "
        f"(transaction n° {result['transaction_id']}).{delivery} "
        f"{site_url}/transactions"
    )


# What the bot may call (POST /internal/bot/commands/<name>), and nothing
# else: no password, no admin page, no deletion of an account or a faction.
COMMANDS: dict[str, Callable[..., Any]] = {
    function.__name__: function
    for function in (
        line_choices,
        line_state,
        recent_offers,
        link_info,
        station_choices,
        route_plan,
        faction_choices,
        faction_card,
        address_choices,
        address_lookup,
        user_choices,
        profile_card,
        check_announcement,
        post_announcement,
        post_disruption,
        end_disruption,
        notification_choices,
        notification_list,
        notification_set,
        currency_choices,
        alert_choices,
        alert_list,
        alert_add,
        alert_delete,
        answer_join_request,
        check_offer,
        publish_offer,
        offer_to_accept,
        accept_offer,
    )
}

# Given by the site, never by the bot's arguments
_GIVEN = ("db", "site_url", "discord_id")


class UnknownCommand(LookupError):
    """Not a command of COMMANDS."""


class BadArguments(ValueError):
    """An argument the site gives itself, or no Discord id for a command
    that acts for somebody."""


@cache
def _checked(name: str) -> Callable[..., Any]:
    """COMMANDS[name], checking the types of its arguments (unknown ones are
    refused)."""
    return validate_call(
        COMMANDS[name], config=ConfigDict(arbitrary_types_allowed=True)
    )


def _as_data(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    return value


def run(db: Session, name: str, discord_id: Optional[int], args: dict) -> Any:
    """Run the command `name` for the Discord account `discord_id`; its
    result as JSON data. Raises UnknownCommand, BadArguments, or
    ValidationError (wrong arguments)."""
    function = COMMANDS.get(name)
    if function is None:
        raise UnknownCommand(name)
    if any(given in args for given in _GIVEN):
        raise BadArguments(name)
    parameters = inspect.signature(function).parameters
    kwargs = dict(args)
    if "db" in parameters:
        kwargs["db"] = db
    if "site_url" in parameters:
        kwargs["site_url"] = settings.SITE_URL.rstrip("/")
    if "discord_id" in parameters:
        if discord_id is None:
            raise BadArguments(name)
        kwargs["discord_id"] = discord_id
    return jsonable_encoder(_as_data(_checked(name)(**kwargs)))
