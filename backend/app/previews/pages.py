"""What each page of the site shows when its link is shared (Discord...).

The pages are those of frontend/src/routes.ts: a path that is none of them has
no preview (and a crawler gets the 404 of unknown paths).

Link previews are built by the crawlers of Discord and of other sites,
wherever the link is pasted, and anybody who has the link can read them. So a
preview only shows what the API gives to a visitor who is not logged in; a
page reserved to members shows its kind and its title, nothing more.
"""

import re
from collections.abc import Callable, Mapping
from typing import Optional
from urllib.parse import urlencode

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..api import documentation
from ..core.share_preview import (DIMENSION_LABELS, SITE_NAME, Preview,
                                  clean_name, coordinate, dimension_of,
                                  map_preview)
from ..crud import discord as discord_crud
from ..crud import line_notice as line_notice_crud
from ..database.models import (Faction, Line, LineStop, Schematic, Station,
                               Train, User)
from ..misc import LineStatus
from . import map_image

# The logo of the server (frontend/public/images/partage/logo.png)
LOGO = "/images/partage/logo.png"
LOGO_SIZE = (256, 256)

DESCRIPTION_MAX = 200
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^\d{1,9}$")

MEMBERS_ONLY = "Réservé aux membres du site."

# Pages without data of their own: their title and description
STATIC_PAGES: dict[str, tuple[str, str]] = {
    "": (
        SITE_NAME,
        "Le site de l'économie du serveur Minecraft Cube Crusader : carte, "
        "marché, factions et réseau ferré.",
    ),
    "login": ("Connexion", "Se connecter au site du serveur Cube Crusader."),
    "register": (
        "Inscription",
        "Créer un compte sur le site du serveur Cube Crusader.",
    ),
    "connexion/discord": ("Connexion avec Discord", "Se connecter avec Discord."),
    "inscription/discord": (
        "Inscription avec Discord",
        "Créer un compte avec Discord.",
    ),
    "network": (
        "Plan du réseau ferré",
        "Les lignes et les gares du réseau ferré du serveur Cube Crusader.",
    ),
    "evenements": (
        "Événements",
        "Les événements à venir sur le serveur Cube Crusader.",
    ),
    "documentation": (
        "Documentation",
        "Les règles et les guides du serveur Cube Crusader.",
    ),
    "documentation/AgeOfSteam": (
        "Documentation Age of Steam",
        "Les règles et les guides de la saison Age of Steam.",
    ),
    "codes-adresse": (
        "Codes d'adresse",
        "Le registre des codes d'adresse de colis : à qui est chaque code "
        "(06-…) sur le serveur Cube Crusader.",
    ),
    "archives": ("Archives", "Les cartes et les documents des anciens serveurs."),
    "archives/documentation/CubeCrusaders": (
        "Archives : documentation",
        "Les documents des anciens serveurs Cube Crusader.",
    ),
    "mentions-legales": ("Mentions légales", "Les mentions légales du site."),
    "confidentialite": (
        "Confidentialité",
        "Les données que le site garde, et pourquoi.",
    ),
    # Reserved to members
    "contribuer": ("Contribuer", MEMBERS_ONLY),
    "factions": ("Factions", "Les factions du serveur Cube Crusader. " + MEMBERS_ONLY),
    "profile": ("Mon profil", MEMBERS_ONLY),
    "parametres": ("Paramètres", MEMBERS_ONLY),
    "offers": ("Marché", "Les offres d'achat et de vente. " + MEMBERS_ONLY),
    "transactions": ("Transactions", MEMBERS_ONLY),
    "notifications": ("Notifications", MEMBERS_ONLY),
    "trains": ("Trains", "Les trains du réseau ferré. " + MEMBERS_ONLY),
    "trains/new": ("Nouveau train", MEMBERS_ONLY),
    "lines": ("Lignes", "Les lignes du réseau ferré. " + MEMBERS_ONLY),
    "stations": ("Gares", "Les gares du réseau ferré. " + MEMBERS_ONLY),
    "schematiques": (
        "Schematics",
        "Les constructions partagées par les joueurs. " + MEMBERS_ONLY,
    ),
    "schematiques/nouveau": ("Nouveau schematic", MEMBERS_ONLY),
    "admin": ("Administration", MEMBERS_ONLY),
}

_MARKDOWN_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_MARKDOWN_MARKS = re.compile(r"[*_`~>|]+")
_SPACES = re.compile(r"\s+")


def excerpt(text: Optional[str], limit: int = DESCRIPTION_MAX) -> str:
    """The first paragraph of a markdown text, as plain text, cut at a word."""
    if not text:
        return ""
    paragraph = ""
    for block in re.split(r"\n\s*\n", text):
        lines = [
            line
            for line in block.strip().splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if lines:
            paragraph = " ".join(lines)
            break
    paragraph = _MARKDOWN_LINK.sub(r"\1", paragraph)
    paragraph = _MARKDOWN_MARKS.sub("", paragraph)
    # Lists: "- item" keeps its words only
    paragraph = re.sub(r"(^|\s)[-+]\s", r"\1", paragraph)
    paragraph = _SPACES.sub(" ", paragraph).strip()
    if len(paragraph) <= limit:
        return paragraph
    cut = paragraph[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:.")
    return cut + "…"


def _color(value: Optional[str]) -> Optional[str]:
    return value if value and _COLOR.match(value) else None


def _with_logo(preview: Preview) -> Preview:
    if preview.image is None:
        preview.image = LOGO
        preview.image_size = LOGO_SIZE
    return preview


# --- Pages with data ---------------------------------------------------------


def _map(params: Mapping[str, str], make_image: bool) -> Preview:
    title, description = map_preview(params)
    x = coordinate(params.get("x"))
    z = coordinate(params.get("z"))
    if x is None or z is None:
        return Preview(title, description, url="/actual")
    dimension = dimension_of(params)
    zoom = coordinate(params.get("zoom"))
    if zoom is not None and not 0 <= zoom <= 30:
        zoom = None
    query: dict[str, str | int] = {}
    if dimension != "overworld":
        query["dim"] = dimension
    query.update(x=x, z=z)
    if zoom is not None:
        query["zoom"] = zoom
    name = clean_name(params.get("nom"))
    if name:
        query["nom"] = name
    preview = Preview(title, description, url="/actual?" + urlencode(query))
    image = map_image.image_url(dimension, x, z, zoom, make=make_image)
    if image:
        preview.image = image
        preview.image_size = (map_image.WIDTH, map_image.HEIGHT)
        preview.large_image = True
    return preview


def _live_faction(db: Session, faction_id: str) -> Optional[Faction]:
    """A faction whose name and description may be shown: approved (a new
    faction is not yet vouched for by the staff) and not closed."""
    if not _ID.match(faction_id):
        return None
    faction = db.get(Faction, int(faction_id))
    if faction is None or faction.deleted_at is not None or not faction.is_approved:
        return None
    return faction


def _faction(db: Session, faction_id: str) -> Preview:
    url = f"/faction/{faction_id}"
    faction = _live_faction(db, faction_id)
    if faction is None:
        return Preview("Faction", "Une faction du serveur Cube Crusader.", url=url)
    members = db.query(User).filter(User.faction_id == faction.faction_id).count()
    plural = "s" if members > 1 else ""
    description = (
        excerpt(faction.description) or "Une faction du serveur Cube Crusader."
    )
    preview = Preview(
        faction.name,
        f"{description} · {members} membre{plural}",
        url=url,
        color=_color(faction.color) or Preview.color,
    )
    if faction.emblem_token:
        preview.image = (
            f"/factions/emblem/{faction.faction_id}?v={faction.emblem_token}"
        )
    return preview


def _faction_document(db: Session, faction_id: str, doc_name: str) -> Preview:
    url = f"/faction/{faction_id}/documents/{doc_name}"
    generic = Preview("Document de faction", "Un document d'une faction.", url=url)
    faction = _live_faction(db, faction_id)
    if faction is None:
        return generic
    try:
        folder = documentation._faction_folder(db, faction.faction_id)
        path = documentation._document_path(
            *documentation.FACTION_DOCS, folder.name, doc_name=doc_name
        )
        text = path.read_text(encoding="utf-8")
    except (HTTPException, OSError, UnicodeDecodeError):
        return generic
    title, body = documentation._split_title(text, path.stem)
    return Preview(
        title,
        excerpt(body) or f"Un document de {faction.name}.",
        url=f"/faction/{faction.faction_id}/documents/{path.stem}",
        color=_color(faction.color) or Preview.color,
    )


def _aos_document(doc_name: str) -> Optional[Preview]:
    try:
        path = documentation._document_path(
            documentation.CURRENT_DOCS_FOLDER, doc_name=doc_name
        )
        text = path.read_text(encoding="utf-8")
    except (HTTPException, OSError, UnicodeDecodeError):
        return None
    title, body = documentation._split_title(text, path.stem)
    return Preview(
        title,
        excerpt(body) or "La documentation de la saison Age of Steam.",
        url=f"/documentation/AgeOfSteam/{path.stem}",
    )


def _line_status(line: Line) -> str:
    worst = LineStatus.NORMAL
    order = list(LineStatus)
    for notice in line.notices:
        if line_notice_crud.is_active(notice):
            status = LineStatus(notice.status)
            if order.index(status) > order.index(worst):
                worst = status
    return {
        LineStatus.NORMAL: "Trafic normal",
        LineStatus.DISRUPTED: "Trafic perturbé",
        LineStatus.WORKS: "Travaux",
        LineStatus.CLOSED: "Ligne fermée",
    }[worst]


def _line(db: Session, code: str) -> Preview:
    url = f"/line/{code}"
    line = db.query(Line).filter(Line.code == code.upper()).one_or_none()
    if line is None:
        return Preview("Ligne", "Une ligne du réseau ferré.", url=url)
    stations = [stop.station.name for stop in line.stops if stop.station]
    parts = []
    if len(stations) >= 2:
        parts.append(f"{stations[0]} ↔ {stations[-1]}")
    if stations:
        parts.append(f"{len(stations)} gare{'s' if len(stations) > 1 else ''}")
    parts.append(_line_status(line))
    description = " · ".join(parts)
    if line.description:
        description = f"{description}. {excerpt(line.description, 120)}"
    title = f"Ligne {line.code}" + (f" · {line.name}" if line.name else "")
    return Preview(
        title,
        description,
        url=f"/line/{line.code}",
        color=_color(line.color) or Preview.color,
    )


def _station(db: Session, station_id: str) -> Preview:
    url = f"/station/{station_id}"
    station = db.get(Station, int(station_id)) if _ID.match(station_id) else None
    if station is None:
        return Preview("Gare", "Une gare du réseau ferré.", url=url)
    codes = sorted(
        code
        for (code,) in db.query(Line.code)
        .join(LineStop, LineStop.line_id == Line.line_id)
        .filter(LineStop.station_id == station.station_id)
        .distinct()
    )
    dimension = DIMENSION_LABELS.get(station.dimension, station.dimension)
    description = f"Gare · X {station.x}, Z {station.z} ({dimension})"
    if codes:
        label = "Ligne" if len(codes) == 1 else "Lignes"
        description += f" · {label} {', '.join(codes)}"
    if station.description:
        description += f". {excerpt(station.description, 120)}"
    return Preview(station.name, description, url=url)


def _train(db: Session, train_id: str) -> Preview:
    url = f"/train/{train_id}"
    train = db.get(Train, int(train_id)) if _ID.match(train_id) else None
    if train is None:
        return Preview("Train", "Un train du réseau ferré.", url=url)
    description = f"Train de la ligne {train.line.code}"
    if train.owner_name:
        description += f" · {train.owner_name}"
    if train.retired_at is not None:
        description += " · Retiré du service"
    return Preview(
        train.display_name,
        description,
        url=url,
        color=_color(train.line.color) or Preview.color,
    )


def _user(db: Session, user_id: str) -> Preview:
    url = f"/user/{user_id}"
    user = db.get(User, int(user_id)) if _ID.match(user_id) else None
    if user is None:
        return Preview("Joueur", "Un joueur du serveur Cube Crusader.", url=url)
    faction = user.faction
    if faction is not None and faction.deleted_at is None and faction.is_approved:
        return Preview(
            user.username,
            f"Joueur de la faction {faction.name}.",
            url=url,
            color=_color(faction.color) or Preview.color,
        )
    return Preview(user.username, "Joueur du serveur Cube Crusader.", url=url)


def _schematic(db: Session, schematic_id: str) -> Preview:
    """Reserved to members: its title only, and where it is discussed."""
    url = f"/schematique/{schematic_id}"
    schematic = (
        db.get(Schematic, int(schematic_id)) if _ID.match(schematic_id) else None
    )
    if schematic is None:
        return Preview("Schematic", MEMBERS_ONLY, url=url)
    description = MEMBERS_ONLY
    thread = discord_crud.thread_url(db, f"schematic:{schematic.schematic_id}")
    if thread:
        description += f" Discussion sur Discord : {thread}"
    return Preview(f"Schematic : {schematic.title}", description, url=url)


# --- Routing -------------------------------------------------------------------

# path (without its first and last "/") -> its preview. `db` opens a session.
Resolver = Callable[
    [list[str], Mapping[str, str], Callable[[], Session], bool], Optional[Preview]
]


def _with_db(handler: Callable[[Session, str], Preview]) -> Resolver:
    def resolve(parts, params, db_factory, make_image):
        db = db_factory()
        try:
            return handler(db, parts[1])
        finally:
            db.close()

    return resolve


def _faction_route(parts, params, db_factory, make_image):
    db = db_factory()
    try:
        if len(parts) == 4 and parts[2] == "documents" and parts[3] != "new":
            return _faction_document(db, parts[1], parts[3])
        return _faction(db, parts[1])
    finally:
        db.close()


def _static(title: str, description: str, url: str) -> Resolver:
    return lambda parts, params, db_factory, make_image: Preview(
        title, description, url=url
    )


# Pages with a parameter: (pattern of the path, resolver)
_DYNAMIC: list[tuple[re.Pattern[str], Resolver]] = [
    (re.compile(r"^actual$"), lambda p, params, db, make: _map(params, make)),
    (re.compile(r"^faction/[^/]+(/[^/]+)?$"), _faction_route),
    (re.compile(r"^faction/[^/]+/documents/[^/]+$"), _faction_route),
    (re.compile(r"^faction/[^/]+/documents/[^/]+/(edit|historique)$"), _faction_route),
    (re.compile(r"^line/[^/]+$"), _with_db(_line)),
    (re.compile(r"^station/[^/]+$"), _with_db(_station)),
    (re.compile(r"^train/[^/]+$"), _with_db(_train)),
    (re.compile(r"^user/[^/]+$"), _with_db(_user)),
    (re.compile(r"^schematique/[^/]+$"), _with_db(_schematic)),
    (
        re.compile(r"^documentation/AgeOfSteam/[^/]+$"),
        lambda p, params, db, make: _aos_document(p[2]),
    ),
    (
        re.compile(r"^archives/documentation/[^/]+/[^/]+(/[^/]+)?$"),
        _static(
            "Archives : documentation", "Un document d'un ancien serveur.", "/archives"
        ),
    ),
    (
        re.compile(r"^archives/maps/[^/]+$"),
        _static("Archives : carte", "La carte d'un ancien serveur.", "/archives"),
    ),
]


def _key(path: str) -> str:
    return path.strip("/")


def is_page(path: str) -> bool:
    """Whether the path is a page of the site (see frontend/src/routes.ts)."""
    key = _key(path)
    return key in STATIC_PAGES or any(p.match(key) for p, _ in _DYNAMIC)


def page_preview(
    path: str,
    params: Mapping[str, str],
    db_factory: Callable[[], Session],
    make_image: bool = False,
) -> Optional[Preview]:
    """The preview of a page, or None for a path that is no page.

    `make_image`: the map image of a position may be made now (the request
    comes from a crawler building a preview).
    """
    key = _key(path)
    if key in STATIC_PAGES:
        title, description = STATIC_PAGES[key]
        return _with_logo(Preview(title, description, url="/" + key))
    for pattern, resolver in _DYNAMIC:
        if pattern.match(key):
            preview = resolver(key.split("/"), params, db_factory, make_image)
            return _with_logo(preview) if preview is not None else None
    return None
