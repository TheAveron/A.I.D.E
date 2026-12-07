"""Automatic backups: what is archived, how old ones are pruned, exit codes."""

import tarfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from scripts import backup

PARAMS = {
    "host": "h",
    "port": "5432",
    "user": "u",
    "password": "secret",
    "database": "aide",
}


def _backend(tmp_path):
    root = tmp_path / "backend"
    (root / "documents/AgeOfSteam/factions/f1").mkdir(parents=True)
    (root / "documents/AgeOfSteam/factions/f1/doc.md").write_text("faction")
    (root / "documents/AgeOfSteam/index.md").write_text("versioned page")
    (root / "documents/AOS/f2").mkdir(parents=True)
    (root / "documents/AOS/f2/old.md").write_text("legacy")
    (root / "documents/maps/OAOS_zoom").mkdir(parents=True)
    (root / "documents/maps/OAOS_zoom/tile.jpg").write_text("tile")
    schem = tmp_path / "schem"
    schem.mkdir()
    (schem / "abc.nbt").write_bytes(b"nbt")
    return root, schem


def _names(path):
    with tarfile.open(path) as archive:
        return sorted(archive.getnames())


def test_archive_holds_faction_docs_and_schematics_never_maps(tmp_path):
    root, schem = _backend(tmp_path)
    target = tmp_path / "out.tar.gz"
    count = backup.write_archive(target, backup.select_files(root, schem))
    assert count == 3
    assert _names(target) == [
        "documents/AOS/f2/old.md",
        "documents/AgeOfSteam/factions/f1/doc.md",
        "schematics/abc.nbt",
    ]


def test_a_schematics_folder_inside_maps_is_refused(tmp_path):
    root, _ = _backend(tmp_path)
    inside = root / "documents/maps/OAOS_zoom"
    assert backup.select_files(root, inside) == [
        (root / "documents/AgeOfSteam/factions", "documents/AgeOfSteam/factions"),
        (root / "documents/AOS", "documents/AOS"),
    ]


def test_missing_folders_are_skipped(tmp_path):
    assert backup.select_files(tmp_path, tmp_path / "nope") == []


def _day(d, h=12):
    return datetime(2026, 12, d, h)


def test_rotation_keeps_the_last_seven_days_and_four_weeks():
    first = datetime(2026, 11, 1, 3)
    stamps = [first + timedelta(days=i) for i in range(44)]
    extra = stamps[-1].replace(hour=18)  # a second backup on the last day
    stamps.append(extra)
    keep = backup.stamps_to_keep(stamps)
    assert extra in keep
    assert stamps[-2] not in keep  # earlier backup of the last day
    for age in range(1, 7):  # the six days before are all there
        assert stamps[-2 - age] in keep
    assert stamps[-9] not in keep  # a week old, not the last of its week
    assert stamps[0] not in keep
    assert len(keep) <= backup.KEEP_DAILY + backup.KEEP_WEEKLY


def test_rotation_keeps_everything_when_there_is_little(tmp_path):
    stamps = [_day(1), _day(2), _day(3)]
    assert backup.stamps_to_keep(stamps) == set(stamps)


def test_rotate_deletes_whole_sets_and_ignores_foreign_files(tmp_path):
    start = datetime(2026, 9, 1, 3)
    for i in range(60):
        stamp = start + timedelta(days=i)
        for kind in ("db.dump", "files.tar.gz"):
            (tmp_path / f"aide_{stamp:%Y%m%d-%H%M%S}_{kind}").write_text("x")
    (tmp_path / "notes.txt").write_text("mine")
    (tmp_path / "aide_v1.4.0_20261122-120000.dump").write_text("deploy backup")

    removed = backup.rotate(tmp_path)

    left = backup.backups_by_stamp(tmp_path)
    assert len(left) <= backup.KEEP_DAILY + backup.KEEP_WEEKLY
    assert all(len(paths) == 2 for paths in left.values())  # sets stay whole
    assert max(left) == start + timedelta(days=59)
    assert len(removed) == 2 * (60 - len(left))
    assert (tmp_path / "notes.txt").exists()
    assert (tmp_path / "aide_v1.4.0_20261122-120000.dump").exists()


def _fake_dump(returncode=0, write=True):
    calls = []

    def runner(cmd, env=None):
        calls.append((cmd, env))
        if write:
            Path(cmd[cmd.index("--file") + 1]).write_text("dump")
        return SimpleNamespace(returncode=returncode)

    runner.calls = calls
    return runner


def test_a_full_run_writes_both_files_and_passes_the_password_by_env(tmp_path):
    root, schem = _backend(tmp_path)
    dest = tmp_path / "dest"
    runner = _fake_dump()
    code = backup.run_backup(
        dest, PARAMS, "pg_dump", schem, root, _day(5), runner=runner
    )
    assert code == backup.EXIT_OK
    assert (dest / "aide_20261205-120000_db.dump").read_text() == "dump"
    assert (dest / "aide_20261205-120000_files.tar.gz").is_file()
    cmd, env = runner.calls[0]
    assert "secret" not in cmd
    assert env["PGPASSWORD"] == "secret"
    assert "--format=custom" in cmd


def test_missing_pg_dump_is_exit_1(tmp_path):
    root, schem = _backend(tmp_path)
    code = backup.run_backup(tmp_path / "d", PARAMS, None, schem, root)
    assert code == backup.EXIT_DUMP


def test_a_failed_dump_is_exit_1_and_leaves_no_file_nor_prunes(tmp_path):
    root, schem = _backend(tmp_path)
    dest = tmp_path / "dest"
    dest.mkdir()
    old = dest / "aide_20200101-000000_db.dump"
    old.write_text("old")
    code = backup.run_backup(
        dest, PARAMS, "pg_dump", schem, root, _day(5), runner=_fake_dump(returncode=1)
    )
    assert code == backup.EXIT_DUMP
    assert sorted(p.name for p in dest.iterdir()) == [old.name]


def test_a_failed_archive_is_exit_3_and_removes_the_dump(tmp_path, monkeypatch):
    root, schem = _backend(tmp_path)
    dest = tmp_path / "dest"

    def boom(*args):
        raise OSError("disk full")

    monkeypatch.setattr(backup, "write_archive", boom)
    code = backup.run_backup(
        dest, PARAMS, "pg_dump", schem, root, _day(5), runner=_fake_dump()
    )
    assert code == backup.EXIT_ARCHIVE
    assert list(dest.iterdir()) == []


def test_an_unusable_destination_is_exit_2(tmp_path):
    root, schem = _backend(tmp_path)
    blocker = tmp_path / "file"
    blocker.write_text("x")
    code = backup.run_backup(
        blocker / "sub", PARAMS, "pg_dump", schem, root, runner=_fake_dump()
    )
    assert code == backup.EXIT_CONFIG
