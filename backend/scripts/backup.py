"""
backup.py

Automatic backup of A.I.D.E, meant for a scheduled task (cron, Windows task
scheduler). Run from the backend/ directory, with the virtualenv active:

    python -m scripts.backup [--dest FOLDER]

Each run writes two files, sharing one timestamp:

    aide_YYYYMMDD-HHMMSS_db.dump       pg_dump, custom format
    aide_YYYYMMDD-HHMMSS_files.tar.gz  the factions' documents and the schematics

and then prunes old backups: the latest one of each of the last 7 days and the
latest one of each of the last 4 weeks are kept, the rest is deleted. Files that
do not match this naming are never touched.

The destination is --dest, then the AIDE_BACKUP_DIR variable (in the
environment or in app/config/.env), then backend/backups/auto. Choose a folder
outside of the repository, ideally on another disk.

The files archived are documents/AgeOfSteam/factions, documents/AOS (factions'
documents, not versioned) and the schematics folder (SCHEMATICS_DIR). The map
tiles (documents/maps) are never included.

Exit codes: 0 done, 1 pg_dump missing or failed, 2 bad configuration
(destination, database.ini), 3 archive failed. On failure nothing is pruned and
the files of the failed run are removed.

Restoring: see the "Sauvegardes" section of the README.
"""

import argparse
import os
import re
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

BACKEND = Path(
    os.environ.get("AIDE_BACKEND") or Path(__file__).resolve().parent.parent
).resolve()
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from scripts.deploy_helper import find_pg_dump  # noqa: E402

EXIT_OK, EXIT_DUMP, EXIT_CONFIG, EXIT_ARCHIVE = 0, 1, 2, 3
KEEP_DAILY = 7
KEEP_WEEKLY = 4

STAMP = "%Y%m%d-%H%M%S"
_NAME = re.compile(r"^aide_(\d{8}-\d{6})_(db\.dump|files\.tar\.gz)$")

# Folders of backend/ holding data written on the server, as archive names.
# documents/maps is deliberately absent.
DOCUMENT_FOLDERS = ("documents/AgeOfSteam/factions", "documents/AOS")

Runner = Callable[..., "subprocess.CompletedProcess[bytes]"]


def _load_env() -> None:
    from dotenv import load_dotenv

    load_dotenv(BACKEND / "app" / "config" / ".env")


def default_schematics_dir() -> Path:
    """Same default as app.core.settings (not imported: it needs SECRET_KEY)."""
    return Path(os.getenv("SCHEMATICS_DIR") or BACKEND / "uploads" / "schematics")


# ---- what goes in the archive ----


def select_files(backend: Path, schematics_dir: Path) -> list[tuple[Path, str]]:
    """The (folder, name in the archive) pairs that exist and are allowed."""
    maps = (backend / "documents" / "maps").resolve()
    wanted = [(backend / name, name) for name in DOCUMENT_FOLDERS]
    wanted.append((schematics_dir, "schematics"))
    selected = []
    for folder, name in wanted:
        if not folder.is_dir():
            continue
        resolved = folder.resolve()
        if resolved == maps or maps in resolved.parents:
            continue
        selected.append((folder, name))
    return selected


def write_archive(target: Path, folders: list[tuple[Path, str]]) -> int:
    """Write the tar.gz; the number of files stored. Maps are skipped inside."""
    count = 0
    with tarfile.open(target, "w:gz") as archive:
        for folder, name in folders:
            for path in sorted(folder.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    archive.add(path, arcname=f"{name}/{path.relative_to(folder)}")
                    count += 1
    return count


# ---- the database ----


def dump_command(pg_dump: str, params: dict, target: Path) -> list[str]:
    return [
        pg_dump,
        "--format=custom",
        "--host",
        params["host"],
        "--port",
        str(params["port"]),
        "--username",
        params["user"],
        "--file",
        str(target),
        params["database"],
    ]


def dump_database(
    target: Path, params: dict, pg_dump: str, runner: Runner = subprocess.run
) -> bool:
    env = {**os.environ, "PGPASSWORD": params["password"]}
    result = runner(dump_command(pg_dump, params, target), env=env)
    return result.returncode == 0 and target.is_file()


# ---- rotation ----


def parse_name(name: str) -> Optional[datetime]:
    found = _NAME.match(name)
    return datetime.strptime(found.group(1), STAMP) if found else None


def backups_by_stamp(folder: Path) -> dict[datetime, list[Path]]:
    groups: dict[datetime, list[Path]] = {}
    for path in folder.iterdir():
        stamp = parse_name(path.name)
        if stamp and path.is_file():
            groups.setdefault(stamp, []).append(path)
    return groups


def stamps_to_keep(
    stamps: list[datetime], daily: int = KEEP_DAILY, weekly: int = KEEP_WEEKLY
) -> set[datetime]:
    """Latest backup of each of the last `daily` days and `weekly` weeks."""
    by_day: dict = {}
    by_week: dict = {}
    for stamp in sorted(stamps):  # ascending: later ones overwrite earlier ones
        by_day[stamp.date()] = stamp
        iso = stamp.isocalendar()
        by_week[(iso.year, iso.week)] = stamp
    keep = {by_day[day] for day in sorted(by_day)[-daily:]}
    keep |= {by_week[week] for week in sorted(by_week)[-weekly:]}
    return keep


def rotate(folder: Path) -> list[Path]:
    """Delete the backups no longer kept; the files removed."""
    groups = backups_by_stamp(folder)
    keep = stamps_to_keep(list(groups))
    removed = []
    for stamp, paths in groups.items():
        if stamp not in keep:
            for path in paths:
                path.unlink()
                removed.append(path)
    return removed


# ---- the whole run ----


def run_backup(
    dest: Path,
    params: dict,
    pg_dump: Optional[str],
    schematics_dir: Path,
    backend: Path = BACKEND,
    now: Optional[datetime] = None,
    runner: Runner = subprocess.run,
) -> int:
    if not pg_dump:
        print(
            "pg_dump not found: install the PostgreSQL client tools, or set "
            "PG_DUMP to the full path of pg_dump",
            file=sys.stderr,
        )
        return EXIT_DUMP
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        print(f"Cannot use the backup folder {dest}: {error}", file=sys.stderr)
        return EXIT_CONFIG

    prefix = f"aide_{(now or datetime.now()):{STAMP}}"
    db_file = dest / f"{prefix}_db.dump"
    files_file = dest / f"{prefix}_files.tar.gz"

    code = EXIT_OK
    count = 0
    if not dump_database(db_file, params, pg_dump, runner):
        print("pg_dump failed: the database was not saved", file=sys.stderr)
        code = EXIT_DUMP
    else:
        try:
            count = write_archive(files_file, select_files(backend, schematics_dir))
        except (OSError, tarfile.TarError) as error:
            print(f"Archiving the files failed: {error}", file=sys.stderr)
            code = EXIT_ARCHIVE

    if code != EXIT_OK:
        # A half backup is worse than none: nothing is pruned either
        db_file.unlink(missing_ok=True)
        files_file.unlink(missing_ok=True)
        return code

    removed = rotate(dest)
    print(f"{db_file}\n{files_file} ({count} files)")
    if removed:
        print(f"Pruned {len(removed)} old backup file(s)")
    return EXIT_OK


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--dest", help="folder receiving the backups")
    args = parser.parse_args(argv)

    _load_env()
    chosen = args.dest or os.getenv("AIDE_BACKUP_DIR")
    dest = Path(chosen) if chosen else BACKEND / "backups" / "auto"

    try:
        from app.database.database import load_db_config

        params = load_db_config()
        for key in ("host", "port", "user", "password", "database"):
            params[key]
    except Exception as error:
        print(f"Cannot read the database configuration: {error!r}", file=sys.stderr)
        return EXIT_CONFIG

    return run_backup(dest, params, find_pg_dump(), default_schematics_dir())


if __name__ == "__main__":
    sys.exit(main())
