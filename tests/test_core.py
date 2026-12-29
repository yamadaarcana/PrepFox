import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from store import Store, timestamp
from syllabus import DOMAINS, SKILLS, skill_ids
from learning import validate_evaluation, generate, evaluate
from difficulty import QUESTION_LENGTHS
from providers import ProviderError, parse_json

RESULT={"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},
        "feedback":"Explain trade-offs.", "example_answer":"Choose managed storage."}

class TestCore(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.log_env=patch.dict(os.environ,{"PREPFOX_DATA_DIR":self.tmp.name})
        self.log_env.start()
        self.addCleanup(self.log_env.stop)
        self.path=Path(self.tmp.name)/"study.json"
        self.store=Store(self.path)
    def tearDown(self): self.tmp.cleanup()
    def test_hierarchy(self):
        self.assertEqual(len(DOMAINS),5)
        self.assertEqual(sum(len(d["tasks"]) for d in DOMAINS),21)
        self.assertEqual(len(SKILLS),115)
        self.assertEqual(len(skill_ids("1.1")),13)
        self.assertEqual(sum(d["weight"] for d in DOMAINS),100)
    def test_bookmarks_and_history(self):
        q=self.store.add_question("1.1.1","Question","Reference","ChatGPT","test")
        self.store.bookmark(q,True)
        self.assertEqual(Store(self.path).questions(bookmarked=True)[0]["id"],q)
        result=validate_evaluation(RESULT)
        self.store.add_attempt(q,"my answer",result,"ChatGPT","test")
        self.assertEqual(self.store.attempts(q)[0]["score"],74)
        self.assertEqual(self.store.stats("1",34)["mastery"],74)
        self.store.bookmark(q,False)
        self.assertEqual(len(self.store.attempts(q)),1)
        self.store.delete_attempts(q)
        self.assertEqual(self.store.attempts(q),[])
        self.assertIsNone(self.store.stats("1")["mastery"])
        self.assertIsNotNone(self.store.get_question(q))
    def test_question_rows_and_jst_daily_counts(self):
        q1="sample-0012"
        q2="sample-0013"
        q3=self.store.add_question("1.1.1","Unanswered","A","ChatGPT","test")
        self.store.bookmark(q2,True)
        self.store.bookmark(q3,True)
        result=validate_evaluation(RESULT)
        for q in (q1,q2,q1,q1):
            self.store.add_attempt(q,"Answer",result,"ChatGPT","test")
        with self.store.transaction() as data:
            for item in data["questions"]:
                item["created"]="2026-12-01T00:00:00+00:00"
            for attempt,created in zip(data["attempts"],["2026-12-31T14:59:00+00:00",
                        "2027-01-02T15:01:00+00:00","2026-12-31T15:00:00+00:00","2026-12-31T15:01:00+00:00"]):
                attempt["created"]=created
        rows=self.store.question_rows()
        self.assertEqual([q["id"] for q in rows],[q2,q1,q3])
        self.assertEqual(timestamp(rows[0]["answered_at"]),"2027/01/03 00:01")
        self.assertIsNone(rows[-1]["answered_at"])
        self.assertEqual([q["id"] for q in self.store.question_rows(bookmarked=True)],[q2,q3])
        self.assertEqual([q["id"] for q in self.store.question_rows("1.1.1")],[q1,q3])
        self.assertEqual(self.store.daily_answer_counts(2026,12),{31:1})
        self.assertEqual(self.store.daily_answer_counts(2027,1),{1:2,3:1})
        self.assertEqual(self.store.daily_answer_counts(2027,2),{})
        self.store.delete_question(q1)
        self.assertEqual(self.store.daily_answer_counts(2027,1),{3:1})

    def test_delete_question_removes_its_attempts_and_bookmark_only(self):
        target=self.store.add_question("1.1.1","Delete this question","A","ChatGPT","test")
        other="sample-0012"
        result=validate_evaluation(RESULT)
        self.store.bookmark(target,True)
        self.store.bookmark(other,True)
        self.store.add_attempt(target,"First deleted answer",result,"ChatGPT","test")
        self.store.add_attempt(target,"Second deleted answer",result,"ChatGPT","test")
        self.store.add_attempt(other,"Keep this answer",result,"ChatGPT","test")
        self.assertTrue(self.store.delete_question(target))
        reopened=Store(self.path)
        self.assertIsNone(reopened.get_question(target))
        self.assertEqual(reopened.attempts(target),[])
        self.assertEqual(reopened.attempts(other)[0]["answer"],"Keep this answer")
        self.assertEqual([q["id"] for q in reopened.questions(bookmarked=True)],[other])
        self.assertEqual(reopened.stats("1.1.1",1)["questions"],1)
        self.assertEqual(reopened.stats("1.1.1",1)["attempts"],1)
        self.assertFalse(reopened.delete_question(target))
        new=reopened.add_question("1.1.1","New question","A","ChatGPT","test")
        self.assertEqual(reopened.get_question(new)["number"],3)
        self.assertEqual(reopened.get_question(other)["number"],1)
        # Unanswered questions can also be deleted without being regenerated.
        self.assertTrue(reopened.delete_question("sample-0013"))
        self.assertEqual(Store(self.path).questions("1.1.2"),[])
    def test_average_score_counts_all_attempts(self):
        q=self.store.add_question("1.1.1","Question","Reference","ChatGPT","test")
        result=validate_evaluation(RESULT)
        self.store.add_attempt(q,"first",result,"ChatGPT","test")
        self.store.add_attempt(q,"second",dict(result,score=86),"ChatGPT","test")
        stats=self.store.stats("1",34)
        self.assertEqual(stats["attempts"],2)
        self.assertEqual(stats["average_score"],80)
        self.assertEqual(stats["covered"],1)
        self.assertIsNone(self.store.stats("2")["average_score"])
    def test_stable_question_number_migration(self):
        q1=self.store.add_question("1.1.1","Second question","A","ChatGPT","test")
        q2=self.store.add_question("1.1.2","Second question","A","ChatGPT","test")
        self.store.bookmark(q1,True)
        self.store.add_attempt(q1,"Existing answer",validate_evaluation(RESULT),"ChatGPT","test")
        with self.store.transaction() as data:
            for q in data["questions"]:
                q.pop("number",None)
        upgraded=Store(self.path)
        self.assertEqual(upgraded.get_question("sample-0012")["number"],1)
        self.assertEqual(upgraded.get_question(q1)["number"],2)
        self.assertEqual(upgraded.get_question(q2)["number"],2)
        self.assertTrue(upgraded.get_question(q1)["bookmarked"])
        self.assertEqual(upgraded.attempts(q1)[0]["answer"],"Existing answer")
        new=upgraded.add_question("1.1.1","Third","A","ChatGPT","test")
        self.assertEqual(Store(self.path).get_question(new)["number"],3)
        self.assertEqual(Store(self.path).get_question(q1)["number"],2)
    def test_json_and_settings(self):
        self.store.save_settings({"writer_provider":"NanoGPT","writer_model":"test","secret":"not saved"})
        self.assertEqual(Store(self.path).settings()["writer_provider"],"NanoGPT")
        self.assertNotIn("secret",self.store.export())
        self.assertEqual(json.loads(self.path.read_text())["schema"],1)
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        self.path.write_text("invalid")
        with self.assertRaises(ValueError): Store(self.path)
        self.assertEqual(self.path.read_text(),"invalid")
    def test_difficulty_persistence_and_backward_compatibility(self):
        with self.store.transaction() as data:
            data["settings"].pop("difficulty",None)
        self.assertEqual(Store(self.path).settings()["difficulty"],"normal")
        for difficulty in ("easy","normal","hard"):
            self.store.save_settings({"difficulty":difficulty})
            self.assertEqual(Store(self.path).settings()["difficulty"],difficulty)
            with patch("learning.ask",return_value={"question":"問"*QUESTION_LENGTHS[difficulty][0],"expected_answer":"模範解答"}) as ask:
                generate(SKILLS["1.1.1"],"ChatGPT","test",difficulty=difficulty)
                self.assertEqual(ask.call_args.args[3]["difficulty"],difficulty)
                self.assertTrue(ask.call_args.args[3]["difficulty_criteria"])
                self.assertIn("日本語",ask.call_args.args[2])
                self.assertEqual(ask.call_args.args[3]["question_length_target"],list(QUESTION_LENGTHS[difficulty][:2]))
            ident=self.store.add_question("1.1.1","問題","解答","ChatGPT","test",difficulty)
            self.assertEqual(self.store.get_question(ident)["difficulty"],difficulty)
        self.store.save_settings({"difficulty":"unknown"})
        self.assertEqual(self.store.settings()["difficulty"],"normal")
    def test_syllabus_japanese(self):
        import re
        for item in [*DOMAINS,*(t for d in DOMAINS for t in d["tasks"]),*SKILLS.values()]:
            for field in ("title","description"):
                self.assertRegex(item[field],r"[ぁ-んァ-ン一-龯]")
    def test_timestamp(self):
        self.assertEqual(timestamp("2026-12-29T01:12:00+00:00"),"2026/12/29 10:12")
    def test_question_length_validation(self):
        with patch("learning.ask",return_value={"question":"短い問題","expected_answer":"A"}):
            with self.assertRaises(ProviderError):
                generate(SKILLS["1.1.1"],"ChatGPT","test")
        for q in self.store.questions():
            self.assertGreaterEqual(len("".join(q["body"].split())),250)
            self.assertIn("\n\n",q["body"])
    def test_sample_upgrade_preserves_attempted_question(self):
        previous="注文処理アプリケーションでは、顧客ごとのイベント順序を維持しつつ、重複した注文処理を防ぐ必要があります。どの AWS メッセージングサービスと処理方式を選択しますか。理由も説明してください。"
        answer="顧客ごとにメッセージグループ ID を設定した SQS FIFO を使用する。重複排除期間、コンシューマーの永続的な冪等性、グループ単位の独立した並列処理を説明する。"
        with self.store.transaction() as data:
            q=next(q for q in data["questions"] if q["id"]=="sample-0012")
            q.update(body=previous,expected=answer,bookmarked=True)
        self.store.add_attempt("sample-0012","test",validate_evaluation(RESULT),"ChatGPT","test")
        self.assertEqual(Store(self.path).get_question("sample-0012")["body"],previous)
        self.store.delete_attempts("sample-0012")
        upgraded=Store(self.path).get_question("sample-0012")
        self.assertNotEqual(upgraded["body"],previous)
        self.assertTrue(upgraded["bookmarked"])
    def test_invalid_evaluation(self):
        with self.assertRaises(ProviderError): validate_evaluation({"scores":{}})
        bad=RESULT|{"scores":RESULT["scores"]|{"technical_accuracy":41}}
        with self.assertRaises(ProviderError): validate_evaluation(bad)
    def test_model_contract(self):
        with patch("learning.ask",return_value={"question":"問"*300,"expected_answer":"A"}) as ask:
            self.assertEqual(generate(SKILLS["1.1.1"],"ChatGPT","test"),("問"*300,"A"))
            self.assertEqual(ask.call_args.args[0:2],("ChatGPT","test"))
        with patch("learning.ask",return_value=RESULT):
            self.assertEqual(evaluate(self.store.questions()[0],"Answer",SKILLS["1.1.1"],"NanoGPT","model")["score"],74)
        with self.assertRaises(ProviderError): parse_json("invalid")
        self.assertEqual(parse_json('{"valid":true}'),{"valid":True})

if __name__=="__main__": unittest.main()
