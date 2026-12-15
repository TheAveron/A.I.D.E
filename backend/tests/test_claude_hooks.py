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
