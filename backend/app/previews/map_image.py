"""The image of a position of the map, shown by Discord under a shared link.

The tiles of the uNmINeD export around the position are put together at the
zoom of the link (the geometry of frontend/src/app/utils/unmined.ts), and a pin
marks the position. The tile folders are only read, never written.

An image is made once and kept: a message posted on Discord keeps the image of
the map as it was. Its file name comes from the export (the date of its
properties file), the dimension, the position and the zoom, so the same link
shared after a new export of the map gets a new image, and the old messages
keep theirs.

Images are only made for the crawlers that build link previews, at most
PREVIEWS_PER_HOUR an hour and until PREVIEWS_MAX_MB are used on disk; the
address of an image only ever serves a file that already exists.
"""

import hashlib
import logging
import math
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from ..core import settings

logger = logging.getLogger("aide")

# Where the uNmINeD exports are (read only)
MAPS_DIR = Path(__file__).resolve().parent.parent.parent / "documents" / "maps"

# The current map, one export per dimension: same folders as
# CURRENT_MAP_VARIANTS in frontend/src/app/utils/maps.ts
DIMENSION_FOLDERS = {
    "overworld": "OAOS_zoom",
    "nether": "NAOS_zoom",
    "end": "EAOS_zoom",
}

# The size Discord (and most sites) show large: 1.91:1
WIDTH, HEIGHT = 1200, 630
TILE_SIZE = 256

# Served at /apercus/carte/<name>.webp
URL_PREFIX = "/apercus/carte/"
_NAME = re.compile(r"^[0-9a-f]{32}$")

# What is read from unmined.map.properties.js ("var UnminedMapProperties = {
# minZoom: -6, imageFormat: "jpeg", ... }"): numbers and strings only
_PROPERTY = re.compile(r'(\w+)\s*:\s*(?:"([^"\n]*)"|(-?\d+))')
_FORMAT = re.compile(r"^[a-z]{3,4}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# The pin: the colour of a shared position on the map
PIN_COLOR = (231, 76, 60, 255)


@dataclass(frozen=True)
class MapExport:
    folder: Path
    min_zoom: int
    max_zoom: int
    image_format: str
    background: tuple[int, int, int]
    # Changes with every export of the map
    stamp: int

    def world_zoom(self, link_zoom: int | None) -> int:
        """The zoom of the tiles for the zoom of a link (the view's zoom of
        the map page: 0 is the farthest). Without one, a pixel is a block."""
        zoom = 0 if link_zoom is None else self.min_zoom + link_zoom
        return max(self.min_zoom, min(self.max_zoom, zoom))

    def tile_path(self, zoom: int, x: int, y: int) -> Path:
        return (
            self.folder
            / "tiles"
            / f"zoom.{zoom}"
            / str(x // 10)
            / str(y // 10)
            / f"tile.{x}.{y}.{self.image_format}"
        )


def _hex_color(value: str) -> tuple[int, int, int]:
    return (int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16))


def load_export(dimension: str) -> MapExport | None:
    """The export of a dimension of the current map, or None if absent."""
    name = DIMENSION_FOLDERS.get(dimension)
    if name is None:
        return None
    folder = MAPS_DIR / name
    properties_file = folder / "unmined.map.properties.js"
    try:
        text = properties_file.read_text(encoding="utf-8", errors="replace")
        stamp = properties_file.stat().st_mtime_ns
    except OSError:
        return None
    values: dict[str, str] = {}
    for match in _PROPERTY.finditer(text):
        values.setdefault(match.group(1), match.group(2) or match.group(3) or "")
    try:
        min_zoom = int(values["minZoom"])
        max_zoom = int(values["maxZoom"])
    except (KeyError, ValueError):
        return None
    image_format = values.get("imageFormat", "png").lower()
    if not _FORMAT.match(image_format) or min_zoom > max_zoom:
        return None
    background = values.get("background", "")
    return MapExport(
        folder=folder,
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        image_format=image_format,
        background=_hex_color(background) if _COLOR.match(background) else (0, 0, 0),
        stamp=stamp,
    )


def _pin() -> tuple[Image.Image, tuple[int, int]]:
    """The pin, drawn four times larger then reduced (smooth edges), and the
    point of its tip in the image."""
    scale = 4
    width, height = 44, 60
    big = Image.new("RGBA", (width * scale, height * scale), (0, 0, 0, 0))
    cx = width * scale // 2
    radius = 17 * scale
    top = 3 * scale
    tip = (height - 6) * scale

    def outline(grow: int) -> list[tuple[float, float]]:
        r = radius + grow
        return [
            (cx - r * 0.82, top + radius + r * 0.55),
            (cx, tip + grow * 1.6),
            (cx + r * 0.82, top + radius + r * 0.55),
        ]

    # Shadow, white border, then the pin and its hole
    shadow = Image.new("RGBA", big.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.ellipse(
        (cx - radius, top + 2 * scale, cx + radius, top + 2 * scale + 2 * radius),
        fill=(0, 0, 0, 110),
    )
    shadow_draw.polygon(
        [(x, y + 2 * scale) for x, y in outline(0)], fill=(0, 0, 0, 110)
    )
    big = Image.alpha_composite(big, shadow.filter(ImageFilter.GaussianBlur(3 * scale)))
    draw = ImageDraw.Draw(big)
    border = 3 * scale
    draw.ellipse(
        (
            cx - radius - border,
            top - border,
            cx + radius + border,
            top + 2 * radius + border,
        ),
        fill=(255, 255, 255, 255),
    )
    draw.polygon(outline(border), fill=(255, 255, 255, 255))
    draw.ellipse((cx - radius, top, cx + radius, top + 2 * radius), fill=PIN_COLOR)
    draw.polygon(outline(0), fill=PIN_COLOR)
    hole = 6 * scale
    draw.ellipse(
        (cx - hole, top + radius - hole, cx + hole, top + radius + hole),
        fill=(255, 255, 255, 255),
    )
    small = big.resize((width, height), Image.Resampling.LANCZOS)
    return small, (width // 2, height - 6)


def render(export: MapExport, x: int, z: int, link_zoom: int | None) -> Image.Image:
    """The WIDTH x HEIGHT image around block (x, z), the pin on it."""
    zoom = export.world_zoom(link_zoom)
    # Pixels of a tile of this zoom per block (below 1: blocks per pixel)
    scale = 2.0**zoom
    # The centre of the block, in the pixels of the whole map at this zoom
    centre_x = (x + 0.5) * scale
    centre_z = (z + 0.5) * scale
    left = math.floor(centre_x - WIDTH / 2)
    top = math.floor(centre_z - HEIGHT / 2)

    image = Image.new("RGB", (WIDTH, HEIGHT), export.background)
    for tile_y in range(top // TILE_SIZE, (top + HEIGHT - 1) // TILE_SIZE + 1):
        for tile_x in range(left // TILE_SIZE, (left + WIDTH - 1) // TILE_SIZE + 1):
            path = export.tile_path(zoom, tile_x, tile_y)
            try:
                with Image.open(path) as tile:
                    tile.load()
                    piece = tile.convert("RGBA")
            except (OSError, ValueError, Image.DecompressionBombError):
                # Not explored (no tile), or a damaged one: the background
                continue
            if piece.size != (TILE_SIZE, TILE_SIZE):
                piece = piece.resize((TILE_SIZE, TILE_SIZE))
            position = (tile_x * TILE_SIZE - left, tile_y * TILE_SIZE - top)
            image.paste(piece, position, piece)

    pin, (tip_x, tip_y) = _pin()
    point = (math.floor(centre_x) - left, math.floor(centre_z) - top)
    image.paste(pin, (point[0] - tip_x, point[1] - tip_y), pin)
    return image


class _Budget:
    """How many images may still be made: per hour, and on disk."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._made: list[float] = []
        self._used: int | None = None

    def _disk_used(self, folder: Path) -> int:
        if self._used is None:
            total = 0
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if entry.is_file():
                            total += entry.stat().st_size
            except OSError:
                # No folder yet: nothing made
                total = 0
            self._used = total
        return self._used

    def allow(self, folder: Path) -> bool:
        with self._lock:
            now = time.monotonic()
            self._made = [t for t in self._made if now - t < 3600]
            if len(self._made) >= settings.PREVIEWS_PER_HOUR:
                return False
            if self._disk_used(folder) >= settings.PREVIEWS_MAX_MB * 1024 * 1024:
                return False
            self._made.append(now)
            return True

    def add(self, size: int) -> None:
        with self._lock:
            if self._used is not None:
                self._used += size

    def reset(self) -> None:
        with self._lock:
            self._made = []
            self._used = None


budget = _Budget()


def images_dir() -> Path:
    return settings.PREVIEWS_DIR / "carte"


def image_name(export: MapExport, dimension: str, x: int, z: int, zoom: int) -> str:
    key = f"{export.folder.name}|{export.stamp}|{dimension}|{x}|{z}|{zoom}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def stored_image(name: str) -> Path | None:
    """The file of an image already made, or None (never made here)."""
    if not _NAME.match(name):
        return None
    root = os.path.realpath(images_dir())
    candidate = os.path.realpath(os.path.join(root, f"{name}.webp"))
    # Containment checked before the file system is asked about the path
    # (CodeQL's py/path-injection recognises this realpath + startswith
    # pattern as the sanitiser; the name is already 32 hex digits)
    if not candidate.startswith(root + os.sep):
        return None
    return Path(candidate) if os.path.isfile(candidate) else None


def image_url(
    dimension: str, x: int, z: int, link_zoom: int | None, *, make: bool
) -> str | None:
    """The address of the image of a position, made first if `make` and
    allowed; None when there is no image."""
    export = load_export(dimension)
    if export is None:
        return None
    zoom = export.world_zoom(link_zoom)
    name = image_name(export, dimension, x, z, zoom)
    folder = images_dir()
    path = folder / f"{name}.webp"
    if path.is_file():
        return URL_PREFIX + f"{name}.webp"
    if not make or not budget.allow(folder):
        return None
    try:
        image = render(export, x, z, link_zoom)
        folder.mkdir(parents=True, exist_ok=True)
        # Written aside then renamed: a crawler never reads half a file, and
        # two requests for the same image both end with a whole one
        temporary = folder / f"{name}.{os.getpid()}.{threading.get_ident()}.tmp"
        image.save(temporary, "WEBP", quality=75, method=6)
        os.replace(temporary, path)
    except OSError:
        logger.exception("Could not make the preview image of a map link")
        return None
    budget.add(path.stat().st_size)
    return URL_PREFIX + f"{name}.webp"
