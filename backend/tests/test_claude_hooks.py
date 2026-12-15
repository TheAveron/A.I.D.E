"""The Claude Code guard hook (.claude/hooks/guard_bash.py) refuses the
commands the project never lets an agent run, and lets the others through."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / ".claude" / "hooks" / "guard_bash.py"
spec = importlib.util.spec_from_file_location("guard_bash", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


@pytest.mark.parametrize(
    "command",
    [
        "git push origin main",
        "git push origin HEAD:main",
        "git push origin feature:refs/heads/main",
        "git -C backend push origin main",
        "git push --force origin claude/x",
        "git push -f origin claude/x",
        "git push -uf origin claude/x",
        "git push --force-with-lease origin claude/x",
        "git push origin +claude/x",
        "git add . && git commit -m x && git push origin main",
        "gh pr merge 12 --squash",
        "gh api -X PUT repos/TheAveron/A.I.D.E/pulls/12/merge",
        "gh api -X PUT repos/o/r/pulls/12/ccr/auto_merge -f merge_method=squash",
        "rm -rf backend/documents/maps/tiles",
        "rm -rf backend/documents",
        "cd backend && rm -rf documents",
        "mv backend/documents/maps /tmp/maps",
        "cp tile.png backend/documents/maps/z1/tile.png",
        "find backend/documents/maps -name '*.png' -delete",
        "echo x > backend/documents/maps/a.png",
        "sed -i s/a/b/ backend/documents/maps/info.txt",
        "git clean -fdx",
        "git clean -fX",
        "isort --profile black .",
        "sudo rm -r backend",
    ],
)
def test_refused(command):
    verdict = guard.check(command)
    assert verdict is not None and verdict[0] == "deny", command


@pytest.mark.parametrize(
    "command",
    [
        "git branch -D claude/old",
        "git branch -d claude/old",
        "git push origin --delete claude/old",
        "git push origin :claude/old",
        "gh api -X DELETE repos/o/r/git/refs/heads/claude/old",
    ],
)
def test_asked(command):
    verdict = guard.check(command)
    assert verdict is not None and verdict[0] == "ask", command


@pytest.mark.parametrize(
    "command",
    [
        "git push -u origin claude/project-thread",
        "git push origin claude/x:claude/x",
        "git status && git diff --stat",
        "git log --oneline origin/main..HEAD",
        "ls backend/documents/maps | head",
        "du -sh backend/documents/maps",
        "cp backend/documents/maps/a.png /tmp/a.png",
        "rm -rf frontend/build",
        "git clean -fd",
        "isort -q . && black -q .",
        "gh api repos/o/r/pulls/12",
        "gh pr view 12",
        "python -m pytest -q tests/test_trains.py",
    ],
)
def test_allowed(command):
    verdict = guard.check(command)
    assert verdict is None, command


def run_hook(command, cwd):
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
    return subprocess.run(
        [sys.executable, "-I", str(HOOK)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_bare_push_from_main_is_refused(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    r = run_hook("git push", str(tmp_path))
    assert r.returncode == 2
    assert "main" in r.stderr


def test_hook_protocol(tmp_path):
    r = run_hook("git status", str(tmp_path))
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")

    r = run_hook("git branch -D claude/old", str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "ask"

    r = run_hook("gh pr merge 3", str(tmp_path))
    assert r.returncode == 2
    assert "Refused" in r.stderr


FORMAT_PYTHON = HOOK.parent / "format_python.sh"


@pytest.mark.skipif(
    shutil.which("jq") is None, reason="the hook reads its input with jq"
)
def test_format_python_without_venv(tmp_path):
    # Cloud sessions have no backend/.venv: the hook falls back on the black
    # and isort of the PATH.
    source = tmp_path / "backend" / "mod.py"
    source.parent.mkdir()
    source.write_text("import sys\nimport os\nx = {  'a':1 }\n")
    env = {
        **os.environ,
        "CLAUDE_PROJECT_DIR": str(tmp_path),
        "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"],
    }
    event = {"tool_name": "Write", "tool_input": {"file_path": str(source)}}
    r = subprocess.run(
        [str(FORMAT_PYTHON)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert (r.returncode, r.stdout) == (0, "")
    assert source.read_text() == 'import os\nimport sys\n\nx = {"a": 1}\n'


@pytest.mark.skipif(
    shutil.which("jq") is None, reason="the hook reads its input with jq"
)
def test_stop_hook_never_loops(tmp_path):
    # When Claude already goes on because of this hook, the turn may end:
    # nothing runs, whatever the state of the repository.
    r = subprocess.run(
        [str(HOOK.parent / "check_on_stop.sh")],
        input=json.dumps({"stop_hook_active": True}),
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)},
        timeout=30,
    )
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


MIGRATION_HOOK = HOOK.parent / "check_migration.py"
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def versions(tmp_path):
    """A copy of the migrations: the real folder is read by other tests
    running at the same time (pytest-xdist)."""
    backend = tmp_path / "backend"
    shutil.copytree(
        BACKEND / "alembic",
        backend / "alembic",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy(BACKEND / "alembic.ini", backend / "alembic.ini")
    return backend / "alembic" / "versions"


def add_migration(versions, down):
    """Write the migration after the last one, with this down_revision."""
    last = sorted(versions.glob("0*.py"))[-1]
    number, previous = int(last.name[:4]), int(last.name[:4]) - 1
    source = last.read_text(encoding="utf-8")
    source = source.replace(f'= "{number:04d}"', f'= "{number + 1:04d}"', 1)
    source = source.replace(f'= "{previous:04d}"', f'= "{down(number):04d}"', 1)
    path = versions / f"{number + 1:04d}_hook_test.py"
    path.write_text(source, encoding="utf-8")
    event = {"tool_name": "Write", "tool_input": {"file_path": str(path)}}
    return subprocess.run(
        [sys.executable, "-I", str(MIGRATION_HOOK)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_migration_hook_accepts_the_next_migration(versions):
    r = add_migration(versions, down=lambda last: last)
    assert (r.returncode, r.stderr) == (0, "")


def test_migration_hook_refuses_a_second_head(versions):
    r = add_migration(versions, down=lambda last: last - 1)
    assert r.returncode == 2
    assert "down_revision" in r.stderr and "Several migration heads" in r.stderr


def test_cloud_setup_does_nothing_on_a_developer_machine(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_REMOTE"}
    env.update(CLAUDE_PROJECT_DIR=str(tmp_path), CLAUDE_ENV_FILE=str(tmp_path / "env"))
    for step in ("env", "install"):
        r = subprocess.run(
            [str(HOOK.parent / "cloud_setup.sh"), step],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert list(tmp_path.iterdir()) == []
