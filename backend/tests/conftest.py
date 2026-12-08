"""Shared fixtures.

The tests run on PostgreSQL, like production: a dedicated database whose name
must end with "_test", emptied after every test. Its URL comes from
AIDE_TEST_DATABASE_URL, by default the database of compose.yaml:

    docker compose up -d db
    cd backend && .venv/bin/python -m pytest -q
"""

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import close_all_sessions, sessionmaker
from sqlalchemy_utils import create_database, database_exists

from app.api.auth import login_limiter, register_limiter
from app.database import Base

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


@pytest.fixture
def db_engine(pg_engine):
    """The test database, emptied once the test is over."""
    yield pg_engine
    # A session left open would hold locks that TRUNCATE waits for.
    close_all_sessions()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with pg_engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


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
