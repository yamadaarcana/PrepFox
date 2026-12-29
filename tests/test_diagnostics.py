import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from diagnostics import log_event, read_logs, log_path
from learning import evaluate, EVALUATION_SCHEMA
from providers import ask, parse_json, ProviderError, ResponseFormatError

RESULT = {"scores":{"technical_accuracy":30,"completeness":20,"reasoning":15,"terminology":9},
          "feedback":"分散処理の設計理由を説明してください。","example_answer":"SNS FIFO と SQS FIFO を組み合わせます。"}
QUESTION = {"id":"test-question","body":"検査システムの構成を設計してください。","expected":"参考解答"}
SKILL = {"id":"1.1.1"}
ANSWER = "複数のキューでイベントを処理し、順序を維持する。"
SECRET = "example-secret-token"


def nano_reply(content, finish="stop"):
    return {"choices":[{"finish_reason":finish,"message":{"content":content}}]}


class TestDiagnostics(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"PREPFOX_DATA_DIR":self.tmp.name,"NANOGPT_API_KEY":SECRET})
        env.start()
        self.addCleanup(env.stop)

    def test_response_wrappers(self):
        raw = json.dumps(RESULT,ensure_ascii=False)
        for content in (raw, "\ufeff"+raw, "\x60\x60\x60json\n"+raw+"\n\x60\x60\x60",
                        "Result:\n\x60\x60\x60JSON\n"+raw+"\n\x60\x60\x60\nDone.",
                        "<think>Not the answer: {other}</think>\n"+raw,
                        "Evaluation follows:\n"+raw+"\nEnd."):
            with self.subTest(content=content):
                self.assertEqual(parse_json(content),RESULT)
        for content in ("", None, "no JSON", '{"scores":', raw+raw,
                        "["+raw+"]", '\x60\x60\x60json\n'+raw+'\n'+raw+'\n\x60\x60\x60',
                        '{"score":NaN}', '{"x":'+('['*2000)+(']'*2000)+'}'):
            with self.subTest(content=str(content)[:100]):
                with self.assertRaises(ResponseFormatError):
                    parse_json(content)

    def test_nano_retry_and_diagnostics(self):
        raw=json.dumps(RESULT,ensure_ascii=False)
        with patch("providers.nano_request",side_effect=[nano_reply('{"scores":'),nano_reply("Here is the result:\n"+raw)]) as request:
            result=evaluate(QUESTION,ANSWER,SKILL,"NanoGPT","test-model",SECRET)
        self.assertEqual(result["score"],74)
        self.assertEqual(request.call_count,2)
        self.assertIn("Required JSON schema",request.call_args.args[2]["messages"][0]["content"])
        self.assertIn("previous response",request.call_args.args[2]["messages"][0]["content"])
        records=read_logs()
        self.assertEqual([row["status"] for row in records],["success","started","retry","started"])
        self.assertEqual(len({row["request_id"] for row in records}),1)
        retry=records[2]
        self.assertEqual(retry["code"],"invalid_json")
        self.assertEqual(retry["json_line"],1)
        self.assertEqual(retry["question_id"],QUESTION["id"])
        self.assertEqual(retry["provider"],"NanoGPT")
        self.assertEqual(retry["attempt"],1)
        self.assertEqual(log_path().stat().st_mode&0o777,0o600)
        content=log_path().read_text()
        for private in (SECRET,ANSWER,QUESTION["body"],RESULT["feedback"],RESULT["example_answer"]):
            self.assertNotIn(private,content)

    def test_invalid_rubrics_retry_then_fail(self):
        invalid=dict(RESULT,scores=dict(RESULT["scores"],technical_accuracy=41))
        with patch("providers.nano_request",return_value=nano_reply(json.dumps(invalid))) as req:
            with self.assertRaises(ResponseFormatError):
                evaluate(QUESTION,ANSWER,SKILL,"NanoGPT","test-model",SECRET)
        self.assertEqual(req.call_count,2)
        rows=read_logs()
        self.assertEqual(rows[0]["status"],"error")
        self.assertEqual(rows[0]["code"],"invalid_rubric_score")
        self.assertEqual(rows[0]["attempt"],2)

    def test_truncation_retry_and_no_transport_retry(self):
        with patch("providers.nano_request",side_effect=[nano_reply("",finish="length"),nano_reply(json.dumps(RESULT))]) as req:
            self.assertEqual(evaluate(QUESTION,ANSWER,SKILL,"NanoGPT","test-model",SECRET)["score"],74)
            self.assertEqual(req.call_count,2)
        self.assertEqual(next(row for row in read_logs() if row["status"]=="retry")["code"],"truncated_response")
        with patch("providers.nano_request",side_effect=ProviderError("bad request","http_error",http_status=401)) as req:
            with self.assertRaises(ProviderError):
                evaluate(QUESTION,ANSWER,SKILL,"NanoGPT","test-model",SECRET)
            self.assertEqual(req.call_count,1)
        self.assertEqual(read_logs()[0]["http_status"],401)

    def test_codex_structured_schema(self):
        def run(cmd, **kwargs):
            schema=json.loads(Path(cmd[cmd.index("--output-schema")+1]).read_text())
            self.assertEqual(schema,EVALUATION_SCHEMA)
            self.assertEqual(set(schema["required"]),{"scores","feedback","example_answer"})
            Path(cmd[cmd.index("--output-last-message")+1]).write_text(json.dumps(RESULT))
            return SimpleNamespace(returncode=0,stderr="")
        with patch("providers.shutil.which",return_value="/fake/codex"),patch("providers.subprocess.run",side_effect=run):
            self.assertEqual(evaluate(QUESTION,ANSWER,SKILL,"ChatGPT","test-model")["score"],74)

    def test_nano_content_blocks(self):
        with patch("providers.nano_request",return_value=nano_reply([{"type":"text","text":json.dumps(RESULT)}])):
            self.assertEqual(ask("NanoGPT","model","system",{},SECRET),RESULT)

    def test_logging_redaction_and_bounded_history(self):
        with patch("diagnostics.MAX_RECORDS",3):
            for i in range(5):
                self.assertTrue(log_event(secret=SECRET,request_id=str(i),model="model-"+SECRET,answer=ANSWER,status="success"))
        rows=read_logs()
        self.assertEqual([row["request_id"] for row in rows],["4","3","2"])
        self.assertNotIn(SECRET,log_path().read_text())
        self.assertNotIn(ANSWER,log_path().read_text())
        self.assertIn("[redacted]",rows[0]["model"])


if __name__ == "__main__":
    unittest.main()
