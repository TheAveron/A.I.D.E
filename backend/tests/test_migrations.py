"""The chain of Alembic migrations."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parent.parent


def test_migrations_have_a_single_head():
    # Two pull requests that each add the "next" migration leave two heads,
    # and `alembic upgrade head` then refuses to run on deployment
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    heads = ScriptDirectory.from_config(config).get_heads()
    assert len(heads) == 1, f"Several migration heads: {heads}"
