"""PostToolUse hook: check an Alembic migration right after Claude writes it.

Two pull requests that each add the "next" migration leave two heads, and
`alembic upgrade head` then refuses to run on deployment (it happened, fixed
by PR 253). Checked here, when backend/alembic/versions/00NN_name.py changes:
- the chain still has a single head;
- `revision` is the number of the file name, `down_revision` the one before;
- a new migration comes after every migration of origin/main (fetched
  beforehand: `git fetch origin main`), or main has moved and it must be
  renumbered.

Silent (exit 0) when all is well or when the file is not a migration. Exit 2
sends the problems to Claude on stderr. Exits 0 if Alembic is not installed.
"""

import json
import re
import subprocess
import sys
import warnings
from pathlib import Path

NAME = re.compile(r"^(\d{4})_\w+\.py$")


def value(source, name):
    m = re.search(rf"^{name}\b[^=]*=\s*['\"]([^'\"]*)['\"]", source, re.M)
    return m.group(1) if m else None


def main_files(backend):
    """File names of the migrations on origin/main, or None if unknown."""
    try:
        out = subprocess.run(
            ["git", "ls-tree", "--name-only", "origin/main", "alembic/versions/"],
            cwd=backend,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return {n for line in out.stdout.splitlines() if NAME.match(n := Path(line).name)}


def heads(backend):
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
    except ImportError:
        return None
    warnings.simplefilter("ignore")  # "Revision present more than once"
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "alembic"))
    return ScriptDirectory.from_config(config).get_heads()


def check(path):
    problems = []
    backend = path.parents[2]
    m = NAME.match(path.name)
    if not m:
        return [f"{path.name}: name it 00NN_short_name.py (the next number)."]
    number = m.group(1)
    source = path.read_text(encoding="utf-8")
    revision, down = value(source, "revision"), value(source, "down_revision")
    if revision != number:
        problems.append(f'revision is "{revision}", expected "{number}".')
    previous = f"{int(number) - 1:04d}"
    if down != previous:
        problems.append(f'down_revision is "{down}", expected "{previous}".')

    on_main = main_files(backend)
    if on_main and path.name not in on_main:
        last = max(NAME.match(n).group(1) for n in on_main)
        if number <= last:
            problems.append(
                f"origin/main already has migration {last}: renumber this new "
                f"one {int(last) + 1:04d} (file name, revision, down_revision, "
                f"docstring)."
            )
    try:
        found = heads(backend)
    except Exception as exc:  # a broken migration file breaks the whole chain
        problems.append(f"Alembic cannot read the migrations: {exc}")
    else:
        if found is not None and len(found) > 1:
            problems.append(f"Several migration heads: {sorted(found)}.")
    return problems


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    path = Path((event.get("tool_input") or {}).get("file_path") or "")
    if (
        path.suffix != ".py"
        or path.parent.as_posix().split("/")[-3:] != ["backend", "alembic", "versions"]
        or not path.is_file()
    ):
        return 0
    problems = check(path)
    if not problems:
        return 0
    print(f"Migration {path.name}:\n- " + "\n- ".join(problems), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
