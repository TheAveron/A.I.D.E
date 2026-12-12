"""Shared fixtures.

The tests run on PostgreSQL, like production: a dedicated database whose name
must end with "_test", emptied after every test. Its URL comes from
AIDE_TEST_DATABASE_URL, by default the database of compose.yaml:

    docker compose up -d db
    cd backend && .venv/bin/python -m pytest -q

With pytest-xdist (`-n auto`, as in the CI), each worker gets its own database
next to that one: aide_test becomes aide_gw0_test, aide_gw1_test...
"""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import close_all_sessions, sessionmaker
from sqlalchemy_utils import create_database, database_exists

from app.api import (auth, currencies, documentation, faction, global_roles,
                     lines, offer, offer_history, role, stations, trains, user)
from app.api.auth import login_limiter, register_limiter
from app.core import security
from app.core.errors import register_error_handlers
from app.core.security import create_access_token, hash_password
from app.database import (Base, Currency, CurrencyFaction, Faction, Role, User,
                          get_db)

# Same bcrypt, cheapest work factor: hashing "pw" for the fixtures and checking
# the passwords sent to /auth/login would otherwise take ~0.25 s each. Set
# before the test modules are imported, since some hash a password at import.
security.BCRYPT_ROUNDS = 4

DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://aide:aide@localhost:5433/aide_test"

# Test-only trigger: an explicit id (fixtures insert faction_id=1...) moves the
# table's sequence past it, so the next generated id doesn't collide with it.
# That is what SQLite did, and what the tests expect (the next row gets max+1).
SYNC_SEQUENCE_FUNCTION = """
CREATE OR REPLACE FUNCTION aide_test_sync_sequence() RETURNS trigger AS $$
DECLARE
    new_id bigint := (to_jsonb(NEW) ->> TG_ARGV[1])::bigint;
    last bigint;
    called boolean;
BEGIN
    EXECUTE format('SELECT last_value, is_called FROM %s', TG_ARGV[0])
        INTO last, called;
    IF new_id > last OR (NOT called AND new_id >= last) THEN
        PERFORM setval(TG_ARGV[0], new_id, true);
    END IF;
    RETURN NULL;
END
$$ LANGUAGE plpgsql
"""


@pytest.fixture(scope="session")
def pg_engine():
    url = make_url(os.getenv("AIDE_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    if not (url.database or "").endswith("_test"):
        pytest.exit(
            f"AIDE_TEST_DATABASE_URL must name a database ending with _test "
            f"(got {url.database!r}): the tests empty it.",
            returncode=4,
        )
    worker = os.getenv("PYTEST_XDIST_WORKER")
    if worker:
        # aide_test -> aide_gw0_test: still ends with _test
        url = url.set(database=f"{url.database.removesuffix('_test')}_{worker}_test")
    try:
        if not database_exists(url):
            create_database(url)
    except OperationalError as exc:
        pytest.exit(
            f"No PostgreSQL for the tests at {url.render_as_string()}: start it "
            f"with `docker compose up -d db`, or set AIDE_TEST_DATABASE_URL.\n{exc}",
            returncode=4,
        )

    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(SYNC_SEQUENCE_FUNCTION))
        for table in Base.metadata.sorted_tables:
            for column in table.primary_key.columns:
                sequence = conn.execute(
                    text("SELECT pg_get_serial_sequence(:t, :c)"),
                    {"t": f'"{table.name}"', "c": column.name},
                ).scalar()
                if sequence:
                    conn.execute(
                        text(
                            f'CREATE TRIGGER aide_test_sync_sequence AFTER INSERT ON "{table.name}" '
                            f"FOR EACH ROW EXECUTE FUNCTION "
                            f"aide_test_sync_sequence('{sequence}', '{column.name}')"
                        )
                    )
    yield engine
    engine.dispose()


# Back to the first id, like TRUNCATE ... RESTART IDENTITY: every sequence of
# the schema, in one statement.
RESTART_SEQUENCES = """
SELECT setval(format('%I.%I', schemaname, sequencename)::regclass, start_value, false)
FROM pg_sequences WHERE schemaname = current_schema()
"""


@pytest.fixture
def db_engine(pg_engine):
    """The test database, emptied once the test is over."""
    yield pg_engine
    # A session left open would hold locks that the deletes wait for.
    close_all_sessions()
    # DELETE, children first, rather than TRUNCATE: a test leaves a few rows,
    # and TRUNCATE of every table costs ~70 ms whatever they hold (a third of
    # the suite's time), DELETE about 15 ms.
    with pg_engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        conn.execute(text(RESTART_SEQUENCES))


@pytest.fixture(autouse=True)
def _fresh_login_limiter():
    """Login and registration counters are process-wide: every test starts
    from zero."""
    login_limiter.clear()
    register_limiter.clear()
    yield
    login_limiter.clear()
    register_limiter.clear()


@pytest.fixture(scope="function")
def session(db_engine):
    TestingSessionLocal = sessionmaker(bind=db_engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


class LocalApi:
    """The bot's way to the site (bot/api.py), straight into the app: the
    internal routes, from 127.0.0.1, with the bot's key. `down` makes the
    site stop answering."""

    def __init__(self, client, key):
        from bot.api import SiteWatch

        self.client = client
        self.key = key
        self.watch = SiteWatch()
        self.down = False
        self.calls = []

    async def call(self, method, path, json=None, params=None):
        import asyncio

        from bot.api import ApiRefused, ApiUnavailable

        self.calls.append((method, path))
        if self.down:
            self.watch.failed()
            raise ApiUnavailable("ConnectionRefused")
        r = await asyncio.to_thread(
            self.client.request,
            method,
            path,
            json=json,
            params=params,
            headers={"Authorization": f"Bot {self.key}"},
        )
        if r.status_code >= 500:
            self.watch.failed()
            raise ApiUnavailable(f"HTTP {r.status_code}", r.status_code)
        self.watch.succeeded()
        if r.status_code >= 400:
            raise ApiRefused(f"HTTP {r.status_code}: {r.text}", r.status_code)
        return None if r.status_code == 204 else r.json()

    async def close(self):
        pass


def internal_app(db_engine):
    """The internal API alone, on the test database."""
    from fastapi import FastAPI

    from app.api import bot_internal
    from app.core.errors import register_error_handlers
    from app.database import get_db

    Session = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(bot_internal.router)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    return app, Session


@pytest.fixture
def bot_api(db_engine):
    """A LocalApi on the test database, with a key generated for the bot."""
    from fastapi.testclient import TestClient

    from app.core.bot_auth import new_key

    app, Session = internal_app(db_engine)
    with Session() as db:
        key = new_key(db)
        db.commit()
    client = TestClient(app, client=("127.0.0.1", 50000), raise_server_exceptions=False)
    api = LocalApi(client, key)
    api.make_session = Session
    return api


# ---------------------------------------------------------------- shared data
# Fixtures used by many test files. A file adds its routers or rows in a
# fixture of its own built on these (examples: test_line_notices.py, nenv).


# bcrypt is slow: hash once, not once per user per test.
PW_HASH = hash_password("pw")


@pytest.fixture
def env(db_engine):
    """Factions Alpha (1) and Sans Faction (3), alice (leader of Alpha) and
    newbie (Sans Faction), the Diamant currency issued by Alpha, and an app
    with the auth, user, faction, role, currency, offer, history and document
    routers. env.client, env.Session, env.h("alice") for the headers."""
    Session = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)

    s = Session()
    s.add_all(
        [
            Faction(faction_id=1, name="Alpha", is_approved=True),
            Faction(faction_id=3, name="Sans Faction", is_approved=True),
        ]
    )
    s.commit()
    s.add_all(
        [
            Role(
                role_id=1,
                name="Chef",
                faction_id=1,
                accept_offers=True,
                create_offers=True,
                manage_funds=True,
                handle_members=True,
                manage_roles=True,
                manage_docs=True,
                view_transactions=True,
            ),
            Role(role_id=20, name="Membre", faction_id=3, view_transactions=True),
            Role(role_id=21, name="Recrue", faction_id=3),
        ]
    )
    s.commit()
    s.add_all(
        [
            User(
                user_id=1,
                username="alice",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=1,
                email="alice@example.com",
            ),
            User(
                user_id=2,
                username="newbie",
                hashed_password=PW_HASH,
                faction_id=3,
                role_id=20,
            ),
        ]
    )
    s.add(
        Currency(
            currency_id=1,
            name="Diamant",
            total_in_circulation=0,
            links=[CurrencyFaction(faction_id=1, is_issuer=True)],
        )
    )
    s.commit()
    s.close()

    app = FastAPI()
    register_error_handlers(app)
    for module in (
        auth,
        user,
        faction,
        role,
        currencies,
        offer,
        offer_history,
        documentation,
    ):
        app.include_router(module.router)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override

    class Env:
        pass

    e = Env()
    e.client = TestClient(app, raise_server_exceptions=False)
    e.Session = Session
    e.h = lambda name: {"Authorization": "Bearer " + create_access_token({"sub": name})}
    return e


@pytest.fixture
def tenv(env):
    """env + train routers + a train admin ("rails"), an ordinary member of
    Alpha ("rory", no manage_trains) and a manager of Alpha ("mina")."""
    for module in (global_roles, stations, lines, trains):
        env.client.app.include_router(module.router)
    s = env.Session()
    s.add_all(
        [
            Role(role_id=50, name="Cheminot", faction_id=1, manage_trains=True),
            Role(role_id=51, name="Recrue", faction_id=1),
        ]
    )
    s.commit()
    s.add_all(
        [
            User(user_id=40, username="root", hashed_password=PW_HASH, is_admin=True),
            User(user_id=42, username="rails", hashed_password=PW_HASH),
            User(
                user_id=43,
                username="mina",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=50,
            ),
            User(
                user_id=44,
                username="rory",
                hashed_password=PW_HASH,
                faction_id=1,
                role_id=51,
            ),
        ]
    )
    s.commit()
    s.close()
    r = env.client.put("/global-roles/42/train_admin", headers=env.h("root"))
    assert r.status_code == 200, r.text
    env.line = lambda code, who="rails", **kw: env.client.post(
        "/lines", json={"code": code, **kw}, headers=env.h(who)
    )
    env.train = lambda who="newbie", **kw: env.client.post(
        "/trains", json=kw, headers=env.h(who)
    )
    return env
