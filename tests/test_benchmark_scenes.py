import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from benchmark_scenes import summarize

class BenchmarkSummaryTests(unittest.TestCase):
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
