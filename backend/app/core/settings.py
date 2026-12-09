import os
import warnings
from pathlib import Path

from dotenv import load_dotenv

env_path = Path(__file__).parent.parent / "config" / ".env"
load_dotenv(env_path)

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("No SECRET_KEY environment variable set")

if len(SECRET_KEY) < 32:
    # HS256 tokens are only as safe as this key: anybody who guesses it can sign a token for any user, admins included.
    warnings.warn(
        "SECRET_KEY is shorter than 32 characters; use a long random value "
        "(e.g. python -c 'import secrets; print(secrets.token_urlsafe(48))')",
        stacklevel=2,
    )

ENV = os.getenv("ENV", "development")

if ENV == "development":
    ORIGINS = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

else:
    ORIGINS = []

# Where the schematics (.nbt files and preview images) are stored. Outside of
# the repository in production, e.g. SCHEMATICS_DIR=/var/lib/aide/schematics
SCHEMATICS_DIR = Path(
    os.getenv("SCHEMATICS_DIR")
    or Path(__file__).resolve().parent.parent.parent / "uploads" / "schematics"
)

# Logging in with Discord (OAuth2, see the README, "Bot Discord"). The public
# address of the site gives Discord's redirect address; it must be HTTPS,
# except on the developer's machine (http://localhost:5173).
SITE_URL = (
    os.getenv("AIDE_SITE_URL") or "https://cubecrusader.serveminecraft.net"
).rstrip("/")
DISCORD_CLIENT_ID = (os.getenv("DISCORD_CLIENT_ID") or "").strip()
DISCORD_CLIENT_SECRET = (os.getenv("DISCORD_CLIENT_SECRET") or "").strip()
# Shared with the bot: creating an account with Discord asks Discord, with the
# bot's token, whether the person is a member of the server
DISCORD_BOT_TOKEN = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
DISCORD_GUILD_ID = (os.getenv("DISCORD_GUILD_ID") or "").strip()


def discord_login_enabled() -> bool:
    """Whether the site offers to link an account and log in with Discord."""
    if not (DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET):
        return False
    # Without HTTPS the code Discord sends back would travel in the clear;
    # plain HTTP only for a site on the developer's own machine
    return SITE_URL.startswith("https://") or SITE_URL.startswith(
        ("http://localhost:", "http://127.0.0.1:")
    )


def discord_signup_enabled() -> bool:
    """Whether a member of the Discord server can create an account with it."""
    return (
        discord_login_enabled()
        and bool(DISCORD_BOT_TOKEN)
        and DISCORD_GUILD_ID.isdigit()
    )
