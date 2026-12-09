"""What the slash commands do, without Discord (client.py wires them up).

Reading commands (/carte, /ligne, /offres, /lier) answer anybody on the
server. Writing commands (/annonce, /perturbation) need a site account
linked to the Discord account, and act with that account's rights on the
site: they go through the very functions the site's API runs, so the
checks, notifications, audit log and Discord posts are the same.

Each function takes an open session and returns a Reply; the client runs
them in a thread.
"""

import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api import announcements as announcements_api
from app.api import line_notices as line_notices_api
from app.api import network as network_api
from app.crud import discord as crud_discord
from app.crud import line_notice as crud_notice
from app.crud.announcement import check_can_manage
from app.crud.train import can_manage_line
from app.database import DiscordAccount, Line, Offer, Station, User
from app.database.clock import utcnow
from app.misc import LineStatus, OfferStatus
from app.schemas import AnnouncementCreate, LineNoticeCreate

# Same as the map's own links (frontend/src/app/utils/maplink.ts)
MAP_PATH = "/actual"
DIMENSIONS = ("overworld", "nether", "end")
COORD_MAX = 30_000_000
NAME_MAX = 60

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
    fields: list[tuple[str, str]] = field(default_factory=list)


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


def map_link(
    site_url: str,
    x: int,
    z: int,
    dimension: str = "overworld",
    name: Optional[str] = None,
) -> Reply:
    """A link to a position of the map, for the whole channel."""
    if abs(x) > COORD_MAX or abs(z) > COORD_MAX:
        return Reply("❌ Coordonnées hors du monde.")
    if dimension not in DIMENSIONS:
        return Reply("❌ Dimension inconnue.")
    params: dict[str, str] = {"x": str(x), "z": str(z)}
    if dimension != "overworld":
        params = {"dim": dimension, **params}
    clean = " ".join((name or "").split())[:NAME_MAX].strip()
    if clean:
        params["nom"] = clean
    url = f"{site_url}{MAP_PATH}?{urllib.parse.urlencode(params)}"
    # The link alone: Discord shows the site's preview under it
    return Reply(url, public=True)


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
            "❌ Seuls un admin trains et la faction responsable de la ligne "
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
            "❌ Seuls un admin trains et la faction responsable de la ligne "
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
