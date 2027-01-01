"""Grade 1 catalogue, format contracts and end-to-end practice flows."""
from concurrent.futures import wait
import copy
import io
from importlib.util import find_spec
import json
import os
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs
import wave

from streamlit.testing.v1 import AppTest

import eiken
import grade1 as g
from grade1_samples import SAMPLES
import listening_audio
from diagnostics import read_logs
from providers import ProviderError, ResponseFormatError
from store import Store, initial_data


class Grade1Test(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PREPFOX_DATA_DIR": str(self.folder)}))

    def test_structure_and_examples(self):
        self.assertEqual([sum(t["count"] for t in g.tasks_in(area))
                          for area in ("reading", "writing", "listening")], [35, 2, 27])
        self.assertEqual([t["size"] for t in g.tasks_in("reading")], [1, 3, 3, 4])
        self.assertEqual([t["size"] for t in g.tasks_in("listening")], [1, 2, 1, 2])
        self.assertEqual(set(g.TASKS), set(SAMPLES) | set(eiken.SAMPLES))
        self.assertEqual(set(SAMPLES), set(g.SPECS))
        for skill, sample in SAMPLES.items():
            with self.subTest(skill=skill), patch("learning.ask", return_value=sample) as ask:
                question, reference = eiken.generate(g.TASKS[skill], "ChatGPT", "test")
                self.assertEqual({"question": question, **reference}, sample)
                self.assertIn(g.SPECS[skill], ask.call_args.args[2])
                self.assertEqual(set(ask.call_args.kwargs["schema"]["properties"]), set(sample))
                if "items" in sample:
                    self.assertEqual(len(sample["items"]), g.TASKS[skill]["size"])
                    for item in sample["items"]:
                        self.assertEqual(len(set(item["options"])), 4)
                        self.assertIn(item["correct"], range(1, 5))

    def test_broken_generated_formats_are_rejected(self):
        for skill, mutate in [
            (g.GAPS, lambda s: s.update(question=s["question"].replace("[2]", "[1]"))),
            (g.PASSAGE, lambda s: s["items"].pop()),
            (g.EXTENDED, lambda s: s["items"][0].update(correct=0)),
            (g.SENTENCE, lambda s: s["items"][0].update(correct=True)),
            (g.MONOLOGUE, lambda s: s["items"][0].update(options=["Only one"] * 4)),
            (g.INTERVIEW, lambda s: s.update(transcript=s["transcript"].replace("B: ", "A: "))),
            (g.DIALOGUE, lambda s: s.pop("transcript")),
            (g.SPEECH, lambda s: s["topics"].pop()),
            (g.FOLLOW_UP, lambda s: s.update(questions=["Same?"] * 4)),
        ]:
            sample = copy.deepcopy(SAMPLES[skill])
            mutate(sample)
            with self.subTest(skill=skill), self.assertRaises(ResponseFormatError):
                g.validate(skill, sample)

    def test_upgrade_keeps_records_and_respects_deletions(self):
        old = initial_data("eiken")
        old["questions"] = [q for q in old["questions"] if q["skill"] == g.SUMMARY]
        old["deleted_number_max"] = {g.ESSAY: 3}
        old["questions"][0].update(bookmarked=True, number=6)
        old["settings"]["writer_model"] = "custom"
        old["attempts"] = [dict(question_id=old["questions"][0]["id"], answer="Previous answer",
                                score=25, evaluation={"score": 25}, created="2026-12-31T10:00:00+00:00")]
        path = self.folder / "eiken-grade1.json"
        path.write_text(json.dumps(old), encoding="utf-8")
        store = Store(exam="eiken")
        self.assertEqual(store.settings()["writer_model"], "custom")
        self.assertEqual(store.questions(g.SUMMARY), old["questions"])
        self.assertFalse(store.questions(g.ESSAY))
        self.assertEqual(store.attempts(old["questions"][0]["id"]), old["attempts"])
        self.assertEqual(len(store.questions()), 12)
        store.delete_question(store.questions(g.GAPS)[0]["id"])
        snapshot = path.read_bytes()
        self.assertFalse(Store(exam="eiken").questions(g.GAPS))
        self.assertEqual(path.read_bytes(), snapshot)
        self.assertFalse((self.folder / "study.json").exists())

    def open(self, scope=None):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
        app.query_params = {"exam": ["eiken"]}
        if scope:
            app.query_params["scope"] = [scope]
        app.run()
        self.assertFalse(app.exception)
        return app

    def follow(self, app, label):
        proto = next(el.proto for el in app.get("page_link") if el.proto.label == label)
        app._page_hash = proto.page_script_hash
        app.query_params = parse_qs(proto.query_string)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.query_params["exam"], "eiken")

    def test_every_area_task_and_breadcrumb(self):
        app = self.open()
        self.assertIn("Overview of test structure", [el.value for el in app.header])
        self.assertEqual([el.value for el in app.subheader], ["First stage", "Second stage"])
        targets = {parse_qs(el.proto.query_string).get("scope", [""])[0] for el in app.get("page_link")}
        self.assertEqual(targets, set(g.AREAS) | set(g.TASKS) | {""})
        for area, (name, _) in g.AREAS.items():
            self.follow(app, name)
            self.assertEqual(app.query_params["scope"], area)
            for task in g.tasks_in(area):
                with self.subTest(task=task["id"]):
                    self.follow(app, task["title"])
                    self.assertEqual(app.query_params["q"], "sample-" + task["id"])
                    if area in ("reading", "listening"):
                        self.assertEqual(len(app.text_area), task["size"] if area == "reading" else 0)
                        self.assertEqual(len(app.radio), task["size"])
                        self.assertTrue(all(len(r.options) == 4 for r in app.radio))
                    elif area == "writing":
                        self.assertEqual(len(app.text_area), 1)
                    elif task["id"] == g.SPEECH:
                        self.assertEqual(len(app.radio[0].options), 5)
                    self.follow(app, name)
            self.follow(app, "Grade 1")

    def test_sentence_study_help_and_retry_are_independent_of_scoring(self):
        app = self.open(g.SENTENCE)
        store = Store(exam="eiken")
        ident = app.query_params["q"]
        prompt = "Why does the second option fail?"
        reply = "Exacerbate means to worsen a problem."
        self.assertEqual(len(app.radio[0].options), 4)
        self.assertIsNone(app.radio[0].value)
        app.text_area[0].input(prompt)
        with patch("learning.ask") as ask:
            next(b for b in app.button if b.label == "Check answer").click().run()
            self.assertTrue(app.warning)
            self.assertEqual(store.attempts(ident), [])
            ask.assert_not_called()

        # The explanation can arrive after the next answer has been saved.
        release = Event()
        with patch("learning.ask", side_effect=lambda *a, **kw: release.wait(10) and
                   {"response": reply, "score": 1, "correct": 2}) as ask:
            try:
                app.radio[0].set_value(2)
                next(b for b in app.button if b.label == "Check answer").click().run()
                self.assertFalse(app.exception)
                first, = store.attempts(ident)
                self.assertEqual((first["score"], first["provider"]), (0, "Local"))
                self.assertEqual(first["evaluation"]["study_prompt"], prompt)
                future = app.session_state["eiken_work"]["study_jobs"][first["id"]]
                latest = next(x for x in app.get("flex_container")
                              if x.proto.id.endswith("-attempt-pane-" + first["id"]))
                self.assertEqual(len(latest.get("radio")[0].options), 4)
                self.assertIsNone(latest.get("radio")[0].value)
                self.assertEqual(latest.get("text_area")[0].value, "")
                latest.get("radio")[0].set_value(3)
                latest.get("text_area")[0].input("   ")
                next(b for b in latest.get("button") if b.label == "Check again").click().run()
                self.assertFalse(app.exception)
            finally:
                release.set()
            future.result(timeout=5)
            app.run()
            ask.assert_called_once()
            payload = ask.call_args.args[3]
            self.assertEqual(payload["study_prompt"], prompt)
            self.assertEqual((payload["selected_option"], payload["correct_option"]), (2, 3))
            self.assertNotIn("attempts", payload)
        self.assertFalse(app.exception)
        newest, original = store.attempts(ident)
        self.assertEqual([newest["score"], original["score"]], [1, 0])
        self.assertNotIn("study_prompt", newest["evaluation"])
        self.assertEqual(original["evaluation"]["study_response"], reply)
        self.assertEqual(store.get_question(ident)["expected"]["items"][0]["correct"], 3)
        self.assertEqual(len(app.radio), 1)
        self.assertTrue(any(x.label.startswith("Attempt 1 · Incorrect") for x in app.expander))
        logs = read_logs("eiken")
        self.assertEqual(logs[0]["operation"], "study_help")
        self.assertNotIn(prompt, str(logs))
        self.assertNotIn(reply, str(logs))

    def test_failed_explanation_can_retry_without_rescoring(self):
        app = self.open(g.SENTENCE)
        store = Store(exam="eiken")
        ident = app.query_params["q"]

        app.radio[0].set_value(1)
        next(b for b in app.button if b.label == "Check answer").click().run()
        first, = store.attempts(ident)
        app.radio[0].set_value(3)
        app.text_area[0].input("Give a synonym.")
        with patch("learning.ask", side_effect=ProviderError("Offline")):
            next(b for b in app.button if b.label == "Check again").click().run()
            self.finish_study_help(app)
        attempt, previous = store.attempts(ident)
        self.assertEqual(first, previous)
        self.assertEqual(attempt["score"], 1)
        self.assertTrue(any("score is saved" in w.value for w in app.warning))
        with patch("learning.ask", return_value={"response": "Ease."}):
            app.button(key="retry-study-" + attempt["id"]).click().run()
            self.finish_study_help(app)
        updated, previous = store.attempts(ident)
        self.assertEqual(first, previous)
        self.assertEqual(updated["id"], attempt["id"])
        self.assertEqual(updated["evaluation"]["study_response"], "Ease.")
        self.assertEqual(updated["score"], 1)
        store.delete_question(ident)
        store.save_study_response(ident, attempt["id"], "Late reply", "ChatGPT", "test")
        self.assertFalse(store.attempts(ident))

    def finish_study_help(self, app):
        jobs = app.session_state["eiken_work"]["study_jobs"]
        self.assertFalse(wait(list(jobs.values()), timeout=5).not_done)
        app.run()
        self.assertFalse(app.exception)

    def test_passage_help_is_scoped_to_each_item_and_attempt(self):
        store = Store(exam="eiken")
        for skill in (g.GAPS, g.PASSAGE, g.EXTENDED):
            with self.subTest(skill=skill):
                app = self.open(skill)
                ident = app.query_params["q"]
                sample = SAMPLES[skill]
                items = sample["items"]
                size = len(items)
                choices = [item["correct"] for item in items]
                choices[-1] = choices[-1] % 4 + 1
                for radio, choice in zip(app.radio, choices):
                    radio.set_value(choice)
                app.text_area[0].input("Explain the first clue.")
                app.text_area[1].input("   ")
                app.text_area[-1].input("Explain my final choice.")

                def answer(provider, model, system, payload, key, **kwargs):
                    return {"response": f'Reply for {payload["item_number"]}', "score": 0}

                with patch("learning.ask", side_effect=answer) as ask:
                    next(b for b in app.button if b.label == "Check answers").click().run()
                    self.finish_study_help(app)
                self.assertEqual(ask.call_count, 2)
                payloads = {call.args[3]["item_number"]: call.args[3] for call in ask.call_args_list}
                self.assertEqual(set(payloads), {1, size})
                first, = store.attempts(ident)
                self.assertEqual(first["score"], size - 1)
                entries = first["evaluation"]["study_items"]
                self.assertEqual(set(entries), {"1", str(size)})
                for i, text in [(1, "Explain the first clue."), (size, "Explain my final choice.")]:
                    payload = payloads[i]
                    self.assertEqual(payload["skill"]["id"], skill)
                    self.assertEqual(payload["passage"], sample["question"])
                    self.assertEqual(payload["stem"], items[i-1]["stem"])
                    self.assertEqual(payload["options"], items[i-1]["options"])
                    self.assertEqual(payload["correct_option"], items[i-1]["correct"])
                    self.assertEqual(payload["selected_option"], choices[i-1])
                    self.assertEqual(payload["study_prompt"], text)
                    self.assertEqual(entries[str(i)]["study_prompt"], text)
                    self.assertEqual(entries[str(i)]["study_response"], f"Reply for {i}")

                latest = next(x for x in app.get("flex_container")
                              if x.proto.id.endswith("-attempt-pane-" + first["id"]))
                self.assertEqual(len(latest.get("radio")), size)
                self.assertEqual(len(latest.get("text_area")), size)
                self.assertTrue(all(not box.value for box in app.text_area))
                self.assertTrue(all(r.value is None and len(r.options) == 4 for r in app.radio))
                for radio, item in zip(app.radio, items):
                    radio.set_value(item["correct"])
                with patch("learning.ask") as ask:
                    next(b for b in app.button if b.label == "Check again").click().run()
                    self.assertFalse(app.exception)
                    ask.assert_not_called()
                latest, previous = store.attempts(ident)
                self.assertEqual(latest["score"], size)
                self.assertNotIn("study_items", latest["evaluation"])
                self.assertEqual(previous, first)

    def test_retry_one_passage_explanation_keeps_other_replies_and_score(self):
        app = self.open(g.PASSAGE)
        ident = app.query_params["q"]
        store = Store(exam="eiken")
        for radio in app.radio:
            radio.set_value(1)
        app.text_area[0].input("Explain this.")
        app.text_area[1].input("Give evidence.")

        def answer(provider, model, system, payload, key, **kwargs):
            if payload["item_number"] == 2:
                raise ProviderError("Offline")
            return {"response": "First explanation."}

        with patch("learning.ask", side_effect=answer):
            next(b for b in app.button if b.label == "Check answers").click().run()
            self.finish_study_help(app)
        original, = store.attempts(ident)
        self.assertNotIn("study_response", original["evaluation"]["study_items"]["2"])
        with patch("learning.ask", return_value={"response": "Second explanation."}) as ask:
            next(b for b in app.button if b.label == "Retry explanation").click().run()
            self.finish_study_help(app)
            ask.assert_called_once()
            self.assertEqual(ask.call_args.args[3]["item_number"], 2)
        updated, = store.attempts(ident)
        self.assertEqual((updated["id"], updated["score"]), (original["id"], original["score"]))
        entries = updated["evaluation"]["study_items"]
        self.assertEqual(entries["1"]["study_response"], "First explanation.")
        self.assertEqual(entries["2"]["study_response"], "Second explanation.")

    def test_generation_renders_all_questions_and_releases_controls(self):
        app = self.open(g.SENTENCE)
        store = Store(exam="eiken")
        original = app.query_params["q"]
        sample = store.get_question(original)
        app.selectbox(key=f"quantity-{g.SENTENCE}").select(2).run()
        release = Event()
        with patch("jobs.GenerationJob") as mock:
            mock.return_value.result.side_effect = lambda: release.wait(10) and (sample["body"], sample["expected"])
            try:
                app.button(key=f"gen-{g.SENTENCE}").click().run()
                batch = app.session_state["eiken_work"]["generation_job"]
                timer = app.button(key="cancel-generation")._fragment_id
            finally:
                release.set()
            batch.worker.join(5)
            self.assertEqual(len(batch.saved), 2)
            app._run(fragment_id=timer)
        self.assertFalse(app.exception)
        self.assertNotIn("generation_job", app.session_state["eiken_work"])
        self.assertFalse(app.button(key=f"gen-{g.SENTENCE}").disabled)
        self.assertFalse(app.success)
        self.assertEqual(app.query_params["q"], batch.saved[-1][1])
        self.assertEqual([h.value for h in app.subheader], [f"Sentence completion #{n}" for n in (3, 2, 1)])
        self.assertEqual(len(app.radio), 3)
        self.assertEqual(len(app.text_area), 3)
        app.query_params["q"] = original
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual([h.value for h in app.subheader], [f"Sentence completion #{n}" for n in (1, 3, 2)])
        self.assertFalse(app.get("toast"))
        app.radio[-1].set_value(3)
        [b for b in app.button if b.label == "Check answer"][-1].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(store.attempts(batch.saved[0][1])), 1)
        self.assertFalse(store.attempts(original))

    def test_multiple_questions_in_every_task(self):
        store = Store(exam="eiken")
        for skill, task in g.TASKS.items():
            with self.subTest(skill=skill):
                original, = store.questions(skill)
                new_id = store.add_question(skill, original["body"], original["expected"], "ChatGPT", "test")
                app = self.open(skill)
                self.assertEqual(app.query_params["q"], new_id)
                panes = [x for x in app.get("flex_container") if "-question-pane-" in x.proto.id]
                self.assertEqual(len(panes), 2)
                if task["area"] in ("reading", "listening"):
                    self.assertEqual(len(app.radio), 2 * task["size"])
                elif task["area"] == "writing":
                    self.assertEqual(len(app.text_area), 2)
                elif skill == g.SPEECH:
                    for radio in app.radio:
                        radio.set_value(0)
                    app.run()
                    self.assertFalse(app.exception)
                    self.assertEqual(len(app.get("audio_input")), 2)

    def test_inline_choice_scoring_history_and_bookmarks(self):
        app = self.open(g.GAPS)
        store = Store(exam="eiken")
        ident = app.query_params["q"]
        def submit():
            next(b for b in app.button if b.label == "Check answers").click().run()
            self.assertFalse(app.exception)
        submit()
        self.assertTrue(app.warning)
        self.assertFalse(store.attempts(ident))
        for radio, value in zip(app.radio, [2, 4, 3]):
            radio.set_value(value)
        submit()
        attempt = store.attempts(ident)[0]
        self.assertEqual(attempt["score"], 2)
        self.assertEqual(attempt["evaluation"]["choices"], [2, 4, 3])
        self.assertTrue(any("2/3 correct" in e.label for e in app.expander))
        self.assertTrue(all(r.value is None for r in app.radio))
        app.button(key=f"bookmark-{ident}").click().run()
        self.follow(app, "Bookmarks (1)")
        self.follow(app, "→")
        self.assertEqual(app.query_params["q"], ident)
        self.assertEqual(len(app.radio), 3)
        self.follow(app, "Reading")
        self.assertTrue(any("2/3" in m.value for m in app.markdown))

    def test_speech_card_and_review_have_no_numeric_score(self):
        app = self.open(g.SPEECH)
        app.radio[0].set_value(2).run()
        self.assertFalse(app.exception)
        self.assertEqual(len([x for x in app.expander if x.label.startswith("Examiner question")]), 4)
        app.text_area[0].input("Add a concrete example.")
        next(b for b in app.button if b.label == "Log speaking practice").click().run()
        self.assertFalse(app.exception)
        store = Store(exam="eiken")
        attempt = store.attempts(app.query_params["q"])[0]
        self.assertIsNone(attempt["score"])
        self.assertEqual(attempt["evaluation"]["topic"], SAMPLES[g.SPEECH]["topics"][2]["topic"])
        self.assertEqual(store.stats(g.SPEECH)["attempts"], 1)
        self.assertIsNone(store.stats()["average_score"])
        self.follow(app, "Speaking")
        self.follow(app, "Q&A")
        self.assertEqual(len(app.get("audio_input")), 1)

    @unittest.skipUnless(find_spec("espeakng_loader"), "Optional server voice unavailable")
    def test_offline_playback(self):
        data = SAMPLES[g.DIALOGUE]
        audio = listening_audio.render(data["transcript"], [data["items"][0]["stem"]])
        with wave.open(io.BytesIO(audio)) as wav:
            self.assertGreater(wav.getnframes(), 20 * wav.getframerate())
            self.assertEqual(wav.getnchannels(), 1)
            self.assertTrue(any(wav.readframes(wav.getnframes())))
