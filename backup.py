"""Private, one-way PrepFox snapshots. The restore command needs only Python, Git and gh."""
import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
from threading import Event

from store import DEFAULTS, now, timestamp

# Never take the upload target from a checkout, browser input or a restored file.
REPO = "yamadaarcana/PrepFox-Data"
REPO_ID = 1520112693
REMOTE = f"https://github.com/{REPO}.git"
REF = "refs/heads/backups"
PROTOCOL = "https"
INTERVAL = 300
FILES = {"study.json": "aws", "eiken-grade1.json": "eiken"}
FIELDS = {"schema", "exam", "settings", "questions", "attempts", "grade1_formats", "deleted_number_max"}
CONFLICT = ("The backup branch and this installation have different histories. "
            "Restore into a separate empty directory and compare before continuing.")
AUTH = "Check your GitHub connection, gh auth status and access to the private data repository."


class BackupError(Exception):
    """Only fixed, locally authored messages may appear in the UI or terminal."""


def data_dir():
    return Path(os.environ.get("PREPFOX_DATA_DIR", Path(__file__).parent / ".prepfox")).resolve()


@contextmanager
def lock(path, *, wait=False):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise BackupError("Backup or restore already running. Stop PrepFox before restoring.") from None
        yield


@contextmanager
def study_locks(root):
    # Use the same locks as Store. Never hold them across a network call.
    with ExitStack() as locks:
        for name in FILES:
            locks.enter_context(lock(root / (name + ".lock"), wait=True))
        yield


def read_state(root):
    path = root / ".backup" / "state.json"
    if not path.exists():
        return {}
    state = json.loads(path.read_bytes())
    if not isinstance(state, dict) or state.get("repo_id") != REPO_ID:
        raise BackupError("Unrecognized backup state. Check the configured data directory.")
    return state


def write_state(root, state):
    folder = root / ".backup"
    state["repo_id"] = REPO_ID
    fd, temp = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(state, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, folder / "state.json")
    finally:
        Path(temp).unlink(missing_ok=True)


def status(root):
    try:
        state = read_state(root)
        if not state:
            return "Off. Run python3 backup.py enable on the server to start."
        lines = []
        if state.get("enabled"):
            try:
                with lock(root / ".backup" / "watch.lock"):
                    lines.append("Enabled. Automatic checks are paused. Start PrepFox with run.sh.")
            except BackupError:
                lines.append("Automatic checks every 5 minutes while PrepFox is running.")
        else:
            lines.append("Automatic backups are off.")
        if state.get("commit"):
            names = ", ".join(state["files"])
            lines.append(f'Last verified {timestamp(state["verified"])} JST · {state["commit"][:12]} · {names}')
        else:
            lines.append("No verified backup yet.")
        if state.get("error"):
            lines.append("Last check failed. " + state["error"])
        return "\n".join(lines)
    except (OSError, BackupError, ValueError, KeyError, TypeError):
        return "Cannot read backup status. Check the data directory."


def command(args, *, cwd, data=None, error=AUTH):
    # Isolate Git from the app's index, remotes, hooks, URL rewrites and credential settings.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    for key in ("NANOGPT_API_KEY", "OPENAI_API_KEY", "GH_DEBUG"):
        env.pop(key, None)
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GH_HOST="github.com", GH_PROMPT_DISABLED="1", GIT_ALLOW_PROTOCOL=PROTOCOL)
    try:
        proc = subprocess.run(args, cwd=cwd, env=env, input=data or b"", capture_output=True,
                              timeout=30, start_new_session=True)
    except FileNotFoundError:
        raise BackupError(f"Install {args[0]} before using private backups.") from None
    except subprocess.TimeoutExpired:
        raise BackupError("GitHub backup timed out. Check the connection and retry.") from None
    if proc.returncode:
        raise BackupError(error)
    return proc.stdout


def verify_repo(folder, *, write):
    raw = command(["gh", "api", "--hostname", "github.com", "repos/" + REPO], cwd=folder)
    info = json.loads(raw)
    if (info.get("id") != REPO_ID or info.get("full_name") != REPO
            or info.get("private") is not True or info.get("visibility") != "private"):
        raise BackupError("Private repository identity or visibility check failed. No transfer allowed.")
    if write and (info.get("archived") or not info.get("permissions", {}).get("push")):
        raise BackupError("Write access to PrepFox-Data is unavailable.")


class SnapshotRepo:
    """A temporary bare Git repository. Never check out or execute remote files."""
    def __init__(self, folder):
        self.folder = folder
        self.git("init", "--bare", "--quiet", "--template=", ".")

    def git(self, *args, data=None, error=AUTH):
        return command(["git", "-c", "credential.helper=!gh auth git-credential",
                        "-c", "http.followRedirects=false", "-c", "user.name=PrepFox",
                        "-c", "user.email=prepfox@localhost", *args],
                       cwd=self.folder, data=data, error=error).decode("utf-8").strip()

    def head(self):
        result = self.git("ls-remote", "--refs", REMOTE, REF)
        if not result:
            return None
        if not re.fullmatch(r"[a-f0-9]{40}\s+" + REF, result):
            raise BackupError("Unexpected backup branch response.")
        return result.split()[0]

    def fetch(self, head):
        self.git("fetch", "--quiet", "--no-tags", "--depth=1", REMOTE, REF)
        if self.git("rev-parse", "FETCH_HEAD") != head:
            raise BackupError("Backup changed during the check. Please retry.")
        names = []
        for entry in self.git("ls-tree", head).splitlines():
            meta, _, name = entry.partition("\t")
            if name not in FILES or not meta.startswith("100644 blob "):
                raise BackupError("Unexpected files in the backup branch.")
            names.append(name)
        if not names:
            raise BackupError("The backup contains no practice files.")
        return names

    def tree(self, files):
        entries = []
        for name, content in files.items():
            blob = self.git("hash-object", "-w", "--stdin", data=content)
            entries.append(f"100644 blob {blob}\t{name}\n")
        return self.git("mktree", data="".join(entries).encode())

    def commit(self, tree, head):
        parent = ["-p", head] if head else []
        return self.git("commit-tree", tree, *parent, "-m", "Save PrepFox practice data")

    def push(self, commit):
        verify_repo(self.folder, write=True)
        # An ordinary fast-forward push rejects a competing writer. Never force a ref.
        self.git("push", "--quiet", REMOTE, f"{commit}:{REF}",
                 error="Backup push failed. Check GitHub access and the backups branch. No force push was attempted.")
        if self.head() != commit:
            raise BackupError("GitHub did not confirm the new backup. Check again before restoring.")


def practice_file(name, raw):
    """Canonical, readable JSON. Ignore unrelated local metadata and non-app settings."""
    obj = json.loads(raw)
    if (not isinstance(obj, dict) or obj.get("schema") != 1 or obj.get("exam", "aws") != FILES[name]
            or not isinstance(obj.get("questions"), list) or not isinstance(obj.get("attempts"), list)
            or not isinstance(obj.get("settings"), dict)):
        raise BackupError(f"Invalid practice data in {name}.")
    obj = {k: v for k, v in obj.items() if k in FIELDS}
    obj["settings"] = {k: v for k, v in obj["settings"].items() if k in DEFAULTS}
    ids = set()
    for q in obj["questions"]:
        if (not isinstance(q, dict) or not isinstance(q.get("id"), str) or not q["id"]
                or q["id"] in ids or not {"body", "expected", "skill", "created", "bookmarked"} <= q.keys()):
            raise BackupError(f"Invalid question in {name}.")
        ids.add(q["id"])
    for attempt in obj["attempts"]:
        if (not isinstance(attempt, dict) or attempt.get("question_id") not in ids
                or not isinstance(attempt.get("evaluation"), dict)
                or not {"created", "score", "answer"} <= attempt.keys()):
            raise BackupError(f"Invalid answer in {name}.")
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    for variable in ("NANOGPT_API_KEY", "OPENAI_API_KEY", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(variable)
        if value and len(value) >= 8 and json.dumps(value, ensure_ascii=False)[1:-1] in text:
            raise BackupError(f"Possible credential in {name}. Remove it before backing up.")
    if re.search(r'"(?:api[_-]?key|nano[_-]?key|password|secret|access[_-]?token|token|authorization|credentials)"\s*:'
                 r'|\b(?:github_pat_|gh[pousr]_|sk-)[A-Za-z0-9_-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----', text, re.I):
        raise BackupError(f"Possible credential in {name}. Remove it before backing up.")
    return text.encode("utf-8")


def snapshot(root):
    files = {}
    with study_locks(root):
        for name in FILES:
            path = root / name
            if path.is_symlink():
                raise BackupError("Practice data must be regular files, not symbolic links.")
            if path.exists():
                if not path.is_file():
                    raise BackupError("Practice data must be regular files.")
                files[name] = practice_file(name, path.read_bytes())
    return files


def upload(root, repo, state):
    files = snapshot(root)
    tree = repo.tree(files) if files else None
    head = repo.head()
    if not head and state.get("commit"):
        raise BackupError(CONFLICT)
    if head:
        if head == state.get("commit") and tree == state.get("tree"):
            return head, tree, list(files)
        existing = repo.fetch(head)
        if repo.git("rev-parse", head + "^{tree}") == tree:
            # A previous push may have succeeded before its confirmation was lost.
            return head, tree, list(files)
        if head not in (state.get("commit"), state.get("pending")) or not set(existing) <= files.keys():
            raise BackupError(CONFLICT)
    if not files:
        return None, None, []
    # If the connection drops after GitHub accepts a push, recognize our exact
    # commit next time, even if more answers have since been saved locally.
    commit = repo.commit(tree, head)
    state["pending"] = commit
    write_state(root, state)
    repo.push(commit)
    return commit, tree, list(files)


def restore(root, repo):
    head = repo.head()
    if not head:
        raise BackupError("No backups branch found. Make a first backup on the original computer.")
    names = repo.fetch(head)
    files = {name: practice_file(name, repo.git("show", f"{head}:{name}")) for name in names}
    tree = repo.git("rev-parse", head + "^{tree}")
    if repo.tree(files) != tree:
        raise BackupError("Unrecognized backup contents. No files restored.")
    with study_locks(root), tempfile.TemporaryDirectory(dir=root) as stage:
        if any(os.path.lexists(root / name) for name in FILES):
            raise BackupError("Restore requires an empty practice directory. Use a new PREPFOX_DATA_DIR.")
        for name, data in files.items():
            path = Path(stage) / name
            with path.open("xb") as out:
                os.fchmod(out.fileno(), 0o600)
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        installed = []
        try:
            for name in files:
                os.link(Path(stage) / name, root / name)
                installed.append(root / name)
        except OSError:
            for path in installed:
                path.unlink()
            raise
    return head, tree, list(files)


def execute(action, root):
    folder = root / ".backup"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.mkdir(mode=0o700, exist_ok=True)
    with ExitStack() as locks:
        if action == "restore":
            locks.enter_context(lock(folder / "watch.lock"))
        locks.enter_context(lock(folder / "sync.lock"))
        state = read_state(root)
        if action == "disable":
            state.update(enabled=False, error=None)
            write_state(root, state)
            return "Automatic backups disabled."
        if action in ("now", "auto") and not state.get("enabled"):
            if action == "auto":
                return ""
            raise BackupError("First run python3 backup.py enable.")
        try:
            with tempfile.TemporaryDirectory(prefix="prepfox-backup-") as temp:
                verify_repo(temp, write=action != "restore")
                repo = SnapshotRepo(temp)
                previous = state.get("commit")
                if action == "restore":
                    head, tree, names = restore(root, repo)
                    message = "Restored"
                else:
                    head, tree, names = upload(root, repo, state)
                    message = "Verified" if previous == head else "Backed up"
        except (BackupError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            error = str(exc) if isinstance(exc, BackupError) else "Check file permissions and JSON integrity."
            if action != "restore":
                state.update(error=error, checked=now())
                write_state(root, state)
            raise BackupError(error) from None
        state.pop("pending", None)
        state.update(enabled=True, commit=head, tree=tree, files=names, verified=now() if head else None,
                     checked=now(), error=None)
        write_state(root, state)
        if not head:
            return "Enabled. Waiting for the first practice file."
        return f"{message} {', '.join(names)} · https://github.com/{REPO}/commit/{head}"


def watch(root):
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # run.sh stops Streamlit first, then signals us.
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / ".backup").mkdir(mode=0o700, exist_ok=True)
    with lock(root / ".backup" / "watch.lock"):
        while True:
            final = stop.is_set()
            try:
                message = execute("auto", root)
                if message and (final or not message.startswith("Verified")):
                    print("PrepFox backup:", message, flush=True)
            except (BackupError, OSError, ValueError) as exc:
                error = str(exc) if isinstance(exc, BackupError) else "Cannot access local backup state."
                print("PrepFox backup:", error, file=sys.stderr, flush=True)
            if final:
                return
            stop.wait(INTERVAL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enable", "now", "status", "disable", "restore", "watch"))
    action = parser.parse_args().action
    root = data_dir()
    try:
        if action == "watch":
            watch(root)
        elif action == "status":
            print(status(root))
        else:
            print(execute(action, root))
    except (BackupError, OSError, ValueError) as exc:
        sys.exit(str(exc) if isinstance(exc, BackupError) else "Cannot access local backup state.")


if __name__ == "__main__":
    main()
