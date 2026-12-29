"""Plain-text JSON storage, atomically updated and locked between sessions."""
import fcntl
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULTS = {"writer_provider": "ChatGPT", "writer_model": "gpt-6.2-sol",
            "evaluator_provider": "ChatGPT", "evaluator_model": "gpt-6.2-sol"}

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def timestamp(value):
    return datetime.fromisoformat(value).astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y/%m/%d %H:%M")

def in_scope(skill, prefix):
    return not prefix or skill == prefix or skill.startswith(prefix+".")

def initial_data():
    questions = []
    for ident, skill, body, expected in [
        ("sample-0012", "1.1.1", "An order-processing application needs to preserve event order per customer while preventing duplicate fulfillment. Which AWS messaging and processing patterns would you select, and why?", "SQS FIFO with message group IDs per customer; discuss deduplication windows, durable consumer idempotency and independent groups."),
        ("sample-0013", "1.1.2", "A web application stores user sessions in individual EC2 instances. Users lose sessions during scaling. Propose a stateless design that retains session information.", "Move session state to DynamoDB or ElastiCache; describe expiry, availability and horizontal scaling.")
    ]:
        questions.append(dict(id=ident,skill=skill,body=body,expected=expected,provider="Sample",model="Original practice",created=now(),bookmarked=False))
    return {"schema":1,"questions":questions,"attempts":[],"settings":DEFAULTS.copy()}

class Store:
    def __init__(self, path=None):
        base=Path(os.environ.get("PREPFOX_DATA_DIR", Path(__file__).parent / ".prepfox"))
        self.path=Path(path) if path else base/"study.json"
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.lock=self.path.with_suffix(self.path.suffix+".lock")
        # Only initialize if absent; never silently replace corrupt data.
        with self.transaction(): pass

    @contextmanager
    def transaction(self, write=True):
        fd=os.open(self.lock,os.O_CREAT|os.O_RDWR,0o600)
        with os.fdopen(fd,"w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            absent=not self.path.exists()
            data=initial_data() if absent else json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data,dict) or data.get("schema")!=1 or not isinstance(data.get("questions"),list) or not isinstance(data.get("attempts"),list) or not isinstance(data.get("settings"),dict):
                raise ValueError("Unsupported or damaged PrepFox JSON file. Restore a backup before continuing.")
            before=json.dumps(data,ensure_ascii=False,sort_keys=True) if write else None
            yield data
            if write and (absent or before!=json.dumps(data,ensure_ascii=False,sort_keys=True)):
                self._write(data)

    def _write(self,data):
        fd,name=tempfile.mkstemp(prefix=".study-",suffix=".tmp",dir=self.path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(data,f,ensure_ascii=False,indent=2)
                f.write("\n"); f.flush(); os.fsync(f.fileno())
            os.replace(name,self.path)
            dfd=os.open(self.path.parent,os.O_DIRECTORY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
        finally:
            if os.path.exists(name): os.unlink(name)

    def questions(self, prefix="", bookmarked=False):
        with self.transaction(False) as d:
            return sorted([q for q in d["questions"] if in_scope(q["skill"],prefix) and (not bookmarked or q["bookmarked"])],key=lambda q:(q["created"],q["id"]),reverse=True)

    def get_question(self, ident):
        with self.transaction(False) as d: return next((q for q in d["questions"] if q["id"]==ident),None)

    def add_question(self, skill, body, expected, provider, model):
        ident=uuid.uuid4().hex
        with self.transaction() as d:
            d["questions"].append(dict(id=ident,skill=skill,body=body,expected=expected,provider=provider,model=model,created=now(),bookmarked=False))
        return ident

    def bookmark(self, ident, enabled):
        with self.transaction() as d:
            for q in d["questions"]:
                if q["id"]==ident: q["bookmarked"]=bool(enabled); return
            raise ValueError("Question not found")

    def attempts(self, ident):
        with self.transaction(False) as d:
            return [a for a in reversed(d["attempts"]) if a["question_id"]==ident]

    def add_attempt(self, ident, answer, evaluation, provider, model):
        attempt_id=uuid.uuid4().hex
        with self.transaction() as d:
            if not any(q["id"]==ident for q in d["questions"]): raise ValueError("Question not found")
            d["attempts"].append(dict(id=attempt_id,question_id=ident,answer=answer,score=evaluation["score"],evaluation=evaluation,provider=provider,model=model,created=now()))
        return attempt_id

    def delete_attempts(self, ident):
        with self.transaction() as d:
            d["attempts"]=[a for a in d["attempts"] if a["question_id"]!=ident]

    def stats(self, prefix="", total_skills=0):
        with self.transaction(False) as d:
            questions=[q for q in d["questions"] if in_scope(q["skill"],prefix)]
            by_id={q["id"]:q for q in questions}
            attempts=[a for a in d["attempts"] if a["question_id"] in by_id]
            latest={}
            for a in attempts: latest[a["question_id"]]=a
            by_skill={}
            for ident,a in latest.items(): by_skill.setdefault(by_id[ident]["skill"],[]).append(a["score"])
            averages=[sum(v)/len(v) for v in by_skill.values()]
            return dict(questions=len(questions), attempts=len(attempts), mastery=round(sum(averages)/len(averages)) if averages else None,covered=len(averages),total=total_skills)

    def settings(self):
        with self.transaction(False) as d: return DEFAULTS | {k:v for k,v in d["settings"].items() if k in DEFAULTS}

    def save_settings(self, values):
        with self.transaction() as d: d["settings"].update({k:v for k,v in values.items() if k in DEFAULTS})

    def export(self):
        with self.transaction(False) as d: return json.dumps(d,ensure_ascii=False,indent=2)+"\n"
