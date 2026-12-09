import json
import os
import unittest
import urllib.error
from unittest.mock import patch
import omniroute_client as g
import creative

GOOD = {"freeAccessPolicy":"strict", "hidePaidModels":True, "excludeTosAvoid":True,
        "modelVisibilityAllowlist":["nvidia/*","openrouter/*"]}
class GatewayTests(unittest.TestCase):
    def test_onboarding_allowlist_blocks_dispatch(self):
        state = {**GOOD, "modelVisibilityAllowlist": [g.NO_APPROVED_MODELS]}
        with patch("omniroute_client.request", return_value=(state, {})) as request:
            self.assertEqual(g.describe()["visible_models"], [])
            with self.assertRaisesRegex(g.GatewayUnavailable, "No provider models"):
                g.generate(g.ROUTES["writer"], "test", {}, max_tokens=50)
            self.assertTrue(all(call.args[0] == "/api/settings" for call in request.call_args_list))

    def test_gateway_http_errors_stop_without_retry_or_body_logging(self):
        for code in (401, 403, 429, 502, 503):
            with self.subTest(code=code), patch.dict(os.environ, {"TEST_KEY": "mock-key"}), \
                    patch("urllib.request.OpenerDirector.open", side_effect=urllib.error.HTTPError(
                        g.BASE, code, "test", {"Retry-After": "30"} if code == 429 else {}, None)) as opener:
                with self.assertRaisesRegex(g.GatewayUnavailable, f"HTTP {code}"):
                    g.request("/v1/chat/completions", "TEST_KEY", {})
                opener.assert_called_once()

    def test_strict_policy_blocks_disabled_unknown_and_wildcard(self):
        for bad in ({}, {**GOOD,"freeAccessPolicy":"off"}, {**GOOD,"excludeTosAvoid":False},
                    {**GOOD,"modelVisibilityAllowlist":[]},{**GOOD,"modelVisibilityAllowlist":["*/*"]}):
            with patch("omniroute_client.request", return_value=(bad,{})), self.assertRaises(g.GatewayUnavailable):
                g.check_policy()
    def test_route_role_and_no_paid_override(self):
        with patch.dict(os.environ, {"STUDIO_INFERENCE_BACKEND":"omniroute"},clear=True), patch("creative.api") as local:
            self.assertEqual(creative.choose_model(role="review"), "auto/vision:free")
            with self.assertRaises(ValueError):
                creative.choose_model("auto/thrifty")
            creative.unload("auto/vision:free")
            local.assert_not_called()
    def test_schema_and_provenance(self):
        schema = {"type":"array","items":{"type":"string"},"minItems":1}
        response = {"id":"r","model":"provider/model","choices":[{"finish_reason":"stop",
                    "message":{"content":json.dumps({"result":["hello"]})}}],"usage":{"total_tokens":12}}
        with patch("omniroute_client.request",side_effect=[(GOOD,{}),(response,{})]) as req:
            value,metrics=g.generate(g.ROUTES["writer"],"prompt",schema,max_tokens=50)
            self.assertEqual(value,["hello"])
            self.assertEqual(metrics["reported_model"],"provider/model")
            self.assertEqual(req.call_args.args[2]["model"],"auto/reasoning:free")
            self.assertEqual(req.call_args.args[2]["max_tokens"],50)
        response["choices"][0]["message"]["content"]='{"result":[4]}'
        with patch("omniroute_client.request",side_effect=[(GOOD,{}),(response,{})]),self.assertRaises(ValueError):
            g.generate(g.ROUTES["writer"],"prompt",schema,max_tokens=50)
    def test_quota_failure_never_falls_back_to_local(self):
        with patch.dict(os.environ, {"STUDIO_INFERENCE_BACKEND":"omniroute"},clear=True), \
             patch("omniroute_client.request", side_effect=[(GOOD,{}),g.GatewayUnavailable("429")]), \
             patch("creative.api") as local:
            with self.assertRaises(g.GatewayUnavailable):
                creative.request_json(g.ROUTES["writer"],"test",{"type":"object"})
            local.assert_not_called()

    def test_api_director_preserves_route_provenance_without_ollama(self):
        import tempfile
        from pathlib import Path
        from director import make_plan
        from test_director import PLAN, ART
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                "STUDIO_INFERENCE_BACKEND":"omniroute","STUDIO_LOCAL_VOICE":"kokoro",
                "STUDIO_SCENE_CONTRACT":"svg"},clear=True), \
                patch("director.gateway.check_policy",return_value=["nvidia/*"]), \
                patch("director.api") as local, \
                patch("director.request_json",side_effect=[(dict(PLAN),{"backend":"omniroute"}),
                    (ART,{}),(ART,{}),(ART,{})]):
            root=Path(tmp)
            board=make_plan(g.ROUTES["writer"],"topic",15,root,scene_model=g.ROUTES["scene"])
            data=json.loads(board.read_text())
            self.assertEqual(data["direction"]["speech_engine"],"kokoro")
            self.assertEqual(data["direction"]["voice_size"],"82M")
            evidence=json.loads((root/"inference.json").read_text())
            self.assertEqual(evidence["backend"],"omniroute")
            self.assertNotIn("digests",evidence)
            self.assertFalse(evidence["local_model_loaded"])
            local.assert_not_called()

    def test_vision_uses_jpeg_and_separate_role(self):
        import base64
        schema={"type":"object"}
        jpeg=base64.b64encode(b"\xff\xd8fake").decode()
        response={"choices":[{"finish_reason":"stop","message":{"content":'{"result":{}}'}}]}
        with patch("omniroute_client.request",side_effect=[(GOOD,{}),(response,{})]) as req:
            g.generate(g.ROUTES["review"],"inspect",schema,max_tokens=50,images=[jpeg])
            self.assertEqual(req.call_args.args[2]["messages"][1]["content"][1]["image_url"]["url"],
                             "data:image/jpeg;base64,"+jpeg)
        with self.assertRaises(ValueError):
            g.generate(g.ROUTES["writer"],"inspect",schema,max_tokens=50,images=[jpeg])
