"""Background work uses snapshots of inputs and the locked JSON store, never Streamlit."""
import random
import threading
import uuid
from concurrent.futures import CancelledError, ThreadPoolExecutor

import eiken
import learning
from diagnostics import log_event
from generation import GenerationJob
from providers import ProviderError
from syllabus import SKILLS, skill_ids

_graders = ThreadPoolExecutor(max_workers=4, thread_name_prefix="grade")


def submit_grade(store, question, answer, provider, model, key):
    def grade():
        try:
            evaluator, skills = (eiken.evaluate, eiken.TASKS) if store.exam == "eiken" else (learning.evaluate, SKILLS)
            result = evaluator(question, answer, skills[question["skill"]], provider, model, key)
            store.add_attempt(question["id"], answer, result, provider, model)
            return result["score"]
        except ProviderError:
            raise
        except Exception:
            log_event(secret=key, operation="grading", provider=provider, model=model,
                      skill_id=question["skill"], question_id=question["id"],
                      status="error", code="processing_or_storage_error")
            raise
    return _graders.submit(grade)


def submit_study_help(store, question, attempt_id, choices, prompt, prefs, key, *, item_number=None):
    """Supplement a saved answer using the configured review model."""
    provider = prefs["evaluator_provider"]
    model = prefs["evaluator_model"]

    def explain():
        try:
            response = eiken.study_response(question, choices, prompt, provider, model, key,
                                            item_number=item_number)
            store.save_study_response(question["id"], attempt_id, response, provider, model,
                                      item_number=item_number)
        except ProviderError:
            raise
        except Exception:
            log_event(secret=key, operation="study_help", provider=provider, model=model,
                      skill_id=question["skill"], question_id=question["id"],
                      status="error", code="processing_or_storage_error")
            raise

    return _graders.submit(explain)


class Batch:
    def __init__(self, store, scope, total, prefs, key):
        self.scope, self.total = scope, total
        self.model = prefs["writer_model"]
        self.saved, self.errors = [], []
        self.cancelled = False
        self.current = None
        self.lock = threading.Lock()
        self.worker = threading.Thread(target=self._run, args=(store, prefs, key), daemon=True)
        self.worker.start()

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.current:
                self.current.cancel()

    def _run(self, store, prefs, key):
        is_eiken = store.exam == "eiken"
        skills = eiken.TASKS if is_eiken else SKILLS
        candidates = ([self.scope] if self.scope else list(skills)) if is_eiken else skill_ids(self.scope)
        for _ in range(self.total):
            if self.cancelled:
                return
            try:
                counts = dict.fromkeys(candidates, 0)
                existing = store.questions(self.scope)
                for q in existing:
                    if q["skill"] in counts:
                        counts[q["skill"]] += 1
                minimum = min(counts.values())
                skill = random.choice([i for i,n in counts.items() if n == minimum])
                # Correlate generation logs without reserving a per-skill number
                # until the question is saved under the store lock.
                payload = dict(question_id=uuid.uuid4().hex, skill=skills[skill], provider=prefs["writer_provider"], model=self.model,
                               key=key, difficulty=prefs["difficulty"],
                               previous=[q["body"] for q in existing if q["skill"] == skill][:10])
                with self.lock:
                    if self.cancelled:
                        return
                    self.current = GenerationJob(payload, self.scope)
                body, reference = self.current.result()
                with self.lock:
                    if self.cancelled:
                        return
                    ident = store.add_question(skill, body, reference, payload["provider"],
                                               self.model, payload["difficulty"], ident=payload["question_id"])
                    self.saved.append((skill, ident))
            except CancelledError:
                return
            except ProviderError as exc:
                self.errors.append(eiken.error_message(exc) if is_eiken else str(exc))
            except Exception:
                self.errors.append("Could not generate or save the prompt." if is_eiken else "問題の生成または保存に失敗しました。")
