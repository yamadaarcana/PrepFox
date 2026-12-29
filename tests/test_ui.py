import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs
from streamlit.testing.v1 import AppTest
from store import Store

class TestUI(unittest.TestCase):
    @staticmethod
    def follow(app, label):
        # AppTest exposes page-link protos but not click() for these anchors.
        # Simulate the same page hash and query string sent by the frontend.
        proto=next(item.proto for item in app.get("page_link") if item.proto.label.strip("*").startswith(label))
        app._page_hash=proto.page_script_hash
        app.query_params=parse_qs(proto.query_string)
        app.run()
        assert not app.exception

    def test_navigation_bookmark_answer_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("page_link")),10)
            self.assertFalse(any(b.label.startswith("開く") for b in app.button))
            self.follow(app,"1 ·")
            self.assertFalse(app.exception)
            self.follow(app,"1.1 ·")
            self.assertFalse(app.exception)
            self.follow(app,"1.1.1 ·")
            self.assertFalse(app.exception)
            app.button(key="bookmark-sample-0012").click().run()
            self.assertFalse(app.exception)
            self.follow(app,"ブックマーク")
            self.assertFalse(app.exception)
            self.follow(app,"問題 #")
            self.assertFalse(app.exception)
            app.text_area[0].set_value("Use a FIFO queue with customer message groups.")
            result={"score":74,"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},"feedback":"Consider idempotency.","example_answer":"Use SQS FIFO and persistent deduplication."}
            with patch("learning.evaluate",return_value=result):
                app.button[[b.label for b in app.button].index("AI による採点")].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("74/100" in m.value for m in app.metric))
            self.follow(app,"ブックマーク")
            self.assertFalse(app.exception)
            app.button(key="remove-sample-0012").click().run()
            self.assertFalse(app.exception)
            self.follow(app,"設定")
            self.assertFalse(app.exception)
            app.text_input(key="nano_input").set_value("test-session-only").run()
            app.radio(key="difficulty").set_value("hard").run()
            app.selectbox(key="writer-provider").set_value("NanoGPT").run()
            self.assertFalse(app.exception)
            app.button[[b.label for b in app.button].index("設定を保存")].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(Store().settings()["difficulty"],"hard")
            self.follow(app,"問題")
            self.assertEqual(app.session_state["nano_key"],"test-session-only")
            self.assertFalse(app.exception)
            gen=next(b for b in app.button if b.key and b.key.startswith("gen-"))
            self.assertIn("上級",gen.label)
            with patch("learning.generate",return_value=("日本語の問題","模範解答")) as generate:
                gen.click().run()
                self.assertFalse(app.exception)
                self.assertEqual(generate.call_args.kwargs["difficulty"],"hard")
            self.assertTrue(any(q["body"]=="日本語の問題" and q["difficulty"]=="hard" for q in Store().questions()))
            self.assertTrue(any("日本語の問題" in m.value for m in app.markdown))
            self.follow(app,"🦊 PrepFox")
            self.assertEqual(app.query_params,{})
            self.assertTrue(any(x.proto.label.startswith("1 ·") for x in app.get("page_link")))


if __name__=="__main__": unittest.main()
