import os
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.api import (address_codes, admin, admin_market, announcements, auth,
                     bot_internal, currencies, dashboard, discord,
                     discord_auth, documentation, events, faction, follows,
                     global_roles, health, join_requests, line_notices, lines,
                     map_overlay, network, notifications, offer, offer_history,
                     offer_watches, preferences, previews, role, schematics,
                     search, stations, stats, trains, transactions, user)
from app.core.csp import csp_headers
from app.core.errors import register_error_handlers
from app.core.logger import log_safe, setup_logger
from app.core.settings import ENV, ORIGINS, SITE_URL
from app.core.share_preview import is_preview_bot, preview_tags, with_tags
from app.database import database
from app.previews.pages import is_page, page_preview

version = "2.0.0"

# The interactive API documentation is for development: in production it would
# hand anybody a map of every route.
_PUBLIC_DOCS = ENV != "production"

app = FastAPI(
    title="A.I.D.E API",
    docs_url="/docs" if _PUBLIC_DOCS else None,
    redoc_url="/redoc" if _PUBLIC_DOCS else None,
    openapi_url="/openapi.json" if _PUBLIC_DOCS else None,
    root_path="",
    description="API for the A.I.D.E game system",
    version=version,
    openapi_tags=[
        {"name": "Factions", "description": "Operations with factions"},
        {"name": "Offers", "description": "Market offer operations"},
    ],
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Setup logging
log_path = Path("logs/aide.log")
logger = setup_logger("aide", log_path)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="A.I.D.E API",
        version=version,
        description="Complete API documentation for A.I.D.E",
        routes=app.routes,
    )

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi


# Paths a browser opens that are not pages of the React app: FastAPI's docs and
# the mounted static folders.
_NOT_SPA_PREFIXES = tuple(
    p
    for p in (
        app.docs_url,
        app.redoc_url,
        app.swagger_ui_oauth2_redirect_url,
        app.openapi_url,
        "/maps",
        "/assets",
        "/apercus",
        # Opened by the browser (to and back from Discord), answered by the API
        "/auth/discord",
        # Asked by the uptime monitor, which may accept HTML
        "/health",
    )
    if p
)


def _is_spa_excluded(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in _NOT_SPA_PREFIXES)


def _open_db():
    return database.SessionLocal()


def _preview_tags(request: Request) -> str:
    """The link preview of the page (app/previews/pages.py), or "".

    The map image of a shared position is only made for the crawlers that
    build previews. A failure leaves the page without a preview, never
    without the page.
    """
    making = is_preview_bot(request.headers.get("user-agent", ""))
    try:
        preview = page_preview(
            request.url.path, request.query_params, _open_db, make_image=making
        )
    except Exception:
        logger.exception("Could not build the link preview of a page")
        return ""
    return preview_tags(preview, SITE_URL) if preview is not None else ""


async def _index_response(
    index_path: Path, request: Request
) -> FileResponse | HTMLResponse:
    """index.html for a page opened by a browser.

    Pages such as /lines or /stations share their URL with an API route, told
    apart only by the Accept header. Without "Vary: Accept", Chromium reused
    the cached page for the API call that followed (the page then crashed on
    HTML instead of JSON). "no-cache" also makes browsers check for a new
    build instead of keeping an old index.html.
    """
    headers = {
        **csp_headers(index_path),
        "Vary": "Accept",
        "Cache-Control": "no-cache",
    }
    # Pages shared on Discord get a preview of what they show (database
    # queries, maybe an image to make: away from the event loop)
    tags = await run_in_threadpool(_preview_tags, request)
    if tags:
        page = with_tags(index_path.read_text(encoding="utf-8"), tags)
        return HTMLResponse(page, headers=headers)
    return FileResponse(index_path, headers=headers)


# Defined before log_requests so that one stays the outermost middleware and
# still logs the pages answered here.
@app.middleware("http")
async def serve_spa_pages(request: Request, call_next):
    """Answer index.html to a browser opening a page, before API routing.

    The API has no prefix, so some pages share their path with a GET route
    (/trains, /lines, /stations, /notifications...): opening or reloading them
    returned JSON. A browser asks for text/html, API clients don't (axios sends
    "application/json, text/plain, */*"), so the Accept header tells them apart.
    """
    path = request.url.path
    # HEAD as GET: a monitor or a link checker gets the page's real status
    # and headers (the server sends no body for HEAD)
    if (
        request.method in ("GET", "HEAD")
        and not _is_spa_excluded(path)
        and _built_file(path.lstrip("/")) is None
        and _is_page_request(request, path)
    ):
        index_path = frontend_dist_path / "client" / "index.html"
        if index_path.is_file():  # no frontend build (development): API only
            return await _index_response(index_path, request)
    return await call_next(request)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()

    try:
        response = await call_next(request)
    except Exception as e:
        logger.error(
            f"Exception handling request {request.method} "
            f"{log_safe(request.url.path)}: {e}"
        )
        raise

    duration = (time.time() - start_time) * 1000  # ms

    # The uptime monitor asks every minute: only a failure is worth a line
    if request.url.path == "/health" and response.status_code == 200:
        return response

    logger.info(
        f"{request.method} {log_safe(request.url.path)} - "
        f"Status: {response.status_code} - "
        f"Duration: {duration:.2f}ms"
    )

    return response


register_error_handlers(app)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(
        f"Unhandled exception: {str(exc)}",
        exc_info=True,
        extra={
            "path": log_safe(request.url.path),
            "method": request.method,
        },
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(discord_auth.router)
app.include_router(user.router)
app.include_router(faction.router)
app.include_router(role.router)
app.include_router(global_roles.router)
app.include_router(admin.router)
app.include_router(admin_market.router)
app.include_router(discord.router)
app.include_router(join_requests.router)
app.include_router(stations.router)
app.include_router(lines.router)
app.include_router(line_notices.router)
app.include_router(network.router)
app.include_router(trains.router)
app.include_router(schematics.router)
app.include_router(announcements.router)
app.include_router(events.router)
app.include_router(dashboard.router)
app.include_router(search.router)
app.include_router(offer_watches.router)
app.include_router(follows.router)
app.include_router(stats.router)
app.include_router(notifications.router)
app.include_router(preferences.router)
app.include_router(map_overlay.router)
app.include_router(address_codes.router)
app.include_router(currencies.router)
app.include_router(offer.router)
app.include_router(offer_history.router)
app.include_router(transactions.router)


maps_path = Path(__file__).parent / "documents" / "maps"
app.mount("/maps", StaticFiles(directory=maps_path, html=True), name="maps")

app.include_router(documentation.router)
app.include_router(bot_internal.router)
app.include_router(previews.router)

# Faction documents moved to documents/AgeOfSteam/factions/: bring the old
# folders there once. A failure is logged and doesn't stop the server.
try:
    documentation.migrate_legacy_folders()
except OSError:
    logger.exception("Could not move the old faction documents folders")

frontend_dist_path = Path(__file__).parent.parent / "frontend" / "build"

app.mount(
    "/assets",
    StaticFiles(directory=frontend_dist_path / "client" / "assets"),
    name="assets",
)


def _built_file(relative_path: str) -> Path | None:
    """A file of the frontend build (images/, scripts/, favicon...), or None.

    `public/` is copied to the root of the build; only /assets is mounted, so
    without this every such file would be answered with index.html.
    """
    root = os.path.realpath(frontend_dist_path / "client")
    if not relative_path:
        return None
    try:
        candidate = os.path.realpath(os.path.join(root, relative_path))
    except ValueError:  # embedded null byte
        return None
    # Containment is checked before the file system is asked anything about the path (CodeQL's py/path-injection recognises this realpath + startswith pattern as the sanitiser).
    if not candidate.startswith(root + os.sep):
        return None
    if os.path.isfile(candidate):
        return Path(candidate)
    return None


def _is_page_request(request: Request, full_path: str) -> bool:
    """Whether the request could be a browser opening a page of the React app.

    index.html is only the answer for client-side routes. A path whose last
    segment has an extension (login.aspx, .env, shell.php...) is never one, and
    neither is a request that doesn't ask for HTML: an API client (axios sends
    "application/json, text/plain, */*") or a scanner. Those get a real 404
    instead of a 200 with the SPA, which hid unknown API routes and made
    every probe of a bot look like a hit in the logs.
    """
    if "." in full_path.rsplit("/", 1)[-1]:
        return False
    # Discord and the like build their link previews from the page, whatever
    # they accept
    if is_page(full_path) and is_preview_bot(request.headers.get("user-agent", "")):
        return True
    return "text/html" in request.headers.get("accept", "")


@app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
async def root(full_path: str, request: Request):
    built_file = _built_file(full_path)
    if built_file is not None:
        return FileResponse(built_file)

    if not _is_page_request(request, full_path):
        raise HTTPException(status_code=404, detail="Not found")

    index_path = frontend_dist_path / "client" / "index.html"
    return await _index_response(index_path, request)
