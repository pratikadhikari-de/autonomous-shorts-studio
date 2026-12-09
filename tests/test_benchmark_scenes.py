import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmark_scenes import generate, summarize
from creative import api

class BenchmarkSummaryTests(unittest.TestCase):
    def test_interrupted_stream_preserves_received_chunks(self):
        response = io.BytesIO(b'{"response":"partial","done":false}\n')
        chunks = []
        with patch("creative.urllib.request.urlopen", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "stream closed before completion"):
                api("generate", {"stream": True}, record_chunk=chunks.append)
        self.assertEqual(chunks, [{"response": "partial", "done": False}])

    def test_completed_trials_are_preserved_on_resume(self):
        def ollama(endpoint, payload=None):
            return {"tags": {"models": [{"name": "test", "digest": "digest"}]},
                    "version": {"version": "test"}, "ps": {"models": []},
                    "show": {"details": {"quantization_level": "test"}}}[endpoint]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (patch("benchmark_scenes.api", side_effect=ollama),
                  patch("benchmark_scenes.choose_model"), patch("benchmark_scenes.unload"),
                  patch("benchmark_scenes.gpu_used_mib", return_value=[]),
                  patch("benchmark_scenes.sample_call", side_effect=ValueError("Invalid response")) as sample,
                  patch("builtins.print")):
                generate(root, ["test"], ("Single brief",))
                generate(root, ["test"], ("Single brief",))
                self.assertEqual(sample.call_count, 6)
            for contract in ("svg", "typed"):
                result = json.loads((root / "test" / contract / "01" / "result.json").read_text())
                self.assertEqual(result["generation"], "FAIL")
                self.assertEqual(len(result["attempts"]), 3)

    def test_summary_does_not_count_parse_only_as_rendered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"experiment.json").write_text(json.dumps({"models":["qwen3:8b"]}))
            model = root/"qwen3_8b"
            trial = model/"typed"/"01"
            trial.mkdir(parents=True)
            (model/"model.json").write_text(json.dumps({"status":"ELIGIBLE"}))
            (trial/"result.json").write_text(json.dumps({"generation":"VALID","attempts":[{}],
                       "render":"PENDING","brief":"Test"}))
            with patch("builtins.print"):
                summarize(root)
            rows = json.loads((root/"summary.json").read_text())
            self.assertEqual(rows[1]["first_attempt_valid"],1)
            self.assertEqual(rows[1]["rendered"],0)
            self.assertEqual(rows[0]["trials"],0)
