import os
from threading import Event
from concurrent.futures import wait, CancelledError
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs
from streamlit.testing.v1 import AppTest
from store import Store
from syllabus import DOMAINS, SKILLS, skill_ids


class FakeJob:
    def __init__(self,payload,scope):
        self.scope=scope
        self.skill_id=payload["skill"]["id"]
        self.provider=payload["provider"]
        self.model=payload["model"]
        self.difficulty=payload["difficulty"]
        self.ready=Event()
        self.cancelled=False
    def cancel(self):
        self.cancelled=True
        self.ready.set()
    def result(self):
        assert self.ready.wait(5)
        if self.cancelled:
            raise CancelledError()
        return "日本語の問題","模範解答"


class TestUI(unittest.TestCase):
    def finish_grading(self,app):
        pending=[f for f,_ in app.session_state["grades"].values()]
        if pending:
            self.assertFalse(wait(pending,timeout=5).not_done)
            app.run()

    def test_batch_and_background_grading(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            app.query_params={"scope":["1.1.1"]}
            app.run()
            quantity=app.selectbox(key="quantity-1.1.1")
            self.assertEqual(quantity.value,1)
            self.assertEqual(quantity.options,["1","2","3","4","5"])
            quantity.select(5).run()
            gate=Event()
            result={"score":80,"scores":{},"feedback":"ok","example_answer":"example"}
            with patch("learning.evaluate",side_effect=lambda *args: gate.wait(5) and result):
                app.text_area(key="answer-text-sample-0012").set_value("draft")
                next(b for b in app.button if b.label=="AI による採点").click().run()
                self.assertTrue(next(b for b in app.button if b.label=="AI による採点").disabled)
                with patch("jobs.GenerationJob") as mock:
                    release=Event()
                    mock.return_value.result.side_effect=lambda: release.wait(5) and ("Q","A")
                    before=len(Store().questions())
                    app.button(key="gen-1.1.1").click().run()
                    batch=app.session_state["generation_job"]
                    self.assertTrue(app.button(key="gen-1.1.1").disabled)
                    self.assertTrue(app.selectbox(key="quantity-1.1.1").disabled)
                    self.follow(app,"履歴")
                    release.set()
                    gate.set()
                    batch.worker.join(5)
                    self.assertEqual(mock.call_count,5)
                    self.assertIn("Q",mock.call_args.args[0]["previous"])
                    self.assertEqual(len(Store().questions()),before+5)
                    self.finish_grading(app)
                    self.assertEqual(len(Store().attempts("sample-0012")),1)
                    self.assertFalse(app.exception)
                    self.assertFalse(app.text_area)

    @staticmethod
    def follow(app,label,scope=None,question=None):
        proto=next(item.proto for item in app.get("page_link")
                   if item.proto.label.strip("*").startswith(label)
                   and (scope is None or parse_qs(item.proto.query_string).get("scope")==[scope])
                   and (question is None or parse_qs(item.proto.query_string).get("q")==[question]))
        app._page_hash=proto.page_script_hash
        app.query_params=parse_qs(proto.query_string)
        app.run()
        assert not app.exception,app.exception

    def test_visual_navigation_keeps_native_links_and_icons(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.assertFalse(app.exception)
            nav={x.proto.label:x.proto for x in app.get("page_link")[:7]}
            for label,icon in (("学習","menu_book"),("履歴","history"),
                               ("ブックマーク (0)","bookmark_border"),("活動履歴","calendar_month"),("Logs","receipt_long"),("設定","settings")):
                self.assertEqual(nav[label].icon,f":material/{icon}:")
            self.assertEqual(app.button(key="gen-").proto.icon,":material/auto_awesome:")
            self.assertTrue(any(".st-key-top_nav" in m.value and "--pf-font" in m.value
                                for m in app.markdown))
            self.follow(app,"履歴")
            self.assertTrue(any(x.type=="flex_container" and x.proto.id.endswith("-nav-active-Questions")
                                for x in app))
            self.follow(app,"🦊 PrepFox")
            self.assertEqual(app.query_params,{})

    def test_navigation_bookmark_answer_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("page_link")),12)
            self.assertFalse(any("保存済み問題を練習" in b.label for b in app.button))
            self.assertTrue(any('問題数' in m.value and '回答数' in m.value and '平均点' in m.value and '学習済みスキル' in m.value and '<progress value="0" max="115"' in m.value for m in app.markdown))
            self.follow(app,"1 ·")
            self.assertTrue(any("分野 1:" in h.value for h in app.header))
            self.assertTrue(any(f'<progress value="0" max="{len(skill_ids("1"))}"' in m.value for m in app.markdown))
            self.assertFalse(any(x.proto.label.startswith("←") for x in app.get("page_link")))
            self.follow(app,"1.1 ·")
            self.assertTrue(any(f'<progress value="0" max="{len(skill_ids("1.1"))}"' in m.value for m in app.markdown))
            domain=DOMAINS[0]
            task=domain["tasks"][0]
            domain_label=f'{domain["id"]} · {domain["title"]}'
            task_label=f'{task["id"]} · {task["title"]}'
            self.assertTrue(any(x.proto.label==domain_label and parse_qs(x.proto.query_string)=={"scope":["1"]} for x in app.get("page_link")))
            self.assertTrue(any(m.value==task_label for m in app.markdown))
            self.follow(app,"1.1.1 ·")
            self.assertEqual(app.button(key="gen-1.1.1").disabled,False)
            self.assertTrue(any(x.proto.label==domain_label and parse_qs(x.proto.query_string)=={"scope":["1"]} for x in app.get("page_link")))
            self.assertTrue(any(x.proto.label==task_label and parse_qs(x.proto.query_string)=={"scope":["1.1"]} for x in app.get("page_link")))
            self.assertTrue(any(m.value==f'1.1.1 · {SKILLS["1.1.1"]["title"]}' for m in app.markdown))
            self.assertEqual(len(app.text_area),1)
            self.assertTrue(any("スキル 1.1.1 · #1" in h.value for h in app.subheader))
            self.assertFalse(any(x.proto.page=="answer" for x in app.get("page_link")))
            bookmark=app.button(key="bookmark-sample-0012")
            self.assertEqual(bookmark.label,"")
            self.assertEqual(bookmark.proto.icon,":material/bookmark:")
            self.assertTrue(any(x.type=="flex_container" and x.proto.id.endswith("-bookmark-off-sample-0012") for x in app))
            bookmark.click().run()
            self.assertFalse(app.exception)
            self.assertTrue(Store().get_question("sample-0012")["bookmarked"])
            self.assertEqual(app.button(key="bookmark-sample-0012").label,"")
            self.assertEqual(app.button(key="bookmark-sample-0012").proto.icon,":material/bookmark:")
            self.assertTrue(any(x.type=="flex_container" and x.proto.id.endswith("-bookmark-on-sample-0012") for x in app))
            self.follow(app,"ブックマーク")
            self.assertFalse(app.button)
            bookmarked=self.history_links(app)
            self.assertEqual(len(bookmarked),1)
            self.assertEqual(bookmarked[0].page,"")
            self.assertEqual(parse_qs(bookmarked[0].query_string)["q"],["sample-0012"])
            self.assertTrue(any(m.value=="—" for m in app.markdown))
            self.follow(app,bookmarked[0].label)
            self.assertTrue(any(h.value.startswith("スキル 1.1.1:") for h in app.header))
            app.text_area(key="answer-text-sample-0012").set_value("Use a FIFO queue with customer message groups.")
            result={"score":74,"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},"feedback":"Consider idempotency.","example_answer":"Use SQS FIFO and persistent deduplication."}
            with patch("learning.evaluate",return_value=result):
                app.button[[b.label for b in app.button].index("AI による採点")].click().run()
                self.finish_grading(app)
            self.assertFalse(app.exception)
            self.assertTrue(any("74/100" in m.value for m in app.metric))
            self.assertEqual(app.text_area(key="answer-text-sample-0012").value,"")
            self.assertTrue(any("Use a FIFO queue with customer message groups." in m.value for m in app.markdown))
            panel=next(m.value for m in app.markdown if m.value.startswith('<div class="prepfox-stats-pane">'))
            self.assertNotIn("<progress",panel)
            self.assertNotIn("学習済みスキル",panel)
            self.assertIn("回答数<b>1</b>",panel)
            app.button(key="bookmark-sample-0012").click().run()
            self.follow(app,"ブックマーク")
            self.assertFalse(self.history_links(app))
            self.follow(app,"設定")
            app.text_input(key="nano_input").set_value("test-session-only").run()
            app.radio(key="difficulty").set_value("hard").run()
            app.selectbox(key="writer-provider").set_value("NanoGPT").run()
            app.button[[b.label for b in app.button].index("設定を保存")].click().run()
            self.assertEqual(Store().settings()["difficulty"],"hard")
            self.follow(app,"履歴")
            self.assertEqual(app.session_state["nano_key"],"test-session-only")
            self.assertFalse(any(b.key and b.key.startswith(("gen-","practice-")) for b in app.button))
            self.follow(app,"🦊 PrepFox")
            self.assertEqual(app.query_params,{})
            self.assertIn("上級",app.button(key="gen-").label)

    def test_grading_failure_and_logs(self):
        import json
        from diagnostics import read_logs
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            store.save_settings({"evaluator_provider":"NanoGPT","evaluator_model":"test-model"})
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            app.query_params={"scope":["1.1.1"]}
            app.run()
            answer="SNS と SQS でイベント処理を分離します。"
            app.text_area(key="answer-text-sample-0012").set_value(answer)
            submit=next(b for b in app.button if b.label=="AI による採点")
            with patch("providers.nano_request",return_value={"choices":[{"message":{"content":"not JSON"}}]}) as req:
                submit.click().run()
                self.finish_grading(app)
            self.assertFalse(app.exception)
            self.assertEqual(req.call_count,2)
            self.assertEqual(Store().attempts("sample-0012"),[])
            self.assertEqual(app.text_area(key="answer-text-sample-0012").value,answer)
            self.assertTrue(any("Logs" in e.value for e in app.error))
            self.assertEqual(read_logs()[0]["status"],"error")
            # Re-submit the same input; a wrapped JSON reply should grade and save once.
            result={"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},
                    "feedback":"Good.","example_answer":"Example."}
            reply={"choices":[{"message":{"content":"Result:\n```json\n"+json.dumps(result)+"\n```"}}]}
            with patch("providers.nano_request",return_value=reply):
                next(b for b in app.button if b.label=="AI による採点").click().run()
                self.finish_grading(app)
            self.assertFalse(app.exception)
            self.assertEqual(Store().attempts("sample-0012")[0]["score"],74)
            self.assertEqual(len(Store().attempts("sample-0012")),1)
            self.assertEqual(app.text_area(key="answer-text-sample-0012").value,"")
            self.follow(app,"Logs")
            self.assertTrue(any(h.value=="Logs" for h in app.header))
            self.assertEqual(len(app.dataframe[0].value),6)
            self.assertEqual(set(app.dataframe[0].value["問題#"]),{"#1"})
            app.selectbox(key="logs-status").select("error").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[0].value),1)
            self.assertEqual(app.dataframe[0].value.iloc[0]["エラーコード"],"missing_json_object")

    def test_history_refreshes_two_new_questions_and_matches_logs(self):
        from learning import generate
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            for i in range(20):
                ident=store.add_question("1.1.2",str(i),"A","ChatGPT","test")
                store.add_attempt(ident,"answer",{"score":80},"ChatGPT","test")
            with store.transaction() as data:
                for item in data["questions"]+data["attempts"]:
                    item["created"]="2020-01-01T00:00:00+00:00"
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            app.query_params={"scope":["1.1.1"]}
            app.run()
            app.selectbox(key="quantity-1.1.1").select(2).run()
            gates=[Event(),Event()]
            first_saved=Event()
            def request(payload,scope):
                gate=gates.pop(0)
                if not gates:
                    first_saved.set()
                class Worker:
                    def result(self):
                        assert gate.wait(30)
                        return generate(**payload)
                return Worker()
            first,second=gates
            with patch("jobs.GenerationJob",side_effect=request), patch("learning.ask",
                    return_value={"question":"問"*300,"expected_answer":"A"}):
                app.button(key="gen-1.1.1").click().run()
                batch=app.session_state["generation_job"]
                self.follow(app,"履歴")
                first.set()
                self.assertTrue(first_saved.wait(5))
                app._run(fragment_id=app.button(key="cancel-generation")._fragment_id)
                self.assertEqual(parse_qs(self.history_links(app)[0].query_string)["q"],[batch.saved[0][1]])
                second.set()
                batch.worker.join(5)
                self.assertEqual(len(batch.saved),2,batch.errors)
                app._run(fragment_id=app.button(key="cancel-generation")._fragment_id)
                self.assertFalse(app.exception)
                ids=[parse_qs(x.query_string)["q"][0] for x in self.history_links(app)]
                self.assertEqual(ids[:2],[ident for _,ident in reversed(batch.saved)])
                self.assertEqual(len(ids),20)
            self.follow(app,"Logs")
            logs=app.dataframe[0].value
            self.assertEqual(list(logs["問題#"]),["#3","#3","#2","#2"])
            self.assertTrue(all(value.startswith("1.1.1 · ") for value in logs["スキル"]))

    def test_batch_completion_keeps_study_draft(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}), patch("jobs.GenerationJob") as mock:
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            app.query_params={"scope":["1.1.1"],"q":["sample-0012"]}
            app.run()
            app.selectbox(key="quantity-1.1.1").select(2).run()
            gate=Event()
            mock.return_value.result.side_effect=lambda: gate.wait(5) and ("Q","A")
            app.button(key="gen-1.1.1").click().run()
            batch=app.session_state["generation_job"]
            key="answer-text-sample-0012"
            app.session_state[key]="unfinished draft"
            gate.set()
            batch.worker.join(5)
            # Simulate the two timer ticks without triggering a full page render.
            with patch("streamlit.text_area") as render_answer:
                for button in ("cancel-generation","gen-1.1.1"):
                    app._run(fragment_id=app.button(key=button)._fragment_id)
                render_answer.assert_not_called()
            self.assertFalse(app.exception)
            self.assertEqual(app.query_params["q"],"sample-0012")
            self.assertEqual(app.text_area(key=key).value,"unfinished draft")
            self.assertFalse(app.button(key="gen-1.1.1").disabled)
            self.assertFalse(self.history_links(app))
            self.assertTrue(any("2 件" in m.value for m in app.success))

    def test_generation_cancel_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}), patch("jobs.GenerationJob",FakeJob):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            before=len(Store().questions())
            app.button(key="gen-").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.button(key="gen-").disabled)
            job=app.session_state["generation_job"]
            app.button(key="cancel-generation").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(job.cancelled)
            self.assertEqual(len(Store().questions()),before)
            self.assertFalse(app.button(key="gen-").disabled)
            app.button(key="gen-").click().run()
            job=app.session_state["generation_job"]
            job.current.ready.set()
            job.worker.join(5)
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(len(Store().questions()),before+1)
            self.assertTrue(any("日本語の問題" in m.value for m in app.markdown))
            self.assertTrue(any(h.value.startswith("スキル ") for h in app.header))
            self.assertTrue(app.query_params["scope"] in SKILLS)
            self.assertTrue(app.text_area)

    @staticmethod
    def history_links(app):
        return [x.proto for x in app.get("page_link") if "q" in parse_qs(x.proto.query_string)]

    def test_history_order_pagination_and_direct_links(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            for i in range(23):
                store.add_question("1.1.1",f"Scenario {i}","A","ChatGPT","test")
            with store.transaction() as data:
                for i,q in enumerate(data["questions"]):
                    q["created"]=f"2026-12-28T01:{i:02}:00+00:00"
            ordered=store.questions()
            expected=[q["id"] for q in ordered]
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.follow(app,"履歴")
            self.assertFalse(app.selectbox)
            self.assertFalse(app.text_area)
            first=self.history_links(app)
            self.assertEqual(len(first),20)
            self.assertEqual([parse_qs(x.query_string)["q"][0] for x in first],expected[:20])
            self.assertEqual(first[0].label,"→")
            self.assertEqual(app.text[0].value,"Scenario 22")
            self.assertTrue(any(m.value=="2026/12/28 10:24" for m in app.markdown))
            self.assertTrue(all(any(m.value==f"**{header}**" for m in app.markdown)
                                for header in ("回答日時","スキル","問題#","問題文")))
            self.assertTrue(any(m.value=="—" for m in app.markdown))
            self.assertTrue(app.button(key="history-prev").disabled)
            self.assertFalse(app.button(key="history-next").disabled)
            app.button(key="history-next").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.query_params.get("p"),"2")
            second=self.history_links(app)
            self.assertEqual(len(second),5)
            self.assertEqual([parse_qs(x.query_string)["q"][0] for x in second],expected[20:])
            self.assertFalse(app.button(key="history-prev").disabled)
            self.assertTrue(app.button(key="history-next").disabled)
            app.button(key="history-prev").click().run()
            self.assertEqual([parse_qs(x.query_string)["q"][0] for x in self.history_links(app)],expected[:20])
            # Old question-specific URLs locate the appropriate list page.
            app.query_params={"q":["sample-0013"]}
            app.run()
            old_link=next(x for x in self.history_links(app) if parse_qs(x.query_string)["q"]==["sample-0013"])
            self.assertEqual(parse_qs(old_link.query_string),{"scope":["1.1.2"],"q":["sample-0013"]})
            self.follow(app,old_link.label,"1.1.2")
            self.assertTrue(any(h.value.startswith("スキル 1.1.2:") for h in app.header))
            self.assertTrue(app.text_area)
            self.follow(app,"履歴")
            app.query_params={"scope":["1.1.1"],"p":["999"]}
            app.run()
            self.assertEqual(len(self.history_links(app)),4)
            self.assertTrue(app.button(key="history-next").disabled)

    def test_answer_tables_and_activity_calendar(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            q="sample-0012"
            other="sample-0013"
            store.bookmark(q,True)
            store.bookmark(other,True)
            result={"score":80,"scores":{"technical_accuracy":32,"completeness":24,"reasoning":16,"terminology":8},
                    "feedback":"Good.","example_answer":"Example."}
            for i in range(3):
                store.add_attempt(q,f"Answer {i}",result,"ChatGPT","test")
            with store.transaction() as data:
                for item in data["questions"]:
                    item["created"]="2026-12-01T00:00:00+00:00"
                for attempt,created in zip(data["attempts"],["2026-12-15T11:00:00+00:00",
                         "2026-12-31T15:00:00+00:00","2026-12-31T15:30:00+00:00"]):
                    attempt["created"]=created
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            for tab in ("履歴","ブックマーク"):
                self.follow(app,tab)
                header=next(x for x in app if x.type=="flex_container" and "qtable-header-" in x.proto.id)
                self.assertEqual([m.value for m in header.get("markdown")],
                                 ["**#**","**回答日時**","**作成日時**","**スキル**","**問題#**","**問題文**"])
                row=next(x for x in app if x.type=="flex_container" and "qtable-row-" in x.proto.id)
                self.assertTrue(row.get("column")[0].get("page_link"))
                self.assertEqual([parse_qs(x.query_string)["q"][0] for x in self.history_links(app)],[q,other])
                self.assertTrue(any(m.value=="2027/01/01 00:30" for m in app.markdown))
                self.assertTrue(any(m.value=="—" for m in app.markdown))
                self.assertTrue(any(m.value==f'1.1.1 · {SKILLS["1.1.1"]["title"]}' for m in app.markdown))
                self.assertTrue(any(m.value=="#1" for m in app.markdown))
            self.follow(app,"活動履歴")
            app.query_params={"month":["2027-01"]}
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any(h.value=="2027年1月" for h in app.subheader))
            table=next(m.value for m in app.markdown if m.value.startswith('<table class="prepfox-activity-calendar"'))
            self.assertIn('data-date="2027-01-01"',table)
            self.assertIn('2027-01-01：回答 2 件',table)
            self.assertIn('2027-01-02：回答 0 件',table)
            self.assertTrue(any("月間回答数：2 件" in c.value for c in app.caption))
            app.button(key="activity-prev").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.query_params.get("month"),"2026-12")
            self.assertTrue(any(h.value=="2026年12月" for h in app.subheader))
            table=next(m.value for m in app.markdown if m.value.startswith('<table class="prepfox-activity-calendar"'))
            self.assertIn('2026-12-15：回答 1 件',table)
            self.assertTrue(any("月間回答数：1 件" in c.value for c in app.caption))
            app.button(key="activity-next").click().run()
            self.assertTrue(any(h.value=="2027年1月" for h in app.subheader))
            app.button(key="activity-next").click().run()
            self.assertTrue(any(h.value=="2027年2月" for h in app.subheader))
            self.assertTrue(any("月間回答数：0 件" in c.value for c in app.caption))

    def test_multiple_skill_questions_and_legacy_links(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            second=store.add_question("1.1.1","第二の問題","模範解答","ChatGPT","test")
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.follow(app,"1 ·")
            self.follow(app,"1.1 ·")
            self.follow(app,"1.1.1 ·")
            self.assertEqual(len(app.text_area),2)
            self.assertEqual({a.key for a in app.text_area},{"answer-text-sample-0012",f"answer-text-{second}"})
            self.assertTrue(any("スキル 1.1.1 · #2" in h.value for h in app.subheader))
            self.follow(app,"履歴")
            app.query_params={"scope":["1.1.1"],"q":[second]}
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.selectbox)
            self.assertFalse(app.text_area)
            row=next(x for x in self.history_links(app) if parse_qs(x.query_string)["q"]==[second])
            self.follow(app,row.label,question=second)
            self.assertEqual(len(app.text_area),2)
            self.assertEqual(app.text_area[0].key,f"answer-text-{second}")
            # Simulate an already-rendered draft in the other form.
            app.session_state["answer-text-sample-0012"]="Unsubmitted draft in the first question"
            app.run()
            app.text_area(key=f"answer-text-{second}").set_value("Answer to the second question only")
            result={"score":80,"scores":{"technical_accuracy":32,"completeness":24,"reasoning":16,"terminology":8},"feedback":"Good.","example_answer":"Example."}
            submit=next(b for b in app.button if b.key and f"answer-{second}-" in b.key)
            with patch("learning.evaluate",return_value=result):
                submit.click().run()
                self.finish_grading(app)
            self.assertFalse(app.exception)
            self.assertEqual(Store().attempts(second)[0]["answer"],"Answer to the second question only")
            self.assertEqual(Store().attempts("sample-0012"),[])
            self.assertEqual(app.text_area(key=f"answer-text-{second}").value,"")
            self.assertEqual(app.text_area(key="answer-text-sample-0012").value,"Unsubmitted draft in the first question")
            self.assertTrue(any("80/100" in m.value for m in app.metric))
            panes={x.proto.id.rsplit("-question-pane-",1)[1]:x for x in app if x.type=="flex_container" and "-question-pane-" in x.proto.id}
            self.assertEqual(set(panes),{second,"sample-0012"})
            self.assertTrue(all(x.proto.flex_container.border for x in panes.values()))
            self.assertEqual(panes[second].get("text_area")[0].key,f"answer-text-{second}")
            self.assertTrue(any(x.value=="解答履歴" for x in panes[second].get("subheader")))
            self.assertTrue(any(x.value=="80/100" for x in panes[second].get("metric")))
            self.assertTrue(any("Answer to the second question only" in x.value for x in panes[second].get("markdown")))
            self.assertFalse(panes["sample-0012"].get("metric"))
            self.assertFalse(any("Answer to the second question only" in x.value for x in panes["sample-0012"].get("markdown")))
            # Old /answer URL redirects to the study skill without rendering
            # any standalone answer page.
            from streamlit.util import calc_hash
            app._page_hash=calc_hash("answer")
            app.query_params={"scope":["1.1.1"],"q":["sample-0012"]}
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any(h.value.startswith("スキル 1.1.1:") for h in app.header))
            self.assertEqual(app.text_area[0].key,"answer-text-sample-0012")

    def test_delete_question_and_all_answers_from_skill(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            store=Store()
            target="sample-0012"
            other=store.add_question("1.1.1","Keep other question","A","ChatGPT","test")
            result={"score":80,"scores":{"technical_accuracy":32,"completeness":24,"reasoning":16,"terminology":8},"feedback":"Good.","example_answer":"Example."}
            for ident in (target,other):
                store.bookmark(ident,True)
                store.add_attempt(ident,"Answer "+ident,result,"ChatGPT","test")
            store.add_attempt(target,"Another answer",result,"ChatGPT","test")
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            app.query_params={"scope":["1.1.1"],"q":[target]}
            app.run()
            self.assertFalse(app.exception)
            delete=app.button(key=f"delete-{target}")
            self.assertEqual(delete.label,"削除")
            self.assertTrue(delete.disabled)
            self.assertIsNotNone(Store().get_question(target))
            app.checkbox(key=f"confirm-{target}").check().run()
            self.assertFalse(app.button(key=f"delete-{target}").disabled)
            app.button(key=f"delete-{target}").click().run()
            self.assertFalse(app.exception)
            self.assertIsNone(Store().get_question(target))
            self.assertEqual(Store().attempts(target),[])
            self.assertEqual(len(Store().attempts(other)),1)
            self.assertEqual([q["id"] for q in Store().questions(bookmarked=True)],[other])
            self.assertNotIn("q",app.query_params)
            self.assertEqual(len(app.text_area),1)
            self.assertEqual(app.text_area[0].key,f"answer-text-{other}")
            self.follow(app,"履歴")
            ids=[parse_qs(x.query_string)["q"][0] for x in self.history_links(app)]
            self.assertNotIn(target,ids)
            self.assertIn(other,ids)
            # Deletion is available even before the first answer.
            app.query_params={}
            self.follow(app,"学習")
            app.query_params={"scope":["1.1.2"]}
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.button(key="delete-sample-0013").disabled)
            app.checkbox(key="confirm-sample-0013").check().run()
            app.button(key="delete-sample-0013").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.text_area)
            self.assertEqual(Store().questions("1.1.2"),[])


if __name__=="__main__": unittest.main()
