import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import omniroute_client as g


class HubPilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.key = Path(temp.name) / "key"
        self.key.write_text("fixture-key")
        self.key.chmod(0o600)
        env = patch.dict(os.environ, {
            "STUDIO_INFERENCE_BACKEND":"hub-pilot", "STUDIO_HUB_KEY_FILE":str(self.key),
            "STUDIO_HUB_MAX_OUTPUT":"512", "STUDIO_WRITER_MODEL":"groq/openai/gpt-oss-120b",
            "STUDIO_SCENE_MODEL":"openrouter/fixture/model:free",
            "STUDIO_REVIEW_MODEL":"groq/qwen/qwen3.8-27b",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_exact_roles_and_cap(self):
        self.assertEqual(g.route("writer"), "groq/openai/gpt-oss-120b")
        self.assertEqual(g.hub_output_cap(), 512)
        with self.assertRaises(ValueError):
            g.route("writer", "auto/reasoning:free")
        with patch("omniroute_client.request") as request:
            with self.assertRaises(g.GatewayUnavailable):
                g.generate(g.route("writer"), "fixture", {}, max_tokens=513)
            request.assert_not_called()

    def test_scoped_request_and_no_management_key(self):
        response = {"id":"fixture", "model":g.route("writer"),
            "choices":[{"finish_reason":"stop","message":{"content":'{"result":"READY"}'}}]}
        with patch("omniroute_client.request", return_value=(response,{})) as request:
            value, metrics = g.generate(g.route("writer"), "fixture", {"type":"string"}, max_tokens=32)
            self.assertEqual(value,"READY")
            self.assertEqual(metrics["backend"],"hub-pilot")
            request.assert_called_once()
            self.assertEqual(request.call_args.args[0:2],("/v1/chat/completions","STUDIO_HUB_PROJECT_KEY"))
            self.assertEqual(request.call_args.args[2]["model"],g.route("writer"))

    def test_invalid_key_endpoint_and_paid_route_are_rejected(self):
        self.key.chmod(0o644)
        with self.assertRaises(g.GatewayUnavailable):
            g.check_policy()
        self.key.chmod(0o600)
        with patch.dict(os.environ, {"STUDIO_HUB_BASE":"https://example.invalid"}):
            with self.assertRaises(g.GatewayUnavailable):
                g.check_policy()
        with patch.dict(os.environ, {"STUDIO_WRITER_MODEL":"openrouter/fixture/paid"}):
            with self.assertRaises(g.GatewayUnavailable):
                g.check_policy()
        with self.assertRaises(ValueError):
            g.request("/api/settings","STUDIO_OMNIROUTE_POLICY_KEY")

    def test_no_retry_or_fallback(self):
        with patch("omniroute_client.request", side_effect=g.GatewayUnavailable("429")) as request:
            with self.assertRaises(g.GatewayUnavailable):
                g.generate(g.route("writer"),"fixture",{},max_tokens=32)
            request.assert_called_once()
