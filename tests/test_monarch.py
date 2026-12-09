import copy
import unittest

from creative import MONARCH_STAGES
from media import FPS, speech_tempo, timeline
from studio import compile_html, validate


class MonarchTests(unittest.TestCase):
    def setUp(self):
        self.story = {"title": "Monarch & milkweed", "style": "butterfly",
                      "scenes": [{"speaker": "human", "action": stage, "line": f"Observe the {stage} scene."}
                                 for stage in MONARCH_STAGES]}

    def test_requires_full_cycle_in_order(self):
        validate(self.story)
        invalid = copy.deepcopy(self.story)
        invalid["scenes"][0]["action"] = "adult"
        with self.assertRaisesRegex(ValueError, "eight life stages in order"):
            validate(invalid)

    def test_frame_exact_duration(self):
        durations = timeline(self.story, [3.7] * len(MONARCH_STAGES), 45)
        self.assertEqual(sum(round(duration * FPS) for duration in durations), 1350)
        self.assertTrue(all(duration >= 4.4 for duration in durations))
        with self.assertRaisesRegex(ValueError, "cannot fit"):
            timeline(self.story, [7] * len(MONARCH_STAGES), 45)
        self.assertEqual(speech_tempo(self.story, [3.7] * len(MONARCH_STAGES), 45), 1)
        self.assertGreater(speech_tempo(self.story, [5.1] * len(MONARCH_STAGES), 45), 1)

    def test_compiles_distinct_art_for_every_stage(self):
        html = compile_html(self.story, [5.625] * len(MONARCH_STAGES), False)
        self.assertIn('data-duration="45.0"', html)
        self.assertIn("Monarch &amp; milkweed", html)
        self.assertEqual(html.count('<section id='), 8)
        self.assertIn('class="chrysalis"', html)
        self.assertIn('class="butterfly"', html)
        self.assertIn("One life ends", html)
