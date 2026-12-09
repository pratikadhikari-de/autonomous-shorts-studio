import json
import os
import unittest
from unittest.mock import patch
import omniroute_client as g
import creative

GOOD = {"freeAccessPolicy":"strict", "hidePaidModels":True, "excludeTosAvoid":True,
        "modelVisibilityAllowlist":["nvidia/*","openrouter/*"]}
class GatewayTests(unittest.TestCase):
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
