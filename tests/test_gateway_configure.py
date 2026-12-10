import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

import gateway_configure as config
import provider_operator as op
from omniroute_client import NO_APPROVED_MODELS

MODEL = "openai/gpt-oss-120b"
SETTINGS = {"freeAccessPolicy": "strict", "hidePaidModels": True, "excludeTosAvoid": True,
            "cloudEnabled": False, "settingsRevision": 3, "modelVisibilityAllowlist": [NO_APPROVED_MODELS]}
DISCOVERY = {"authentication": "VALID", "models": [{"id": MODEL}]}
QUOTA = {"requests_per_day": {"remaining": 900}, "tokens_per_minute": {"remaining": 7000}}


class NativeConfigTests(unittest.TestCase):
    def test_requires_owner_free_tier_confirmation(self):
        with patch.object(config, "read_env", return_value={"GROQ_API_KEY": "test"}), \
             patch.object(op, "read_key", return_value="test"), \
             patch.object(config, "discover", return_value=DISCOVERY), \
             patch.object(op, "local") as call:
            result, code = config.configure_groq(True)
            self.assertEqual(code, 1)
            self.assertEqual(result["status"], "BLOCKED_CONFIRM_FREE_ORGANIZATION")
            call.assert_not_called()

    def test_strict_settings_and_cloud_sync_are_mandatory(self):
        self.assertTrue(config.strict_settings(SETTINGS))
        for key, value in (("cloudEnabled", True), ("freeAccessPolicy", "off"),
                           ("excludeTosAvoid", False), ("hidePaidModels", False)):
            self.assertFalse(config.strict_settings({**SETTINGS, key: value}))

    def test_import_never_runs_validation_and_settings_patch_is_cas_guarded(self):
        after = {**SETTINGS, "settingsRevision": 4, "modelVisibilityAllowlist": ["groq/" + MODEL]}
        with TemporaryDirectory() as directory, \
             patch.object(op, "CREDENTIALS", Path(directory)), \
             patch.object(config, "read_env", return_value={"GROQ_API_KEY": "test", "STUDIO_GROQ_FREE_PLAN_CONFIRMED": "1"}), \
             patch.object(op, "read_key", return_value="test"), \
             patch.object(config, "discover", return_value=DISCOVERY), \
             patch.object(config, "groq_quota_sample", return_value=QUOTA), \
             patch.object(op, "safe_connections", side_effect=[[], [{"id": "test-id", "provider": "groq", "isActive": True}]]), \
             patch.object(op, "routing", return_value={"strict": True}), \
             patch.object(op, "local", side_effect=[(200, SETTINGS),
                 (200, {"success": 1, "failed": 0, "created": [{"id": "test-id"}]}),
                 (200, SETTINGS), (200, after), (200, after)]) as call:
            result, code = config.configure_groq(True)
            self.assertEqual(code, 0)
            self.assertFalse(result["production_eligible"])
            self.assertFalse(call.call_args_list[1].kwargs["payload"]["validateKeys"])
            self.assertEqual(call.call_args_list[3].kwargs["method"], "PATCH")
            self.assertEqual(call.call_args_list[3].kwargs["payload"]["expectedRevision"], 3)
            self.assertNotIn("apiKey", str(result))

    def test_missing_quota_blocks_all_gateway_writes(self):
        with patch.object(config, "read_env", return_value={"GROQ_API_KEY": "test", "STUDIO_GROQ_FREE_PLAN_CONFIRMED": "1"}), \
             patch.object(op, "read_key", return_value="test"), \
             patch.object(config, "discover", return_value=DISCOVERY), \
             patch.object(config, "groq_quota_sample", return_value={}), \
             patch.object(op, "local") as call:
            result, code = config.configure_groq(True)
            self.assertEqual(code, 1)
            self.assertEqual(result["status"], "BLOCKED_NO_POSITIVE_LIVE_QUOTA")
            call.assert_not_called()
