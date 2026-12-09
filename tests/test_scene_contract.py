import copy
import unittest
from scene_contract import compile_scene
from generated_art import validate_visual


def shape(kind, ident, parent="", values=None):
    return {"kind":kind,"id":ident,"parent":parent,"values":values or [],"path":"",
            "fill":"#ffeeaa","stroke":"#112233","stroke_width":2}


def example():
    return {"shapes":[shape("group","actor"),shape("circle","head","actor",[200,200,40]),
                      shape("rect","body","actor",[160,240,80,100,8]),
                      shape("line","floor","",[0,400,600,400])],
            "motions":[{"id":"actor","property":"x","start":0,"end":40,"style":"sway"}]}


class SceneContractTests(unittest.TestCase):
    def test_compiles_group_and_motion(self):
        v = compile_scene(example())
        self.assertIn('id="actor"',v["svg"])
        self.assertIn('id="model-0-actor"',validate_visual(v,"model-0-"))
    def test_compiles_compact_shapes_without_unused_fields(self):
        board = example()
        board["shapes"][0] = {"kind": "group", "id": "actor", "values": []}
        board["shapes"][1] = {"kind": "circle", "id": "head", "parent": "actor",
                              "values": [200, 200, 40], "fill": "#ffeeaa"}
        self.assertIn('r="40" fill="#ffeeaa" stroke="none"', compile_scene(board)["svg"])
    def test_rejects_bad_geometry(self):
        for key,value in (("fill","url(https://evil.invalid)"),("parent","missing"),("values",[0,0,float("nan")]),
                          ("id","floor"),("kind","script"),("values",[0,0,-1])):
            board = copy.deepcopy(example())
            board["shapes"][1][key] = value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                compile_scene(board)
    def test_rejects_unknown_motion(self):
        board=example()
        board["motions"][0]["id"]="absent"
        with self.assertRaises(ValueError):
            compile_scene(board)
