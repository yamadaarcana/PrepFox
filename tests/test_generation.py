import sys
import unittest
import time
from concurrent.futures import CancelledError
from generation import GenerationJob
from providers import ProviderError

PAYLOAD={"skill":{"id":"1.1.1"},"provider":"ChatGPT","model":"test","difficulty":"normal","key":"test-only"}
def command(script):
    return [sys.executable,"-c",script]

class TestGeneration(unittest.TestCase):
    def test_success(self):
        job=GenerationJob(PAYLOAD,command=command("import json,sys; json.load(sys.stdin); print(json.dumps({'question':'Q','reference':'A'}))"))
        self.assertEqual(job.future.result(timeout=5),("Q","A"))
        self.assertEqual(job.result(),("Q","A"))
    def test_cancel(self):
        job=GenerationJob(PAYLOAD,command=command("import time,sys; sys.stdin.read(); time.sleep(60)"))
        time.sleep(.25)
        job.cancel()
        with self.assertRaises(CancelledError):
            job.future.result(timeout=5)
        with self.assertRaises(CancelledError):
            job.result()
    def test_provider_error(self):
        job=GenerationJob(PAYLOAD,command=command("import json,sys; sys.stdin.read(); print(json.dumps({'error':'failed'}))"))
        with self.assertRaisesRegex(ProviderError,"failed"):
            job.future.result(timeout=5)
