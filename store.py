"""Plain-text JSON storage, atomically updated and locked between sessions."""
import fcntl
import json
import os
import tempfile
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from difficulty import DEFAULT_DIFFICULTY, normalize_difficulty

JST = ZoneInfo("Asia/Tokyo")

DEFAULTS = {"writer_provider": "ChatGPT", "writer_model": "gpt-6.2-sol",
            "evaluator_provider": "ChatGPT", "evaluator_model": "gpt-6.2-sol", "difficulty": DEFAULT_DIFFICULTY}

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def timestamp(value):
    return datetime.fromisoformat(value).astimezone(JST).strftime("%Y/%m/%d %H:%M")

def in_scope(skill, prefix):
    return not prefix or skill == prefix or skill.startswith(prefix+".")


def study_entry(evaluation, item_number):
    """Preserve the original single-sentence record and index passage help by item."""
    if item_number == 1 and len(evaluation.get("choices", [])) == 1:
        return evaluation
    return evaluation.get("study_items", {}).get(str(item_number), {})


def initial_data(exam="aws"):
    if exam == "eiken":
        from eiken import SAMPLES
        questions = [
            dict(id=f"sample-{skill}", skill=skill, body=body, expected=expected,
                 provider="Sample", model="Original practice", created=now(),
                 bookmarked=False, difficulty=DEFAULT_DIFFICULTY, number=1)
            for skill, (body, expected) in SAMPLES.items()
        ]
        return {"schema":1, "exam":"eiken", "questions":questions, "attempts":[], "settings":DEFAULTS.copy()}
    questions = []
    for ident, skill, body, expected in [
        ("sample-0012", "1.1.1", "あるオンライン小売企業は、注文の作成、変更、取消イベントを非同期に処理するシステムを AWS 上で運用しています。セール時には通常の約10倍のイベントが発生し、現在は複数のワーカーで処理するため、同じ顧客の注文変更と取消が逆順に処理されることがあります。ワーカーが処理完了の通知を送信する前に停止し、同じ注文の出荷が重複する障害も発生しています。\n\n企業は顧客ごとの順序を維持し、顧客間では処理を並列化したいと考えています。ワーカーの一時停止時にもイベントを失わず、重複出荷を防止する必要があります。メッセージング基盤の運用負荷は最小限に抑えます。どの AWS サービスと処理方式を組み合わせるべきですか。選択理由と障害時の動作も説明してください。", "Amazon SQS FIFO キューを使用し、顧客 ID を MessageGroupId に設定してグループ単位の順序を維持する。複数のグループは並行処理できる。イベント固有 ID を MessageDeduplicationId に使用し、5 分間の送信重複排除を活用する。受信側では処理済みイベント ID を耐久性のあるストアに保存し、条件付き書き込み等で冪等性を確保する。出荷処理にも同じ冪等性キーを渡すなど、外部副作用の二重実行を防ぐ。可視性タイムアウトを処理時間に合わせ、成功後にのみメッセージを削除する。失敗時の再配信と DLQ の運用（順序への影響も含む）を説明する。標準キューは順序保証がないため要件に適さない。"),
        ("sample-0013", "1.1.2", "ある旅行予約会社は、Application Load Balancer の背後に複数のアベイラビリティーゾーンにまたがる Amazon EC2 Auto Scaling グループを配置しています。アプリケーションは認証済みユーザーの検索条件や予約途中の状態を各インスタンスのローカルメモリに保存しており、セッション固定を有効にしています。繁忙期には負荷が急増し、スケールインやインスタンス障害が発生すると予約途中の情報が失われ、ユーザーが操作をやり直す必要があります。\n\n会社は既存アプリケーションの変更を最小限にし、任意のインスタンスで同じセッションを継続できるようにしたいと考えています。期限切れのセッションは自動的に削除し、単一インスタンスの障害で予約が中断されないようにします。運用工数を抑えるにはどのような設計を採用すべきですか。理由と障害時の動作を説明してください。", "セッション ID をクライアント側 Cookie で安全に管理し、状態をマネージドな外部ストアに保存する。Amazon DynamoDB を使う場合はセッション ID をパーティションキーにし、TTL 属性とアプリケーション側の有効期限検証を組み合わせる（TTL による物理削除は即時ではない）。必要な読み取り整合性と同時更新制御を選択する。ALB のスティッキーセッションを不要にし、任意の EC2 インスタンスで読み書きできるようにする。最小限の変更で実現できる低遅延の代替として、Multi-AZ 構成の ElastiCache とキー TTL を検討できるが、フェイルオーバー時のデータ損失許容度を確認する。")
    ]:
        questions.append(dict(id=ident,skill=skill,body=body,expected=expected,provider="Sample",model="Original practice",created=now(),bookmarked=False,difficulty=DEFAULT_DIFFICULTY,number=1))
    return {"schema":1,"questions":questions,"attempts":[],"settings":DEFAULTS.copy()}

class Store:
    def __init__(self, path=None, *, exam="aws"):
        filename = {"aws":"study.json", "eiken":"eiken-grade1.json"}[exam]
        self.exam = exam
        base=Path(os.environ.get("PREPFOX_DATA_DIR", Path(__file__).parent / ".prepfox"))
        self.path=Path(path) if path else base/filename
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.lock=self.path.with_suffix(self.path.suffix+".lock")
        # Only initialize if absent; never silently replace corrupt data.
        with self.transaction() as data:
            if self.exam == "aws":
                self._localize_samples(data)
            elif not data.get("grade1_formats"):
                self._add_grade1_formats(data)
            self._number_questions(data)

    @staticmethod
    def _add_grade1_formats(data):
        """Seed only the new formats once, including for writing-only installations."""
        from grade1 import validate
        from grade1_samples import SAMPLES

        known = {q["skill"] for q in data["questions"]} | set(data.get("deleted_number_max", {}))
        added = []
        for skill, sample in SAMPLES.items():
            if skill in known:
                continue
            body, expected = validate(skill, sample)
            added.append(dict(id=f"sample-{skill}", skill=skill, body=body, expected=expected,
                              provider="Sample", model="Original practice", created=now(),
                              bookmarked=False, difficulty=DEFAULT_DIFFICULTY, number=1))
        data["questions"][:0] = added
        data["grade1_formats"] = 1

    @staticmethod
    def _localize_samples(data):
        old = {
            "sample-0012": ("An order-processing application needs to preserve event order per customer while preventing duplicate fulfillment. Which AWS messaging and processing patterns would you select, and why?", "SQS FIFO with message group IDs per customer; discuss deduplication windows, durable consumer idempotency and independent groups."),
            "sample-0013": ("A web application stores user sessions in individual EC2 instances. Users lose sessions during scaling. Propose a stateless design that retains session information.", "Move session state to DynamoDB or ElastiCache; describe expiry, availability and horizontal scaling."),
        }
        previous_japanese={
            "sample-0012": ('注文処理アプリケーションでは、顧客ごとのイベント順序を維持しつつ、重複した注文処理を防ぐ必要があります。どの AWS メッセージングサービスと処理方式を選択しますか。理由も説明してください。', '顧客ごとにメッセージグループ ID を設定した SQS FIFO を使用する。重複排除期間、コンシューマーの永続的な冪等性、グループ単位の独立した並列処理を説明する。'),
            "sample-0013": ('ウェブアプリケーションは各 EC2 インスタンス内にユーザーセッションを保存しています。スケーリング時にセッションが失われます。セッションを維持できるステートレスな設計を提案してください。', 'セッション状態を DynamoDB または ElastiCache に外部化する。有効期限、可用性、水平スケーリングについて説明する。'),
        }
        attempted={a["question_id"] for a in data["attempts"]}
        localized={q["id"]:q for q in initial_data()["questions"]}
        for q in data["questions"]:
            if q.get("provider")=="Sample" and q["id"] not in attempted and (q.get("body"),q.get("expected")) in (old.get(q["id"]),previous_japanese.get(q["id"])):
                replacement=localized[q["id"]]
                q.update(body=replacement["body"],expected=replacement["expected"],difficulty=DEFAULT_DIFFICULTY)

    @staticmethod
    def _number_questions(data):
        """Assign stable, per-skill display numbers without changing IDs or attempts."""
        used={}
        missing=[]
        for q in data["questions"]:
            numbers=used.setdefault(q["skill"],set())
            n=q.get("number")
            if type(n) is int and n>0 and n not in numbers:
                numbers.add(n)
            else:
                missing.append(q)
        next_number={skill:max(numbers,default=0)+1 for skill,numbers in used.items()}
        # Existing records are appended in creation order. Preserve that order
        # for unnumbered legacy records and never renumber a valid saved number.
        for q in missing:
            skill=q["skill"]
            q["number"]=next_number[skill]
            next_number[skill]+=1

    @contextmanager
    def transaction(self, write=True):
        fd=os.open(self.lock,os.O_CREAT|os.O_RDWR,0o600)
        with os.fdopen(fd,"w") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            absent=not self.path.exists()
            data=initial_data(self.exam) if absent else json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data,dict) or data.get("schema")!=1 or not isinstance(data.get("questions"),list) or not isinstance(data.get("attempts"),list) or not isinstance(data.get("settings"),dict):
                raise ValueError("PrepFox の JSON ファイルが破損しているか、未対応の形式です。バックアップを復元してください。")
            if data.get("exam", "aws") != self.exam:
                raise ValueError("This file belongs to a different exam.")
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

    def questions(self, prefix="", bookmarked=False, *, include_attempts=False):
        with self.transaction(False) as d:
            rows = [q for q in d["questions"] if in_scope(q["skill"], prefix)
                    and (not bookmarked or q["bookmarked"])]
            if include_attempts:
                # One consistent snapshot for all panes, without rereading the file per question.
                by_id = {q["id"]: q for q in rows}
                for q in rows:
                    q["attempts"] = []
                for attempt in reversed(d["attempts"]):
                    if attempt["question_id"] in by_id:
                        by_id[attempt["question_id"]]["attempts"].append(attempt)
            return sorted(rows, key=lambda q: (datetime.fromisoformat(q["created"]), q["id"]), reverse=True)

    def question_rows(self, prefix="", bookmarked=False):
        """One row per question, with its latest saved answer timestamp."""
        with self.transaction(False) as d:
            latest={}
            for attempt in d["attempts"]:
                ident=attempt["question_id"]
                created=attempt["created"]
                when=datetime.fromisoformat(created)
                if ident not in latest or when>latest[ident][0]:
                    latest[ident]=(when,created)
            rows=[dict(q,answered_at=latest[q["id"]][1] if q["id"] in latest else None)
                  for q in d["questions"] if in_scope(q["skill"],prefix) and
                  (not bookmarked or q["bookmarked"])]
            # History interleaves new questions and answers. For events in the
            # same second, prefer the most recently appended question.
            if not bookmarked:
                return sorted(reversed(rows),key=lambda q:datetime.fromisoformat(
                    q["answered_at"] or q["created"]),reverse=True)
            return sorted(rows,key=lambda q:(q["answered_at"] is not None,
                         datetime.fromisoformat(q["answered_at"] or q["created"]),q["id"]),reverse=True)

    def daily_answer_counts(self, year, month):
        """Count saved answer attempts (including repeat answers) by JST day."""
        counts=Counter()
        with self.transaction(False) as d:
            for attempt in d["attempts"]:
                day=datetime.fromisoformat(attempt["created"]).astimezone(JST).date()
                if day.year==year and day.month==month:
                    counts[day.day]+=1
        return dict(counts)

    def get_question(self, ident):
        with self.transaction(False) as d: return next((q for q in d["questions"] if q["id"]==ident),None)

    def add_question(self, skill, body, expected, provider, model, difficulty=DEFAULT_DIFFICULTY, *, ident=None):
        ident=ident or uuid.uuid4().hex
        with self.transaction() as d:
            if any(q["id"]==ident for q in d["questions"]):
                raise ValueError("Duplicate question ID")
            highest_existing=max((q["number"] for q in d["questions"] if q["skill"]==skill),default=0)
            highest_deleted=d.get("deleted_number_max",{}).get(skill,0)
            number=max(highest_existing,highest_deleted)+1
            d["questions"].append(dict(id=ident,skill=skill,body=body,expected=expected,provider=provider,model=model,created=now(),bookmarked=False,difficulty=normalize_difficulty(difficulty),number=number))
        return ident

    def bookmark(self, ident, enabled):
        with self.transaction() as d:
            for q in d["questions"]:
                if q["id"]==ident: q["bookmarked"]=bool(enabled); return
            raise ValueError("問題が見つかりません")

    def attempts(self, ident):
        with self.transaction(False) as d:
            return [a for a in reversed(d["attempts"]) if a["question_id"]==ident]

    def add_attempt(self, ident, answer, evaluation, provider, model):
        attempt_id=uuid.uuid4().hex
        with self.transaction() as d:
            if not any(q["id"]==ident for q in d["questions"]): raise ValueError("問題が見つかりません")
            d["attempts"].append(dict(id=attempt_id,question_id=ident,answer=answer,score=evaluation["score"],evaluation=evaluation,provider=provider,model=model,created=now()))
        return attempt_id

    def save_study_response(self, question_id, attempt_id, response, provider, model, *, item_number=1):
        """Merge each reply into the original item, even when others finish out of order."""
        with self.transaction() as data:
            for attempt in data["attempts"]:
                if attempt["id"] == attempt_id and attempt["question_id"] == question_id:
                    entry = study_entry(attempt["evaluation"], item_number)
                    if entry.get("study_prompt") and not entry.get("study_response"):
                        entry.update(study_response=response, study_provider=provider, study_model=model)
                    return

    def delete_question(self, ident):
        """Atomically delete one question, its bookmark, and every associated attempt."""
        with self.transaction() as d:
            question=next((q for q in d["questions"] if q["id"]==ident),None)
            if question is None:
                return False
            # Keep display numbers stable even when the newest question is removed.
            highest=d.setdefault("deleted_number_max",{})
            skill=question["skill"]
            highest[skill]=max(highest.get(skill,0),question["number"])
            d["questions"]=[q for q in d["questions"] if q["id"]!=ident]
            d["attempts"]=[a for a in d["attempts"] if a["question_id"]!=ident]
            return True

    def delete_attempts(self, ident):
        with self.transaction() as d:
            d["attempts"]=[a for a in d["attempts"] if a["question_id"]!=ident]

    def stats(self, prefix="", total_skills=0):
        with self.transaction(False) as d:
            questions=[q for q in d["questions"] if in_scope(q["skill"],prefix)]
            by_id={q["id"]:q for q in questions}
            attempts=[a for a in d["attempts"] if a["question_id"] in by_id]
            # Self-reviewed speaking has no numeric grade. Avoid mixing raw
            # writing points with scores from differently sized choice sets.
            scored = [a for a in attempts if a["score"] is not None]
            scales = {a["evaluation"].get("max_score", 32 if self.exam == "eiken" else 100)
                      for a in scored}
            latest = {a["question_id"]: a for a in attempts}
            by_skill = {}
            for ident, attempt in latest.items():
                scores = by_skill.setdefault(by_id[ident]["skill"], [])
                if attempt["score"] is not None:
                    scores.append(attempt["score"])
            average = mastery = None
            if len(scales) == 1:
                average = round(sum(a["score"] for a in scored) / len(scored), 1)
                averages = [sum(v) / len(v) for v in by_skill.values() if v]
                if averages:
                    mastery = round(sum(averages) / len(averages))
            return dict(questions=len(questions), attempts=len(attempts), average_score=average,
                        mastery=mastery, covered=len(by_skill), total=total_skills)

    def settings(self):
        with self.transaction(False) as d:
            prefs=DEFAULTS | {k:v for k,v in d["settings"].items() if k in DEFAULTS}
            prefs["difficulty"]=normalize_difficulty(prefs["difficulty"])
            return prefs

    def save_settings(self, values):
        values={k:v for k,v in values.items() if k in DEFAULTS}
        if "difficulty" in values: values["difficulty"]=normalize_difficulty(values["difficulty"])
        with self.transaction() as d: d["settings"].update(values)

    def export(self):
        with self.transaction(False) as d: return json.dumps(d,ensure_ascii=False,indent=2)+"\n"
