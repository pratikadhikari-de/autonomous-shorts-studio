from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from omniroute_client import GatewayUnavailable
import openrouter_studio as studio


MODEL = "example/verified:free"


class ProductionGuardTests(unittest.TestCase):
    def test_receipt_requires_same_key_and_fresh_evidence(self):
        now = datetime.now(timezone.utc)
        evidence = {"model": MODEL, "status": "PASS", "output_verified": True,
                    "reported_zero_cost": True, "checked_at": now.isoformat()}
        signed = {"inference": evidence, "signature": studio.sign_receipt("test-key", evidence)}
        self.assertEqual(studio.verified_model("test-key", signed, now), MODEL)
        with self.assertRaises(GatewayUnavailable):
            studio.verified_model("other-key", signed, now)
        with self.assertRaises(GatewayUnavailable):
            studio.verified_model("test-key", signed, now + timedelta(days=2))

    def test_paid_or_changed_catalog_stops_before_completion(self):
        with patch.object(studio, "authorize", return_value=("test-key", MODEL)), \
                patch.object(studio, "http", return_value=(200, {"data": []})), \
                patch.object(studio, "openrouter_completion") as completion:
            with self.assertRaises(GatewayUnavailable):
                studio.dispatch({}, images=False, timeout=90)
        completion.assert_not_called()

    def test_missing_cost_and_quota_fail_closed(self):
        with patch.object(studio, "authorize", return_value=("test-key", MODEL)), \
                patch.object(studio, "check_live_model"), \
                patch.object(studio, "openrouter_completion") as completion:
            for result in ((429, {}), (200, {"model": MODEL, "id": "gen-test"})):
                completion.return_value = result
                with self.assertRaises(GatewayUnavailable):
                    studio.dispatch({}, images=False, timeout=90)

    def test_advertised_image_capability_is_required_for_review(self):
        model = {"id": MODEL, "pricing": {"prompt": "0", "completion": "0"},
                 "architecture": {"input_modalities": ["text"]}}
        with patch.object(studio, "http", return_value=(200, {"data": [model]})):
            studio.check_live_model(MODEL)
            with self.assertRaises(GatewayUnavailable):
                studio.check_live_model(MODEL, images=True)
