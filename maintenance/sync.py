"""Review and publish existing printer configuration files only."""
from pathlib import Path
import hashlib
import os
import re
import subprocess as sp
import tempfile
from firmware import CONFIG, STATE, require, ready

EDITABLE = {"printer.cfg", "macro.cfg", "fan.cfg", "filament.cfg", "stepper.cfg",
            "bed_mesh.cfg", "moonraker.conf", "crowsnest.conf", ".theme/default.json"}
SECRET = re.compile(r"(?im)^\+(?:.*(?:-----BEGIN .*PRIVATE KEY|github_pat_|gh[pousr]_|://[^/\s]+@)|"
                    r"\s*(?:password|token|secret|api_key|url)\s*[:=](?!\s*\{secrets\.))")


def git(*args):
    return sp.check_output(["git", "-C", CONFIG, *args], text=True, timeout=60,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes"))


def review():
    state = git("status", "--porcelain", "--untracked-files=all")
    head = git("rev-parse", "HEAD").strip()
    diff = git("diff", "--no-ext-diff", "--no-textconv", "--binary", "HEAD", "--")
    files = state.splitlines()
    readable = all(line[:3] == " M " and line[3:] in EDITABLE and
               not (CONFIG / line[3:]).is_symlink() for line in files if not line.startswith("?? "))
    readable = readable and not SECRET.search(diff) and "GIT binary patch" not in diff
    safe = readable and not any(line.startswith("?? ") for line in files)
    return dict(head=head, files=files, diff=diff if readable else "Review untracked or restricted files in the local checkout.",
                token=hashlib.sha256((head + state + diff).encode()).hexdigest(), safe=bool(safe))


def remote():
    require(git("branch", "--show-current").strip() == "main", "Expected main")
    git("fetch", "origin", "refs/heads/main")
    return git("rev-parse", "FETCH_HEAD").strip()


def incoming():
    tip = remote()
    return dict(tip=tip, summary=git("diff", "--stat", "HEAD", tip))


def backup(current):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(dir=STATE, prefix="git-"))
    git("archive", "--output=" + str(path / "base.tar"), current["head"])
    (path / "local.patch").write_text(current["diff"])


def sync(action, token, message="", tip=""):
    ready()
    upstream = remote()
    current = review()
    require(current["safe"] and current["token"] == token, "Review the current diff first")
    if action == "pull":
        require(not current["files"] and tip == upstream, "Local edits or new upstream changes")
        backup(current)
        git("merge", "--ff-only", upstream)
    elif action == "push":
        require(upstream == current["head"], "History differs. Reconcile in the local checkout.")
        require(current["files"] and 0 < len(message.strip()) <= 160, "Enter a commit message")
        git("diff", "--check", "HEAD")
        backup(current)
        require(review() == current, "Files changed during review")
        paths = [line[3:] for line in current["files"]]
        git("add", "--", *paths)
        require(git("diff", "--cached", "--binary", "--no-ext-diff", "--no-textconv", "HEAD", "--")
                == current["diff"], "Staged content changed. Inspect the Git index.")
        git("commit", "-m", message.strip())
        git("push", "origin", "HEAD:refs/heads/main")
    else:
        raise ValueError(action)
    return review()
