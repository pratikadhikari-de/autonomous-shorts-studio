from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import provider_metadata as metadata
import provider_operator as operator


FREE = "example/studio:free"
COST = {"pricing": {"prompt": "0", "completion": "0"}}


class ProviderProbeTests(unittest.TestCase):
    def test_vercel_credit_endpoint_checks_auth_without_treating_balance_as_free(self):
        public = {"data": [{"id": "test/model", "pricing": {"prompt": "1", "completion": "2"}}]}
        credits = {"balance": "4.50", "total_used": "0.50", "label": "test-secret"}
        with patch.object(metadata, "http", side_effect=[(200, public), (200, credits)]) as call:
            report = metadata.discover("vercel", "test-secret")
        self.assertEqual(call.call_args_list[1].args[0], "https://ai-gateway.vercel.sh/v1/credits")
        self.assertEqual(report["authentication"], "VALID")
        self.assertEqual(report["account_quota"], {"balance_usd": "4.50", "total_used_usd": "0.50"})
        self.assertEqual(report["models"][0]["classification"], "PAID")
        self.assertNotIn("test-secret", str(report))

    def test_zai_protected_metadata_finds_zero_price_candidates_without_authorizing_inference(self):
        models = {"data": [{"id": "glm-4.6v-flash"}, {"id": "glm-5.3-flash"}]}
        with patch.object(metadata, "http", side_effect=[(401, {}), (200, models)]):
            report = metadata.discover("zai", "test-secret")
        self.assertEqual(report["authentication"], "VALID")
        self.assertEqual([row["classification"] for row in report["models"]],
                         ["FREE_PLAN_CANDIDATE", "UNKNOWN"])
        self.assertEqual(metadata.test_free("zai", "test-secret", "glm-4.6v-flash", report)["status"],
                         "BLOCKED")

    def test_public_nvidia_catalog_cannot_authenticate(self):
        models = {"data": [{"id": "z-ai/glm-5.3-flash"}]}
        with patch.object(metadata, "http", return_value=(200, models)):
            report = metadata.discover("nvidia", "test-secret")
        self.assertEqual(report["authentication"], "UNKNOWN")
        self.assertEqual(report["models"][0]["classification"], "FREE_TRIAL_ONLY")
        self.assertNotIn("test-secret", str(report))

    def test_openrouter_private_metadata_uses_an_independent_auth_flow(self):
        account = {"data": {"is_management_key": False, "label": "test-secret", "limit_reset": "daily"}}
        with patch.object(metadata, "http", side_effect=[(200, {"data": [{"id": FREE, **COST}]}),
                                                        (200, account)]) as call:
            report = metadata.discover("openrouter", "test-secret")
        self.assertEqual(report["authentication"], "VALID")
        self.assertEqual(report["account_quota"], {"key_spend_reset": "daily"})
        self.assertEqual(report["models"][0]["classification"], "FREE_BUT_GATEWAY_UNSUPPORTED")
        self.assertEqual(call.call_args_list[1].args[0], metadata.OPENROUTER + "/key")
        self.assertNotIn("test-secret", str(report))

    def test_zero_price_requires_free_suffix_and_every_price_to_be_zero(self):
        self.assertTrue(metadata.free_variant(FREE, COST))
        self.assertFalse(metadata.free_variant("example/studio", COST))
        self.assertFalse(metadata.free_variant(FREE, {"pricing": {"prompt": "0"}}))
        self.assertFalse(metadata.free_variant(FREE, {"pricing": {**COST["pricing"], "request": "0.001"}}))

    def test_evaluation_is_blocked_without_auth_or_exact_model(self):
        report = {"authentication": "UNKNOWN", "models": [metadata.classify("openrouter", FREE, COST, "UNKNOWN")],
                  "account_quota": {}}
        with patch.object(metadata, "http") as call:
            self.assertEqual(metadata.test_free("openrouter", "test", FREE, report)["status"], "BLOCKED")
            report["authentication"] = "VALID"
            self.assertEqual(metadata.test_free("openrouter", "test", "example/paid", report)["status"], "BLOCKED")
            self.assertEqual(metadata.test_free("nvidia", "test", FREE, report)["status"], "BLOCKED")
        call.assert_not_called()

    def test_success_requires_observed_real_output_on_exact_model(self):
        report = {"authentication": "VALID", "models": [metadata.classify("openrouter", FREE, COST, "VALID")],
                  "account_quota": {}}
        response = {"model": FREE, "id": "gen-test", "choices": [{"message": {"content": "STUDIO_OK"}}],
                    "usage": {"cost": 0, "prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}}
        with patch.object(metadata, "http", return_value=(200, response)) as call:
            result = metadata.test_free("openrouter", "test", FREE, report)
        self.assertTrue(result["output_verified"])
        self.assertEqual(result["usage"]["total_tokens"], 15)
        self.assertFalse(call.call_args.args[2]["provider"]["allow_fallbacks"])
        self.assertEqual(call.call_args.args[2]["provider"]["max_price"], {"prompt": 0, "completion": 0})
        response["model"] = "example/different"
        with patch.object(metadata, "http", return_value=(200, response)):
            self.assertEqual(metadata.test_free("openrouter", "test", FREE, report)["status"], "FAILED")

    def test_credentials_file_permissions_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(operator, "CREDENTIALS", Path(directory)):
                path = Path(directory) / "nvidia"
                operator.save(path, "unprinted-test-secret\n")
                self.assertEqual(operator.read_key("nvidia"), "unprinted-test-secret")
                os.chmod(path, 0o644)
                with self.assertRaises(ValueError):
                    operator.read_key("nvidia")
                (Path(directory) / "groq").symlink_to(path)
                with self.assertRaises(OSError):
                    operator.read_key("groq")

    def test_saved_custom_host_is_never_refreshed(self):
        with patch.object(operator, "local") as call:
            result = operator.saved_models({"id": "123", "provider": "nvidia",
                                            "providerSpecificData": {"baseUrl": "https://example.com"}})
        self.assertEqual(result["source"], "CUSTOM_CONNECTION_SKIPPED")
        call.assert_not_called()

    def test_operator_inventory_expires_discovery_and_inference_evidence(self):
        now = datetime.now(timezone.utc)
        document = {"provider": "openrouter", "authentication": "VALID", "checked_at": now.isoformat(),
                    "models": [metadata.classify("openrouter", FREE, COST, "VALID")],
                    "inference": {"status": "PASS", "model": FREE, "reported_zero_cost": True,
                                  "checked_at": now.isoformat()}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "openrouter.json"
            with patch.object(operator, "INVENTORY", path.parent):
                path.write_text(json.dumps(document))
                self.assertEqual(len(operator.free_inventory()["verified_free"]), 1)
                yesterday = (now - timedelta(days=2)).isoformat()
                document["inference"]["checked_at"] = yesterday
                path.write_text(json.dumps(document))
                self.assertFalse(operator.free_inventory()["verified_free"])
                document["checked_at"] = yesterday
                path.write_text(json.dumps(document))
                self.assertTrue(operator.free_inventory()["evaluated_variants"][0]["stale"])

    def test_groq_quota_header_sample(self):
        from unittest.mock import MagicMock
        response = MagicMock()
        response.status = 200
        response.headers = {"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "999",
                            "x-ratelimit-reset-requests": "23h4m", "x-ratelimit-limit-tokens": "8000",
                            "x-ratelimit-remaining-tokens": "7999", "x-ratelimit-reset-tokens": "1.2s"}
        with patch.object(metadata.OPENER, "open") as opener:
            opener.return_value.__enter__.return_value = response
            quota = metadata.groq_quota_sample("secret")
            self.assertEqual(quota["requests_per_day"], {"limit": 1000, "remaining": 999, "reset_in": "23h4m"})
            self.assertEqual(quota["tokens_per_minute"]["remaining"], 7999)
            self.assertNotIn("secret", str(quota))
            response.headers = {}
            self.assertEqual(metadata.groq_quota_sample("secret"), {})
