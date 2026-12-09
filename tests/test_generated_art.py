import unittest

from generated_art import validate_visual
from media import speech_tempo, timeline


class GeneratedArtTests(unittest.TestCase):
    def setUp(self):
        self.visual = {
            "svg": (
                '<svg viewBox="0 0 600 850"><defs><linearGradient id="sky">'
                '<stop offset="0" stop-color="#224488"/><stop offset="1" stop-color="#88aacc"/>'
                '</linearGradient></defs><rect width="600" height="850" fill="url(#sky)"/>'
                '<g id="subject"><circle cx="220" cy="320" r="80" fill="#ffee99"/></g></svg>'
            ),
            "motions": [{"id": "subject", "property": "x", "start": 0, "end": 45, "style": "sway"}],
        }

    def test_scopes_local_paint_and_motion_targets(self):
        safe = validate_visual(self.visual, "model-0-")
        self.assertIn('fill="url(#model-0-sky)"', safe)
        self.assertIn('id="model-0-subject"', safe)

    def test_rejects_external_resources_and_script_attributes(self):
        source = self.visual["svg"]
        for unsafe in (source.replace('url(#sky)', 'url(https://example.com/image)'),
                       source.replace('id="subject"', 'id="subject" onclick="alert(1)"'),
                       source.replace('</svg>', '<script>void 0</script></svg>')):
            with self.subTest(svg=unsafe), self.assertRaises(ValueError):
                validate_visual({**self.visual, "svg": unsafe})

    def test_keeps_the_directors_scene_lengths(self):
        story = {"style": "generated",
                 "scenes": [{"seconds": 5, "line": "An opening."},
                            {"seconds": 7, "line": "The middle."},
                            {"seconds": 3, "line": "The end."}]}
        self.assertEqual(timeline(story, [2, 4, 1], 15), [5, 7, 3])
        self.assertGreater(speech_tempo(story, [4.5, 4, 1], 15), 1)
        with self.assertRaises(ValueError):
            timeline(story, [2, 4, 1], 16)
