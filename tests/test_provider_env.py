import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import provider_env as env
import provider_operator as operator


class ProviderEnvTests(unittest.TestCase):
    def test_literal_fields_only(self):
        self.assertEqual(env.parse_env("GROQ_API_KEY='test-key'\nNVIDIA_API_KEY=\nOTHER=ignored"),
                         {"GROQ_API_KEY": "test-key", "NVIDIA_API_KEY": ""})
        for text in ("GROQ_API_KEY=$(secret)", "GROQ_API_KEY=one two", "GROQ_API_KEY=a\nGROQ_API_KEY=b"):
            with self.assertRaises(ValueError) as error:
                env.parse_env(text)
            self.assertNotIn("secret", str(error.exception))

    def test_private_regular_file_only(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "config"
            p.write_text("GROQ_API_KEY=secret")
            p.chmod(0o600)
            self.assertEqual(env.read_env(p)["GROQ_API_KEY"], "secret")
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                env.read_env(p)
            link = p.with_name("link")
            link.symlink_to(p)
            with self.assertRaises(OSError):
                env.read_env(link)

    def test_sync_preserves_blank_conflicts_and_invalidates_changed_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            credentials = root / "keys"
            inventory = root / "reports"
            credentials.mkdir()
            inventory.mkdir()
            with patch.object(operator, "CREDENTIALS", credentials), patch.object(operator, "INVENTORY", inventory):
                operator.save(credentials / "nvidia", "existing")
                operator.save(credentials / "groq", "old")
                values = {"GROQ_API_KEY": "new-secret", "OPENROUTER_API_KEY": "new-other"}
                with patch.object(operator, "read_env", return_value=values), patch.object(operator, "local") as gateway:
                    report, code = operator.sync_env()
                    self.assertEqual(code, 1)
                    self.assertFalse((credentials / "openrouter").exists())
                    report, code = operator.sync_env(replace=True)
                    self.assertEqual(code, 0)
                    self.assertEqual(operator.read_key("groq"), "new-secret")
                    self.assertEqual(operator.read_key("nvidia"), "existing")
                    self.assertNotIn("new-secret", str(report))
                    self.assertIn("NOT_TESTED", (inventory / "groq.json").read_text())
                    gateway.assert_not_called()
