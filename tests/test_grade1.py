"""Grade 1 catalogue, format contracts and end-to-end practice flows."""
import copy
import io
from importlib.util import find_spec
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs
import wave

from streamlit.testing.v1 import AppTest

import eiken
import grade1 as g
from grade1_samples import SAMPLES
import listening_audio
from providers import ResponseFormatError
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
                        self.assertEqual(len(app.radio), task["size"])
                        self.assertTrue(all(len(r.options) == 4 for r in app.radio))
                    elif area == "writing":
                        self.assertEqual(len(app.text_area), 1)
                    elif task["id"] == g.SPEECH:
                        self.assertEqual(len(app.radio[0].options), 5)
                    self.follow(app, name)
            self.follow(app, "Grade 1")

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
