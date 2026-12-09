"""Bounded typed geometry compiled to the existing, independently validated SVG contract."""
import math
import re
from xml.etree import ElementTree as ET
from creative import array, fields, TEXT
from director import ART
from generated_art import validate_visual

KINDS = {"group": (), "rect": ("x", "y", "width", "height", "rx"),
         "circle": ("cx", "cy", "r"), "ellipse": ("cx", "cy", "rx", "ry"),
         "line": ("x1", "y1", "x2", "y2"), "polygon": None, "polyline": None, "path": ()}
NUM = {"type":"number"}
PALETTE = re.compile(r"(none|#[0-9A-Fa-f]{6})")
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,40}")
PATH = re.compile(r"[Mm][MmLlHhVvCcSsQqTtAaZz0-9eE+.,\-\s]*")
SHAPE = fields(kind={"enum":list(KINDS)}, id=TEXT, parent=TEXT, values=array(NUM,0,40),
               path=TEXT, fill=TEXT, stroke=TEXT, stroke_width=NUM)
TYPED = fields(shapes=array(SHAPE,4,50), motions=ART["properties"]["motions"])
GUIDANCE = (
    "Return JSON shapes and motions, not XML. Canvas is 600 x 850. "
    "Each shape has kind,id,parent,values,path,fill,stroke,stroke_width. "
    "IDs are unique; parent is empty for root or an earlier group ID. "
    "Values by kind: rect [x,y,width,height,rx], circle [cx,cy,r], ellipse [cx,cy,rx,ry], "
    "line [x1,y1,x2,y2], polygon/polyline [x1,y1,x2,y2,...], path/group []. "
    "Only path uses the path field (SVG path commands starting M); otherwise empty. "
    "Fill/stroke are #RRGGBB or none. Use groups to move several shapes together. "
    "Draw at least four shapes; motion targets existing visible groups/shapes. "
    "Use x/y/rotate/scale/opacity and once/sway/pulse, with distinct start and end. "
    "Make the subject and environment specific and legible."
)


def bounded(value, lo=-1700, hi=1700):
    return type(value) in (int,float) and math.isfinite(value) and lo <= value <= hi


def compile_scene(data):
    try:
        if not isinstance(data, dict) or set(data) != {"shapes","motions"}:
            raise ValueError("Expected shapes and motions")
        shapes = data["shapes"]
        if not isinstance(shapes, list) or not 4 <= len(shapes) <= 50:
            raise ValueError("Expected 4–50 shapes")
        root = ET.Element("svg", {"viewBox":"0 0 600 850"})
        parents = {"":root}
        ids = set()
        for shape in shapes:
            if not isinstance(shape, dict) or set(shape) != set(SHAPE["properties"]):
                raise ValueError("Invalid shape fields")
            kind, ident, parent = shape["kind"], shape["id"], shape["parent"]
            values = shape["values"]
            if kind not in KINDS or not IDENTIFIER.fullmatch(ident) or ident in ids or parent not in parents:
                raise ValueError("Unknown kind, duplicate ID or parent must be an earlier group")
            if (not PALETTE.fullmatch(shape["fill"]) or not PALETTE.fullmatch(shape["stroke"])
                    or not bounded(shape["stroke_width"],0,40)):
                raise ValueError("Invalid paint")
            if not isinstance(values,list) or not all(bounded(x) for x in values):
                raise ValueError("Invalid numeric geometry")
            attrs = {"id":ident}
            keys = KINDS[kind]
            if keys is None:
                if not 4 <= len(values) <= 40 or len(values)%2 or (kind=="polygon" and len(values)<6):
                    raise ValueError("Invalid point list")
                attrs["points"] = " ".join(str(x) for x in values)
            else:
                if len(values) != len(keys):
                    raise ValueError("Wrong number of coordinates")
                for key, value in zip(keys, values):
                    if key in ("width","height","r","rx","ry") and value < 0:
                        raise ValueError("Negative dimensions")
                    attrs[key] = str(value)
            if kind == "path":
                if not isinstance(shape["path"],str) or len(shape["path"])>1000 or not PATH.fullmatch(shape["path"]):
                    raise ValueError("Invalid path")
                attrs["d"] = shape["path"]
            elif shape["path"] != "":
                raise ValueError("Only paths may contain path commands")
            if kind != "group":
                attrs.update(fill=shape["fill"],stroke=shape["stroke"],**{"stroke-width":str(shape["stroke_width"])})
            node = ET.SubElement(parents[parent], "g" if kind=="group" else kind, attrs)
            ids.add(ident)
            if kind == "group":
                parents[ident] = node
        visual = {"svg":ET.tostring(root, encoding="unicode"), "motions":data["motions"]}
        validate_visual(visual)
        return visual
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed scene geometry: {error}") from error
