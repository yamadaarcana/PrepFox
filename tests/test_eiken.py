"""Offline regression coverage for Grade 1 writing and AWS isolation."""
import io
import json
import os
from concurrent.futures import wait
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import streamlit as st
from streamlit.testing.v1 import AppTest

import eiken
import generation
import jobs
from diagnostics import log_event, read_logs
from providers import ResponseFormatError
from store import Store


def review(skill):
    return {"scores": {"content": 7, "organization": 6, "vocabulary": 8, "grammar": 4},
            "feedback": "Use a more precise verb.", "example_answer": eiken.SAMPLES[skill][1]}


class WritingTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"PREPFOX_DATA_DIR": folder}))
        self.store = Store(exam="eiken")

    def test_samples_and_word_count(self):
        self.assertEqual(eiken.word_count("One, two… it's high-quality. We’ll go!"), 6)
        self.assertEqual(eiken.word_count("  ... "), 0)
        self.assertFalse((self.store.path.parent / "study.json").exists())
        self.assertEqual({q["skill"] for q in self.store.questions()}, set(eiken.TASKS))
        for q in self.store.questions():
            if q["skill"] not in eiken.SAMPLES:
                continue
            low, high = eiken.TASKS[q["skill"]]["words"]
            self.assertTrue(low <= eiken.word_count(q["expected"]) <= high)
            self.assertEqual(q["number"], 1)
        self.assertGreater(eiken.word_count(eiken.SAMPLES[eiken.SUMMARY][0]), 250)

    def test_data_settings_and_logs_are_isolated(self):
        aws = Store()
        aws.bookmark("sample-0012", True)
        original = aws.path.read_bytes()
        log_event(operation="grading", skill_id="1.1.1", status="started")
        self.store.save_settings({"writer_model": "test-writer"})
        q = self.store.questions(eiken.ESSAY)[0]
        self.store.bookmark(q["id"], True)
        with patch("learning.ask", return_value=review(eiken.ESSAY)) as ask:
            score = jobs.submit_grade(self.store, q, "My own text", "ChatGPT", "mock", "").result(5)
        self.assertEqual(score, 25)
        self.assertIn("three distinct reasons", ask.call_args.args[2])
        self.assertEqual(ask.call_args.args[3]["word_count"], 3)
        self.assertEqual(len(read_logs()), 1)
        self.assertEqual(len(read_logs("eiken")), 2)
        self.assertNotIn("My own text", str(read_logs("eiken")))
        self.assertEqual(self.store.stats()["average_score"], 25)
        self.assertEqual(Store(exam="eiken").questions(bookmarked=True)[0]["id"], q["id"])
        self.store.delete_question(q["id"])
        self.assertFalse(Store(exam="eiken").questions(eiken.ESSAY))
        self.assertFalse(self.store.attempts(q["id"]))
        self.assertNotIn("sample-0012", self.store.export())
        with self.assertRaises(ValueError):
            Store(aws.path, exam="eiken")
        self.assertEqual(aws.path.read_bytes(), original)

    def test_invalid_reviews_retry_once_without_saving(self):
        q = self.store.questions(eiken.SUMMARY)[0]
        valid = review(eiken.SUMMARY)
        for data in (dict(valid, scores={"grammar": 4}), dict(valid, example_answer="Too short."),
                     dict(valid, scores=valid["scores"] | {"content": 9}),
                     dict(valid, scores=valid["scores"] | {"content": True})):
            with patch("learning.ask", return_value=data) as ask:
                with self.assertRaises(ResponseFormatError):
                    jobs.submit_grade(self.store, q, "Text", "ChatGPT", "mock", "").result(5)
                self.assertEqual(ask.call_count, 2)
        self.assertFalse(self.store.attempts(q["id"]))

    def test_out_of_range_model_answer_retries_with_length_guidance(self):
        task = eiken.TASKS[eiken.ESSAY]
        prompt, reference = eiken.SAMPLES[eiken.ESSAY]
        replies = [dict(question=prompt, expected_answer="Too short."),
                   dict(question=prompt, expected_answer=reference)]
        with patch("learning.ask", side_effect=replies) as ask:
            self.assertEqual(eiken.generate(task, "ChatGPT", "test"), (prompt, reference))
        self.assertIn("invalid_model_length", ask.call_args.args[2])
        self.assertEqual([r["status"] for r in read_logs("eiken")],
                         ["success", "started", "retry", "started"])

    def test_generation_worker_routes_both_tasks(self):
        for skill, (prompt, reference) in eiken.SAMPLES.items():
            payload = dict(skill=eiken.TASKS[skill], provider="ChatGPT", model="test", difficulty="normal")
            reply = dict(question=prompt, expected_answer=reference)
            with patch("learning.ask", return_value=reply) as ask, \
                    patch("sys.stdin", io.StringIO(json.dumps(payload))), \
                    patch("sys.stdout", new_callable=io.StringIO) as output:
                generation.worker()
            self.assertEqual(json.loads(output.getvalue()), dict(question=prompt, reference=reference))
            self.assertIn("EIKEN Grade 1", ask.call_args.args[2])
            self.assertNotIn("AWS", ask.call_args.args[2])
            with patch("learning.ask", return_value=reply):
                with self.assertRaises(ResponseFormatError):
                    eiken.generate(**payload, previous=[prompt])

    def app(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
        app.query_params = {"exam": ["eiken"]}
        app.run()
        self.assertFalse(app.exception)
        return app

    def follow(self, app, label):
        proto = next(x.proto for x in app.get("page_link") if x.proto.label == label)
        app._page_hash = proto.page_script_hash
        app.query_params = parse_qs(proto.query_string)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.query_params["exam"], "eiken")

    def finish(self, app):
        pending = [future for future, _ in app.session_state["eiken_work"]["grades"].values()]
        self.assertFalse(wait(pending, timeout=5).not_done)
        app.run()
        self.assertFalse(app.exception)

    def test_summary_review_draft_recovery_and_navigation(self):
        app = self.app()
        self.follow(app, "Writing")
        self.follow(app, "English Summary")
        ident = self.store.questions(eiken.SUMMARY)[0]["id"]
        self.assertEqual(app.query_params["q"], ident)
        app.button(key=f"bookmark-{ident}").click().run()
        app.text_area[0].input("Some cities adjust their lighting.").run()
        self.follow(app, "Bookmarks (1)")
        self.follow(app, "→")
        self.assertEqual(app.text_area[0].value, "Some cities adjust their lighting.")
        with patch("learning.ask", return_value={}):
            app.button(key=f"review-{ident}").click().run()
            self.finish(app)
        self.assertTrue(app.error)
        self.assertEqual(app.text_area[0].value, "Some cities adjust their lighting.")
        self.assertFalse(self.store.attempts(ident))
        with patch("learning.ask", return_value=review(eiken.SUMMARY)):
            app.button(key=f"review-{ident}").click().run()
            self.finish(app)
        self.assertEqual(app.text_area[0].value, "")
        self.assertTrue(any("25/32" in h.value for h in app.subheader))
        self.assertEqual(len(self.store.attempts(ident)), 1)
        self.follow(app, "History")
        self.follow(app, "→")
        self.assertEqual(app.query_params["q"], ident)
        self.follow(app, "Activity")
        self.assertTrue(any("Attempts 1" in c.value for c in app.caption))
        self.follow(app, "Logs")
        self.assertEqual(set(app.dataframe[0].value["Task"]), {"Writing · English Summary"})
        self.follow(app, "Settings")
        self.assertFalse(app.radio)
        self.assertFalse((self.store.path.parent / "study.json").exists())

    def test_batch_keeps_essay_draft_on_original_prompt(self):
        app = self.app()
        self.follow(app, "Writing")
        self.follow(app, "English Composition")
        ident = app.query_params["q"]
        app.text_area[0].input("Writing in progress.").run()
        app.selectbox(key=f"quantity-{eiken.ESSAY}").select(2).run()
        with patch("jobs.GenerationJob") as mock:
            mock.return_value.result.side_effect = [("First topic", "Reference"), ("Second topic", "Reference")]
            app.button(key=f"gen-{eiken.ESSAY}").click().run()
            job = app.session_state["eiken_work"].get("generation_job")
            if job:
                job.worker.join(5)
            app.run()
            self.assertEqual(mock.call_count, 2)
            self.assertEqual(mock.call_args.args[0]["skill"]["id"], eiken.ESSAY)
        self.assertFalse(app.exception)
        self.assertEqual(app.query_params["q"], ident)
        self.assertEqual(app.text_area[0].value, "Writing in progress.")
        self.assertEqual(len(self.store.questions(eiken.ESSAY)), 3)
        self.follow(app, "History")
        self.follow(app, "→")
        self.assertNotEqual(app.query_params["q"], ident)
        self.assertFalse(app.text_area[0].value)

    def test_saved_browser_exam_and_explicit_links(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15)
        with patch.object(type(st.context), "cookies", {"prepfox_exam": "eiken"}):
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any(h.value == "Overview of test structure" for h in app.header))
            self.assertFalse((self.store.path.parent / "study.json").exists())
            app.query_params = {"scope": ["1.1.1"]}
            app.run()
            self.assertTrue(app.button(key="gen-1.1.1"))
            app.query_params = {"exam": ["aws"]}
            app.run()
            self.assertTrue(app.button(key="gen-"))
            app.query_params = {}
            app.run()
            self.assertTrue(any(h.value == "Overview of test structure" for h in app.header))
            app.get("button_group")[0].select("aws").run()
            self.assertEqual(app.session_state["preferred_exam"], "aws")
            self.assertTrue(app.button(key="gen-"))
            self.assertFalse(app.exception)

    def test_switching_exams_clears_scope_and_preserves_aws(self):
        app = self.app()
        self.follow(app, "Writing")
        self.follow(app, "English Composition")
        app.get("button_group")[0].select("aws").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.query_params, {})
        self.assertTrue(app.button(key="gen-"))
        app.get("button_group")[0].select("eiken").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.query_params, {"exam": "eiken"})
        self.assertEqual(app.session_state["preferred_exam"], "eiken")
        self.assertTrue(any(h.value == "Overview of test structure" for h in app.header))
