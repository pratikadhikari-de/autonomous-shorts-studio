import copy
import unittest
from studio import DEMO, validate, compile_html

class StoryTests(unittest.TestCase):
    def test_demo(self):
        self.assertEqual(validate(DEMO), DEMO)
    def test_bad_action(self):
        story = copy.deepcopy(DEMO)
        story["scenes"][0]["action"] = "run arbitrary code"
        with self.assertRaises(ValueError):
            validate(story)
    def test_escape(self):
        story = copy.deepcopy(DEMO)
        story["scenes"][0]["line"] = "<script>alert(1)</script>"
        result = compile_html(story, [4]*4, False)
        self.assertIn("&lt;script&gt;", result)
        self.assertIn('data-duration="16.0"', result)
        self.assertNotIn("<script>alert(1)</script>", result)

if __name__ == "__main__":
    unittest.main()
