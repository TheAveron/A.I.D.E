"""Where the database settings are read from (app/database/database.py)."""

from app.database.database import load_db_config


def test_aide_database_ini_replaces_the_default_file(monkeypatch, tmp_path):
    ini = tmp_path / "database.ini"
    ini.write_text(
        "[postgresql]\nhost=db\nport=5432\ndatabase=aide\nuser=aide\npassword=pw\n"
    )
    monkeypatch.setenv("AIDE_DATABASE_INI", str(ini))

    params = load_db_config()

    assert params["host"] == "db"
    assert params["password"] == "pw"


def test_an_explicit_filename_wins_over_the_variable(monkeypatch, tmp_path):
    ini = tmp_path / "other.ini"
    ini.write_text(
        "[postgresql]\nhost=elsewhere\nport=5432\ndatabase=x\nuser=x\npassword=x\n"
    )
    monkeypatch.setenv("AIDE_DATABASE_INI", str(tmp_path / "missing.ini"))

    params = load_db_config(str(ini))

    assert params["host"] == "elsewhere"
