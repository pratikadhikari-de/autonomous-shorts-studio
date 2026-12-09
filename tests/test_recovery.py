import copy
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch

from creative import repeated
from media import timeline, wav_seconds
from studio import DEMO, compile_html, produce, validate


class RecoveryTests(unittest.TestCase):
    def test_bad_values_are_rejected(self):
        for action in (None, [], {}):
            story = copy.deepcopy(DEMO)
            story["scenes"][0]["action"] = action
            with self.subTest(action=action), self.assertRaises(ValueError):
                validate(story)
        for durations in ([4], [4, 4, 4, float("nan")], [4, 4, 4, True]):
            with self.subTest(durations=durations), self.assertRaises(ValueError):
                compile_html(DEMO, durations, False)

    def test_preview_keeps_completed_html(self):
        with tempfile.TemporaryDirectory() as temporary, patch("studio.OUT", Path(temporary)):
            episode = produce(DEMO, True)
            published = episode / "index.html"
            published.write_text("completed composition")
            produce(DEMO, True)
            self.assertEqual(published.read_text(), "completed composition")
            self.assertTrue((episode / "preview/index.html").is_file())

    def test_silent_audio_cannot_be_a_speech_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            filename = Path(temporary) / "silence.wav"
            with wave.open(str(filename), "wb") as target:
                target.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                target.writeframes(bytes(48000))
            with self.assertRaises(ValueError):
                wav_seconds(filename)

    def test_timing_and_duplicates(self):
        times = timeline(DEMO, [1.5, 2.0, 1.1, 1.4])
        self.assertGreaterEqual(sum(times), 15)
        self.assertTrue(all(abs(round(duration * 30) - duration * 30) < 0.0001 for duration in times))
        with self.assertRaises(ValueError):
            timeline(DEMO, [14] * 4)
        same_title = {"title": "THE OFFICE ROBOT!", "dialogue": "Different lines"}
        unrelated = {"title": "Quiet balloon", "dialogue": "I slipped on a banana"}
        self.assertTrue(repeated(DEMO, [same_title]))
        self.assertFalse(repeated(DEMO, [unrelated]))
