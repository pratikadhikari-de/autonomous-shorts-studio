import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from director import make_plan, technical_failures, review

PLAN = {"title":"Test","premise":"A test","voice_size":"0.6B","speaker":"Ryan","delivery":"Calm",
        "background":"#112233","text_color":"#ffffff","accent":"#ffaa00","caption_background":"#112233",
        "music":{"tone":"none","bpm":80,"notes":[60,64,67],"gain":0},
        "scenes":[{"label":str(i),"line":"A test.","seconds":5,"art_direction":"Circle moves.","effect":"none"} for i in range(3)]}
ART = {"svg":'<svg viewBox="0 0 600 850"><g id="a"><circle r="50"/><rect width="20" height="20"/><line x1="0" x2="20"/></g></svg>',
       "motions":[{"id":"a","property":"x","start":0,"end":10,"style":"once"}]}
TAGS = {"models": [{"name": "writer", "digest": "writer-digest"},
                   {"name": "artist", "digest": "artist-digest"}]}

class DirectorTests(unittest.TestCase):
    def test_quality_gate_fail_closed(self):
        report = {"media":{"decoded":True},"asr":{"status":"PARTIAL"},"readability":{"status":"PASS"},"sync":{"status":"PASS"}}
        self.assertEqual(technical_failures(report), ["asr must PASS"])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/"verification.json").write_text(json.dumps(report))
            (p/"story.json").write_text("{}")
            with patch("director.request_json") as llm:
                self.assertFalse(review("unused","topic",p)["ready"])
                llm.assert_not_called()
        report["asr"]["status"] = "PASS"
        self.assertEqual(technical_failures(report), [])

    def test_resume_and_model_unload(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict("os.environ", {"STUDIO_INFERENCE_BACKEND": "ollama", "STUDIO_SCENE_CONTRACT": "svg"}),
              patch("director.voice_size", return_value="1.7B"),
              patch("director.api", return_value=TAGS),
              patch("director.unload") as unload):
            p = Path(tmp)
            with patch("director.request_json", side_effect=[(dict(PLAN),{}),(ART,{}),({},{}),({},{}),({},{})]):
                with self.assertRaises(RuntimeError):
                    make_plan("writer","topic",15,p,scene_model="artist")
            self.assertTrue((p/"scene-01-accepted.json").exists())
            with patch("director.request_json", side_effect=[(ART,{}),(ART,{})]) as llm:
                board = make_plan("writer","topic",15,p,scene_model="artist")
                self.assertEqual(llm.call_count,2)
                self.assertEqual(json.loads(board.read_text())["direction"]["voice_size"],"1.7B")
            self.assertIn("artist",[call.args[0] for call in unload.call_args_list])
            with self.assertRaises(ValueError):
                make_plan("writer","other topic",15,p,scene_model="artist")
