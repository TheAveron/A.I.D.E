"""PreToolUse hook: stop the shell commands the project never lets an agent run.

Refused (exit 2, the reason goes back to Claude on stderr):
- a push to main, or a push while main is checked out with no branch named;
- a forced push (--force, -f, --force-with-lease, +refspec);
- merging a pull request (gh pr merge, the merge or auto-merge API);
- a command that would change or delete the map tiles
  (backend/documents/maps/, kept out of git, so nothing could restore them);
- `git clean` with -x/-X, which deletes ignored files, the tiles among them;
- `isort --profile black` (the kept style is isort's default).

Asked (the user confirms in Claude Code): deleting a branch, local or remote.

The permission rules of .claude/settings.json say the same for the usual
spellings; this hook also reads compound commands and options in other
places. It is a guard rail against mistakes, not a security boundary.
Silent (exit 0) when nothing matches, so it costs no tokens.
"""

import json
import re
import shlex
import subprocess
import sys

# Shell operators that start a new command.
SEPARATORS = re.compile(r"&&|\|\||;|\|&|\||&|\n|\$\(|`|\(|\)")

MAPS = "documents/maps"
# Paths whose recursive removal takes the tiles with it.
MAPS_PARENTS = re.compile(r"^(\./)?((backend/)?documents|backend|maps|\.|\*)/?$")
# Copies only harm the tiles when they land there (copying one out is fine).
COPIERS = {"cp", "rsync", "ln", "install"}
WRITERS = {
    "rm",
    "mv",
    "truncate",
    "tee",
    "chmod",
    "chown",
    "unlink",
    "shred",
    "dd",
    "touch",
    "mkdir",
    "rmdir",
    "convert",
    "mogrify",
}
GIT_WRITERS = {"rm", "mv", "checkout", "restore", "clean", "stash", "reset"}


def words(command):
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def strip_wrappers(argv):
    """Drop `sudo`, `env X=1`, `timeout 5`... in front of the program."""
    while argv:
        head = argv[0]
        if re.match(r"^\w+=", head):
            argv = argv[1:]
        elif head in {"sudo", "env", "nice", "nohup", "command", "exec", "time"}:
            argv = argv[1:]
        elif head == "timeout" and len(argv) > 1:
            argv = argv[2:]
        else:
            break
    return argv


def git_subcommand(argv):
    """Return (subcommand, its arguments) of a git command, skipping -C dir,
    -c key=value and the other global options."""
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}:
            i += 2
        elif arg.startswith("-"):
            i += 1
        else:
            return arg, argv[i + 1 :]
    return None, []


def current_branch(cwd):
    try:
        out = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd or None,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def check_push(args, cwd):
    flags = [a for a in args if a.startswith("-")]
    targets = [a for a in args if not a.startswith("-")]
    if any(
        f in {"-f", "--force", "--force-with-lease", "--force-if-includes"}
        or f.startswith("--force-with-lease=")
        or (re.match(r"^-[a-zA-Z]+$", f) and "f" in f)
        for f in flags
    ):
        return "deny", "Never force-push: open a new commit instead."
    refspecs = targets[1:]
    if any(r.startswith("+") for r in refspecs):
        return "deny", "Never force-push (+refspec): open a new commit instead."
    for r in refspecs:
        dest = r.split(":")[-1]
        if dest in {"main", "refs/heads/main"}:
            return "deny", "main is protected: push a branch and open a pull request."
    if "--delete" in flags or "-d" in flags or any(r.startswith(":") for r in refspecs):
        return "ask", "This push deletes a remote branch: the user confirms first."
    if not refspecs and "--all" not in flags and current_branch(cwd) == "main":
        return "deny", "main is checked out: push a branch, never main."
    if "--all" in flags or "--mirror" in flags:
        return "deny", "Push one branch at a time, never --all or --mirror."
    return None


def check_git(argv, cwd):
    sub, args = git_subcommand(argv)
    if sub == "push":
        return check_push(args, cwd)
    if sub == "branch" and (
        "-D" in args
        or ("--delete" in args and ("--force" in args or "-f" in args))
        or "-d" in args
        or "--delete" in args
    ):
        return "ask", "Deleting a branch: the user confirms first (squash merges)."
    if sub == "clean" and any(
        a.startswith("-") and not a.startswith("--") and ("x" in a or "X" in a)
        for a in args
    ):
        return (
            "deny",
            "git clean -x/-X deletes ignored files, the map tiles among them.",
        )
    if sub in GIT_WRITERS and any(MAPS in a for a in args):
        return "deny", "Never touch backend/documents/maps/ (map tiles, not in git)."
    return None


def check_gh(argv):
    if argv[1:3] == ["pr", "merge"]:
        return "deny", "Merging a pull request is the user's decision: ask them."
    if len(argv) > 1 and argv[1] == "api":
        path = " ".join(argv[2:])
        if re.search(r"/pulls/\d+/merge\b", path) or "auto_merge" in path:
            return "deny", "Merging a pull request is the user's decision: ask them."
        if re.search(r"git/refs/heads/", path) and re.search(
            r"(-X|--method)\s*DELETE", path
        ):
            return "ask", "Deleting a remote branch: the user confirms first."
    return None


def check_maps(argv, command):
    program = argv[0].rsplit("/", 1)[-1]
    in_place = program == "sed" and any(a.startswith("-i") for a in argv[1:])
    operands = [a for a in argv[1:] if not a.startswith("-")]
    if (
        (MAPS in command and (program in WRITERS or in_place or "-delete" in argv))
        or (program in COPIERS and operands and MAPS in operands[-1])
        or re.search(r">\s*['\"]?\S*" + MAPS, command)
    ):
        return "deny", "Never touch backend/documents/maps/ (map tiles, not in git)."
    if program in {"rm", "rmdir"} and any(
        a.startswith("-") and ("r" in a or "R" in a) for a in argv[1:]
    ):
        if any(MAPS_PARENTS.match(a) for a in operands):
            return "deny", "This removal would delete backend/documents/maps/."
    return None


def check(command, cwd=None):
    """Return None, ("ask", reason) or ("deny", reason) for a command line."""
    verdicts = []
    for part in SEPARATORS.split(command):
        argv = strip_wrappers(words(part.strip()))
        if not argv:
            continue
        program = argv[0].rsplit("/", 1)[-1]
        found = check_maps(argv, part)
        if program == "git":
            found = found or check_git(argv, cwd)
        elif program == "gh":
            found = found or check_gh(argv)
        elif program == "isort" and "--profile" in argv:
            found = ("deny", "isort runs with its default settings, never --profile.")
        if found:
            verdicts.append(found)
    denied = [v for v in verdicts if v[0] == "deny"]
    return (denied or verdicts or [None])[0]


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    command = (event.get("tool_input") or {}).get("command") or ""
    verdict = check(command, event.get("cwd"))
    if verdict is None:
        return 0
    decision, reason = verdict
    if decision == "deny":
        print(f"Refused by .claude/hooks/guard_bash.py: {reason}", file=sys.stderr)
        return 2
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
