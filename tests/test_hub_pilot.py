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

    def test_rejected_completions_keep_usage_and_never_retry(self):
        for finish, content in (("length", '{"result":'), ("stop", '{"result":42}'),
                                ("stop", 'not JSON'), (None, '{"result":"READY"}')):
            response = {"id":"fixture", "model":g.route("writer"),
                        "usage":{"prompt_tokens":12,"completion_tokens":32,"total_tokens":44},
                        "choices":[{"finish_reason":finish,"message":{"content":content}}]}
            with self.subTest(finish=finish, content=content), patch(
                    "omniroute_client.request", return_value=(response, {})) as request:
                with self.assertRaises(g.GatewayCompletionRejected) as caught:
                    g.generate(g.route("writer"), "fixture", {"type":"string"}, max_tokens=32)
                request.assert_called_once()
                self.assertEqual(caught.exception.metrics["usage"]["total_tokens"], 44)
                self.assertEqual(caught.exception.metrics["finish_reason"], finish)

    def test_director_retains_blocked_call_and_stops(self):
        from director import make_plan
        error = g.GatewayCompletionRejected("Incomplete gateway completion",
                                            {"usage":{"total_tokens":44}})
        with tempfile.TemporaryDirectory() as tmp, patch(
                "director.request_json", side_effect=error) as request:
            p = Path(tmp)
            with self.assertRaises(g.GatewayCompletionRejected):
                make_plan(g.route("writer"), "topic", 15, p, comedy=True)
            request.assert_called_once()
            receipt = json.loads((p/"inference.json").read_text())["calls"]["concepts"]
            self.assertEqual(receipt["status"], "blocked")
            self.assertEqual(receipt["usage"]["total_tokens"], 44)
            self.assertFalse((p/"selected.json").exists())

    def test_director_stops_after_invalid_semantic_plan(self):
        from director import make_plan
        with tempfile.TemporaryDirectory() as tmp, patch(
                "director.request_json", return_value=({"scenes":[]}, {})) as request:
            p = Path(tmp)
            with self.assertRaises(ValueError):
                make_plan(g.route("writer"), "topic", 15, p)
            request.assert_called_once()
            self.assertEqual(len(list(p.glob("plan-attempt-*.json"))), 1)
            self.assertFalse((p/"selected.json").exists())

    def test_groq_storyboard_uses_strict_schema_with_low_reasoning(self):
        response = {"choices":[{"finish_reason":"stop","message":{"content":'{"result":"READY"}'}}]}
        with patch("omniroute_client.request", return_value=(response,{})) as request:
            _, metrics = g.generate(g.route("writer"), "fixture", {"type":"string"},
                                    max_tokens=32, json_mode="json_schema")
        payload = request.call_args.args[2]
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertTrue(payload["response_format"]["json_schema"]["strict"])
        self.assertEqual(metrics["response_format"], "json_schema")
        request.assert_called_once()

    def test_resume_counts_blocked_call_and_reserves_final_vision(self):
        from director import CRITERIA, make_plan
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,
                {"STUDIO_HUB_MAX_REQUESTS":"9"}), patch("director.request_json",
                side_effect=g.GatewayUnavailable("fixture stop")) as request:
            p = Path(tmp)
            (p/"concepts.json").write_text(json.dumps([
                {"title":str(i),"premise":"fixture"} for i in range(3)]))
            (p/"concept-reviews.json").write_text(json.dumps([
                {"index":i,"duplicate":False,**dict.fromkeys(CRITERIA,8)} for i in range(3)]))
            (p/"inference.json").write_text(json.dumps({"calls":{
                "concepts":{"status":"schema_valid"}, "concept-reviews":{"status":"schema_valid"},
                "prior_storyboard":{"status":"blocked"}}}))
            with self.assertRaises(g.GatewayUnavailable):
                make_plan(g.route("writer"), "topic", 15, p, comedy=True)
            request.assert_called_once()
            self.assertEqual(request.call_args.args[2]["properties"]["scenes"]["maxItems"],4)
            self.assertEqual(request.call_args.kwargs["json_mode"],"json_schema")
            rows=json.loads((p/"inference.json").read_text())["calls"]
            self.assertEqual(len(rows),4)
            self.assertEqual(rows["prior_storyboard"]["status"],"blocked")

    def test_constrained_scene_pair_preserves_storyboard_and_budget(self):
        from director import make_plan
        from test_director import PLAN, ART
        compact = {
            "shapes":[{"kind":"rect","id":f"s{i}","p":"","v":[i*30,40,25,30,0],
                       "d":"","f":"#ffaa00","s":"none","w":0} for i in range(4)],
            "motions":[{"id":"s0","property":"x","start":0,"end":10,"style":"once"}],
        }
        plan = {**PLAN, "scenes":[{**PLAN["scenes"][0],"label":str(i),
                "seconds": seconds} for i,seconds in enumerate((4,4,4,3))]}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,
                {"STUDIO_HUB_MAX_REQUESTS":"9","STUDIO_SCENE_CONTRACT":"typed"}), patch(
                "director.request_json", side_effect=[([compact,compact],{}),(compact,{})]) as request:
            p = Path(tmp)
            (p/"plan-accepted.json").write_text(json.dumps(plan))
            (p/"scene-01-accepted.json").write_text(json.dumps(ART))
            (p/"inference.json").write_text(json.dumps({"calls":{
                str(i):{"status":"blocked" if i==5 else "schema_valid"} for i in range(6)}}))
            board = make_plan(g.route("writer"), "topic", 15, p, scene_model=g.route("writer"))
            self.assertEqual(len(json.loads(board.read_text())["scenes"]),4)
            self.assertEqual(request.call_count,2)
            self.assertEqual(request.call_args_list[0].args[2]["maxItems"],2)
            self.assertTrue(all(call.kwargs["json_mode"]=="json_schema" for call in request.call_args_list))
            self.assertEqual(len(json.loads((p/"inference.json").read_text())["calls"]),8)
            self.assertEqual(json.loads((p/"scene-01-accepted.json").read_text()),ART)

    def test_review_retains_rejected_completion(self):
        from director import review
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/"verification.json").write_text(json.dumps({"media":{"decoded":True},
                **{gate:{"status":"PASS"} for gate in ("asr","readability","sync")}}))
            (p/"story.json").write_text('{"scenes":[]}')
            (p/"review-board.jpg").write_bytes(b"fixture")
            with patch("director.request_json", side_effect=g.GatewayCompletionRejected(
                    "Incomplete gateway completion", {"usage":{"total_tokens":44}})) as request:
                with self.assertRaises(g.GatewayCompletionRejected):
                    review(g.route("review"), "topic", p)
                request.assert_called_once()
            receipt = json.loads((p/"director-review.json").read_text())
            self.assertFalse(receipt["ready"])
            self.assertEqual(receipt["status"], "blocked")
            self.assertEqual(receipt["metrics"]["usage"]["total_tokens"], 44)

    def test_no_retry_or_fallback(self):
        with patch("omniroute_client.request", side_effect=g.GatewayUnavailable("429")) as request:
            with self.assertRaises(g.GatewayUnavailable):
                g.generate(g.route("writer"),"fixture",{},max_tokens=32)
            request.assert_called_once()
