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
SHAPE["required"] = ["kind", "id", "values"]
TYPED = fields(shapes=array(SHAPE,4,50), motions=ART["properties"]["motions"])
GUIDANCE = (
    "Return JSON shapes and motions, not XML. Canvas is 600 x 850. "
    "Each shape needs kind, id and values. Use 8–18 shapes for a complete readable shot. "
    "IDs are unique. Set parent only for a child of an earlier group. "
    "Values by kind: rect [x,y,width,height,rx], circle [cx,cy,r], ellipse [cx,cy,rx,ry], "
    "line [x1,y1,x2,y2], polygon/polyline [x1,y1,x2,y2,...], path/group []. "
    "Set path only for path shapes (SVG path commands starting M). Use compound paths for detail. "
    "Set fill or stroke to #RRGGBB for visible paint. Omit unused paints or stroke_width. "
    "Use groups to move several shapes together. "
    "Draw at least four shapes; motion targets existing visible groups/shapes. "
    "Use x/y/rotate/scale/opacity and once/sway/pulse, with distinct start and end. "
    "Make the subject and environment specific and legible."
)


# Short wire property names keep two shots within one bounded Groq completion.
COMPACT_SHAPE = fields(kind=SHAPE["properties"]["kind"], id=TEXT,
                       p=TEXT, v=SHAPE["properties"]["values"], d=TEXT,
                       f=TEXT, s=TEXT, w=NUM)
COMPACT_SCENE = fields(shapes=array(COMPACT_SHAPE,4,9), motions=ART["properties"]["motions"])
COMPACT_GUIDANCE = (
    "Use 6–9 readable shapes per 600 x 850 shot. Each shape has kind, id, p, v, d, f, s, w. "
    "p is the ID of an earlier group or an empty string. v is the coordinate array. "
    "d is an SVG path starting M for kind path, otherwise empty. "
    "f and s are #RRGGBB fill and stroke or none. w is stroke width. "
    "v by kind: rect [x,y,width,height,rx], circle [cx,cy,r], ellipse [cx,cy,rx,ry], "
    "line [x1,y1,x2,y2], polygon/polyline [x1,y1,x2,y2,...], path/group []. "
    "Use unique short IDs. At least one real motion targets an existing visible shape or group. "
    "Motion property x/y/rotate/scale/opacity and style once/sway/pulse, with distinct start and end. "
    "Draw the literal action and keep the subject recognizable."
)


def compile_compact_scene(data):
    shapes = [{"kind":shape["kind"], "id":shape["id"], "parent":shape["p"],
                "values":shape["v"], "path":shape["d"], "fill":shape["f"],
                "stroke":shape["s"], "stroke_width":shape["w"]} for shape in data["shapes"]]
    return compile_scene({"shapes":shapes,"motions":data["motions"]}, group_shape_parents=True)


def bounded(value, lo=-1700, hi=1700):
    return type(value) in (int,float) and math.isfinite(value) and lo <= value <= hi


def compile_scene(data, *, group_shape_parents=False):
    try:
        if not isinstance(data, dict) or set(data) != {"shapes","motions"}:
            raise ValueError("Expected shapes and motions")
        shapes = data["shapes"]
        if not isinstance(shapes, list) or not 4 <= len(shapes) <= 50:
            raise ValueError("Expected 4–50 shapes")
        # A compact shape can carry its children in a generated SVG group.
        # Keep the original ID on the group so motions move the whole assembly.
        referenced_parents = {shape["parent"] for shape in shapes} if group_shape_parents else set()
        root = ET.Element("svg", {"viewBox":"0 0 600 850"})
        parents = {"":root}
        ids = set()
        for shape in shapes:
            if (not isinstance(shape, dict) or set(SHAPE["required"]) - shape.keys()
                    or shape.keys() - SHAPE["properties"].keys()):
                raise ValueError("Invalid shape fields")
            kind, ident, parent = shape["kind"], shape["id"], shape.get("parent", "")
            values = shape["values"]
            fill, stroke = shape.get("fill", "none"), shape.get("stroke", "none")
            stroke_width = shape.get("stroke_width", 1)
            path = shape.get("path", "")
            if kind not in KINDS or not IDENTIFIER.fullmatch(ident) or ident in ids or parent not in parents:
                raise ValueError("Unknown kind, duplicate ID or parent must be an earlier group")
            if (not PALETTE.fullmatch(fill) or not PALETTE.fullmatch(stroke)
                    or not bounded(stroke_width,0,40)):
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
                if not isinstance(path,str) or len(path)>1000 or not PATH.fullmatch(path):
                    raise ValueError("Invalid path")
                attrs["d"] = path
            elif path != "":
                raise ValueError("Only paths may contain path commands")
            if kind != "group":
                attrs.update(fill=fill,stroke=stroke,**{"stroke-width":str(stroke_width)})
            container = parents[parent]
            if kind != "group" and ident in referenced_parents:
                container = ET.SubElement(container, "g", {"id": attrs.pop("id")})
                parents[ident] = container
            node = ET.SubElement(container, "g" if kind=="group" else kind, attrs)
            ids.add(ident)
            if kind == "group":
                parents[ident] = node
        visual = {"svg":ET.tostring(root, encoding="unicode"), "motions":data["motions"]}
        validate_visual(visual)
        return visual
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed scene geometry: {error}") from error
