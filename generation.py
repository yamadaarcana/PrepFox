"""Cancelable generation subprocess; only the Streamlit session writes questions."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import Future, CancelledError
from pathlib import Path

import grade1
from providers import ProviderError


class GenerationJob:
    """A per-session job. Credentials travel over stdin, never argv or disk."""
    def __init__(self, payload, scope="", *, command=None):
        self.scope = scope
        self.skill_id = payload["skill"]["id"]
        self.provider = payload["provider"]
        self.model = payload["model"]
        self.difficulty = payload["difficulty"]
        self.future = Future()
        self.cancel_event = threading.Event()
        command = command or [sys.executable, str(Path(__file__).resolve())]
        threading.Thread(target=self._run, args=(payload, command), daemon=True).start()

    def cancel(self):
        self.cancel_event.set()

    @property
    def done(self):
        return self.future.done()

    def result(self):
        if self.cancel_event.is_set():
            raise CancelledError()
        return self.future.result()

    @staticmethod
    def _terminate(proc):
        # Kill the worker and any children (including the Codex CLI).
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.communicate(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
        # A child may have inherited the process group even if the worker exited.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def _run(self, payload, command):
        proc = None
        try:
            if self.cancel_event.is_set():
                raise CancelledError()
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, start_new_session=True)
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            deadline = time.monotonic() + 330
            while True:
                if self.cancel_event.is_set():
                    raise CancelledError()
                if time.monotonic() >= deadline:
                    raise ProviderError("問題生成がタイムアウトしました。")
                try:
                    stdout, _ = proc.communicate(input=data, timeout=.2)
                    break
                except subprocess.TimeoutExpired:
                    data = None  # communicate can be resumed without resending stdin.
            if self.cancel_event.is_set():
                raise CancelledError()
            if proc.returncode or len(stdout) > 100_000:
                raise ProviderError("問題生成に失敗しました。設定を確認してください。")
            output = json.loads(stdout)
            if "error" in output:
                raise ProviderError(output["error"], output.get("code", "provider_error"))
            question, reference = output["question"], output["reference"]
            if not isinstance(question, str) or not question.strip():
                raise ValueError()
            if self.skill_id in grade1.SPECS:
                if not isinstance(reference, dict) or "question" in reference:
                    raise ValueError()
                question, reference = grade1.validate(self.skill_id, dict(question=question, **reference))
            elif not isinstance(reference, str) or not reference.strip():
                raise ValueError()
            self.future.set_result((question, reference))
        except CancelledError:
            if proc is not None:
                self._terminate(proc)
            self.future.cancel()
        except (OSError, ValueError, TypeError, KeyError, ProviderError) as exc:
            if proc is not None and proc.poll() is None:
                self._terminate(proc)
            self.future.set_exception(exc if isinstance(exc, ProviderError) else ProviderError("問題生成に失敗しました。設定を確認してください。"))


def worker():
    import eiken
    import learning
    try:
        payload = json.load(sys.stdin)
        generate = eiken.generate if payload["skill"]["id"] in eiken.TASKS else learning.generate
        question, reference = generate(**payload)
        result = {"question": question, "reference": reference}
    except ProviderError as exc:
        result = {"error": str(exc), "code": exc.code}
    except Exception:
        result = {"error": "問題生成に失敗しました。設定を確認してください。"}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    worker()
