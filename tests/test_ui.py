import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from store import Store

class TestUI(unittest.TestCase):
    def test_navigation_bookmark_answer_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"PREPFOX_DATA_DIR":tmp}):
            app=AppTest.from_file(str(Path(__file__).parent.parent/"app.py"),default_timeout=20).run()
            self.assertFalse(app.exception)
            app.button(key="open-1").click().run()
            self.assertFalse(app.exception)
            app.button(key="open-1.1").click().run()
            self.assertFalse(app.exception)
            app.button(key="open-1.1.1").click().run()
            self.assertFalse(app.exception)
            app.button(key="bookmark-sample-0012").click().run()
            self.assertFalse(app.exception)
            app.radio(key="page").set_value("Bookmarks").run()
            self.assertFalse(app.exception)
            app.button(key="unbookmark-open-sample-0012").click().run()
            self.assertFalse(app.exception)
            app.text_area[0].set_value("Use a FIFO queue with customer message groups.")
            result={"score":74,"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},"feedback":"Consider idempotency.","example_answer":"Use SQS FIFO and persistent deduplication."}
            with patch("learning.evaluate",return_value=result):
                app.button[[b.label for b in app.button].index("AI による採点")].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("74/100" in m.value for m in app.metric))
            app.radio(key="page").set_value("Bookmarks").run()
            self.assertFalse(app.exception)
            app.button(key="remove-sample-0012").click().run()
            self.assertFalse(app.exception)
            app.radio(key="page").set_value("Settings").run()
            self.assertFalse(app.exception)
            app.radio(key="difficulty").set_value("hard").run()
            app.selectbox(key="writer-provider").set_value("NanoGPT").run()
            self.assertFalse(app.exception)
            app.button[[b.label for b in app.button].index("設定を保存")].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(Store().settings()["difficulty"],"hard")
            app.radio(key="page").set_value("Questions").run()
            self.assertFalse(app.exception)
            gen=next(b for b in app.button if b.key and b.key.startswith("gen-"))
            self.assertIn("上級",gen.label)
            with patch("learning.generate",return_value=("日本語の問題","模範解答")) as generate:
                gen.click().run()
                self.assertFalse(app.exception)
                self.assertEqual(generate.call_args.kwargs["difficulty"],"hard")
            self.assertTrue(any(q["body"]=="日本語の問題" and q["difficulty"]=="hard" for q in Store().questions()))

if __name__=="__main__": unittest.main()
