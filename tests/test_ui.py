import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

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
                app.button[[b.label for b in app.button].index("Submit for AI evaluation")].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("74/100" in m.value for m in app.metric))
            app.radio(key="page").set_value("Bookmarks").run()
            self.assertFalse(app.exception)
            app.button(key="remove-sample-0012").click().run()
            self.assertFalse(app.exception)
            app.radio(key="page").set_value("Settings").run()
            self.assertFalse(app.exception)
            app.selectbox(key="writer-provider").set_value("NanoGPT").run()
            self.assertFalse(app.exception)
            app.button[[b.label for b in app.button].index("Save settings")].click().run()
            self.assertFalse(app.exception)

if __name__=="__main__": unittest.main()
