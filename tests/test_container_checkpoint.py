import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave
from studio import DEMO, render_speech
from media import digest


class ContainerCheckpointTests(unittest.TestCase):
    def test_renderer_reuses_valid_checkpoint_without_gpu_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            speech = path / "speech"
            speech.mkdir()
            for i in range(len(DEMO["scenes"])):
                with wave.open(str(speech / f"voice{i}.wav"), "wb") as w:
                    w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                    w.writeframes(b"\x01\x00" * 8000)
            marker = {"engine":"qwen3","size":"1.7B","device":"cuda",
                      "sha256":{p.name:digest(p) for p in speech.glob("*.wav")}}
            (speech / "voice-backend.json").write_text(json.dumps(marker))
            with patch.dict(os.environ, {"STUDIO_RENDER_ONLY":"1","STUDIO_QWEN_SIZE":"auto"}), patch("studio.voice_candidates") as candidates:
                saved, lengths = render_speech(DEMO, path, "qwen3")
                self.assertEqual(saved, speech)
                self.assertEqual(lengths, [1.0] * 4)
                candidates.assert_not_called()
                (speech/"voice0.wav").unlink()
                with self.assertRaises(RuntimeError):
                    render_speech(DEMO, path, "qwen3")
