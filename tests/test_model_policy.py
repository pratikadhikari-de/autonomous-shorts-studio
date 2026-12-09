import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from model_policy import GIB, model_ram_budget, pick

class ModelPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tags = {"qwen3:8b": {"size": 5*GIB, "digest": "a"},
                     "qwen3.8:27b": {"size": 18*GIB, "digest": "b"},
                     "qwen3.5:9b": {"size": 6*GIB, "digest": "c"}}
        self.show = lambda tag: {"capabilities": ["vision"] if tag != "qwen3:8b" else []}

    def test_writer_and_service_budget(self):
        with patch.dict(os.environ, {"STUDIO_REQUIRE_GPU":"1", "STUDIO_OLLAMA_MEM_BYTES":str(35*GIB)}):
            self.assertEqual(model_ram_budget(lambda: {"ram_available_gib": 10}), 35)
        self.assertEqual(pick(self.tags, "writer", 35, 4096, self.show), "qwen3:8b")
        self.assertEqual(pick(self.tags, "review", 35, 8192, self.show), "qwen3.8:27b")

    def test_vision_and_memory_gate(self):
        self.assertEqual(pick(self.tags, "review", 16, 4096, self.show), "qwen3.5:9b")
        with self.assertRaises(RuntimeError):
            pick(self.tags, "review", 35, 4096, self.show, "qwen3:8b")
        with self.assertRaises(RuntimeError):
            pick(self.tags, "scene", 12, 8192, self.show, "qwen3.8:27b")

    def test_rank_only_matching_benchmark_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp)/"policy.json"
            row = {"model":"qwen3.5:9b","digest":"wrong","trials":10,"passed":10,"quality":90}
            report.write_text(json.dumps({"writer":[row]}))
            self.assertEqual(pick(self.tags,"writer",35,4096,self.show,benchmark_file=report),"qwen3:8b")
            row["digest"] = "c"
            report.write_text(json.dumps({"writer":[row]}))
            self.assertEqual(pick(self.tags,"writer",35,4096,self.show,benchmark_file=report),"qwen3.5:9b")
