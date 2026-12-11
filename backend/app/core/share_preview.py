"""Link previews (Open Graph tags) of the pages shared on Discord.

The site is a single page app: every page is the same index.html, so a link
pasted on Discord showed the generic title of the site. Players share
positions of the current map there ("/actual?dim=nether&x=120&z=-340"): the
backend writes what the link points to into the <head> of index.html, which
Discord reads (it runs no JavaScript).

This module writes the tags; app/previews/pages.py says what each page shows.
Everything written is escaped, and what comes from the query string of a map
link is checked first (whole numbers, known dimension) or cleaned (the name,
plain text, cut to NAME_MAX characters).
"""

import html
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

SITE_NAME = "A.I.D.E · Cube Crusader"
# The green of the site
SITE_COLOR = "#5cff80"
MAP_TITLE = "Carte Age of Steam"

# Same values as the dimensions of frontend/src/app/utils/maps.ts
DIMENSION_LABELS = {"overworld": "Overworld", "nether": "Nether", "end": "End"}

# Same limit as the frontend (utils/maplink.ts)
NAME_MAX = 60

# Far beyond the world border (30 million blocks): anything else is not a
# position
_COORD_MAX = 30_000_000
_INTEGER = re.compile(r"^-?\d{1,9}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# Crawlers that build link previews: they don't always ask for HTML, but must
# get the page (and its tags) instead of a 404
_PREVIEW_BOTS = (
    "discordbot",
    "twitterbot",
    "facebookexternalhit",
    "slackbot",
    "telegrambot",
    "whatsapp",
    "linkedinbot",
    "mastodon",
    "skypeuripreview",
    "redditbot",
    "embedly",
    "iframely",
    "vkshare",
    "pinterest",
)


def is_preview_bot(user_agent: str) -> bool:
    agent = user_agent.lower()
    return any(bot in agent for bot in _PREVIEW_BOTS)


def coordinate(value: str | None) -> int | None:
    if value is None or not _INTEGER.match(value.strip()):
        return None
    number = int(value.strip())
    return number if abs(number) <= _COORD_MAX else None


def clean_name(value: str | None) -> str:
    """The name given to a position: one line of plain text, NAME_MAX long."""
    if not value:
        return ""
    text = " ".join(_CONTROL.sub(" ", value).split())
    return text[:NAME_MAX].strip()


def dimension_of(params: Mapping[str, str]) -> str:
    """The dimension of a map link: "overworld" unless a known other one."""
    value = (params.get("dim") or "overworld").lower()
    return value if value in DIMENSION_LABELS else "overworld"


def map_preview(params: Mapping[str, str]) -> tuple[str, str]:
    """Title and description of a link to the map."""
    x = coordinate(params.get("x"))
    z = coordinate(params.get("z"))
    if x is None or z is None:
        return MAP_TITLE, "La carte du serveur Minecraft Cube Crusader."
    dimension = DIMENSION_LABELS[dimension_of(params)]
    position = f"X {x}, Z {z} ({dimension})"
    name = clean_name(params.get("nom"))
    if name:
        return f"{name} · {MAP_TITLE}", f"Position partagée : {position}"
    return f"Position {position}", f"Position partagée sur la {MAP_TITLE.lower()}."


@dataclass
class Preview:
    """What a link to a page shows on Discord."""

    title: str
    description: str
    # The page's address on the site (path and query), for og:url
    url: str = "/"
    # An image of the site (its path) and its size: a large image is shown
    # under the text, any other one as a thumbnail beside it
    image: str | None = None
    image_size: tuple[int, int] | None = None
    large_image: bool = False
    # The colour of the side bar of the embed ("#rrggbb")
    color: str = SITE_COLOR
    extra: dict[str, str] = field(default_factory=dict)


def preview_tags(preview: Preview, site_url: str) -> str:
    """The <meta> tags of a preview, every value escaped."""
    values = {
        "og:type": "website",
        "og:site_name": SITE_NAME,
        "og:locale": "fr_FR",
        "og:title": preview.title,
        "og:description": preview.description,
        "og:url": site_url + preview.url,
    }
    if preview.image:
        values["og:image"] = site_url + preview.image
        if preview.image_size:
            values["og:image:width"] = str(preview.image_size[0])
            values["og:image:height"] = str(preview.image_size[1])
        values["og:image:alt"] = preview.title
    values.update(preview.extra)
    tags = [
        f'<meta property="{key}" content="{html.escape(value, quote=True)}" />'
        for key, value in values.items()
    ]
    card = "summary_large_image" if preview.image and preview.large_image else "summary"
    tags.append(f'<meta name="twitter:card" content="{card}" />')
    tags.append(
        f'<meta name="description" content="{html.escape(preview.description, quote=True)}" />'
    )
    color = preview.color if _COLOR.match(preview.color or "") else SITE_COLOR
    # The colour of the embed's side bar on Discord
    tags.append(f'<meta name="theme-color" content="{color}" />')
    return "".join(tags)


def with_tags(page: str, tags: str) -> str:
    """index.html with the tags at the end of its <head>."""
    if not tags:
        return page
    head_end = page.find("</head>")
    if head_end == -1:
        return page
    return page[:head_end] + tags + page[head_end:]
