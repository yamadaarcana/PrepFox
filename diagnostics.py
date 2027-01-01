"""Small, private, bounded JSONL log shared by the app and generation worker."""
import fcntl
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

MAX_BYTES = 1_000_000
MAX_RECORDS = 1000
_META = {"request_id", "operation", "provider", "model", "skill_id", "question_id",
         "attempt", "status", "duration_ms", "code", "response_chars", "json_line",
         "json_column", "http_status", "exit_code", "finish_reason"}

def log_path(exam="aws"):
    base = Path(os.environ.get("PREPFOX_DATA_DIR", Path(__file__).parent / ".prepfox"))
    return base / ("eiken-grade1-ai.jsonl" if exam == "eiken" else "ai.jsonl")

def log_event(*, secret="", **fields):
    """Best-effort diagnostics: never log prompts, raw replies, keys or stderr."""
    try:
        path = log_path("eiken" if str(fields.get("skill_id")).startswith("eiken1.") else "aws")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        record = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        secrets = [value for value in (secret, os.environ.get("NANOGPT_API_KEY", "")) if value]
        for name, value in fields.items():
            if name not in _META or value is None:
                continue
            if isinstance(value, str):
                for key in secrets:
                    value = value.replace(key, "[redacted]")
                # Provider/model identifiers and internal codes should be single-line.
                value = re.sub(r"[\x00-\x1f\x7f]", " ", value)[:200]
            elif type(value) is not int:
                continue
            record[name] = value
        line = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
        # A separate lock keeps appending and compaction safe across processes.
        fd = os.open(path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR, 0o600)
        with os.fdopen(fd, "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lines = []
            size = 0
            if path.exists():
                with path.open("rb") as file:
                    size = file.seek(0, os.SEEK_END)
                    file.seek(max(0, size - MAX_BYTES))
                    if size > MAX_BYTES:
                        file.readline()
                    lines = file.read().splitlines(keepends=True)
            incomplete = bool(lines and not lines[-1].endswith(b"\n"))
            if not incomplete and len(lines) < MAX_RECORDS and size + len(line) <= MAX_BYTES:
                # The usual path never rewrites previous records.
                fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
                with os.fdopen(fd, "ab") as file:
                    os.fchmod(file.fileno(), 0o600)
                    file.write(line)
            else:
                if incomplete:
                    lines.pop()
                lines = (lines + [line])[-MAX_RECORDS:]
                total = sum(map(len, lines))
                while total > MAX_BYTES and lines:
                    total -= len(lines.pop(0))
                tmp = None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".ai-log-", delete=False) as file:
                        tmp = Path(file.name)
                        file.write(b"".join(lines))
                    os.replace(tmp, path)
                finally:
                    if tmp is not None:
                        tmp.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError):
        # Diagnostics must never prevent grading or saving an answer.
        return False
    return True

def read_logs(exam="aws"):
    path = log_path(exam)
    try:
        if not path.exists():
            return []
        fd = os.open(path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR, 0o600)
        with os.fdopen(fd, "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            with path.open("rb") as file:
                size = file.seek(0, os.SEEK_END)
                file.seek(max(0, size - MAX_BYTES))
                if size > MAX_BYTES:
                    file.readline()
                lines = file.read().splitlines()
    except FileNotFoundError:
        return []
    records = []
    for line in reversed(lines[-MAX_RECORDS:]):
        try:
            record = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if isinstance(record, dict) and isinstance(record.get("created"), str):
            records.append(record)
    return records
