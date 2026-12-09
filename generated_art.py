"""Constrained vector composition runtime for local-model-authored scenes."""
import html
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from director import EFFECTS, SPEAKERS, TONES

TEMPLATE = Path(__file__).parent / "templates/episode.html"
HEX = re.compile(r"#[a-fA-F0-9]{6}")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,40}")
PAINT = re.compile(r"(none|transparent|currentColor|#[a-fA-F0-9]{3,8}|[a-zA-Z]{3,20}|url\(#[A-Za-z][A-Za-z0-9_-]{0,40}\))")
GEOMETRY = re.compile(r"[a-zA-Z0-9.+%, ()\-\s]*")
ATTRIBUTES = {
    "viewBox", "id", "d", "points", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy",
    "rx", "ry", "r", "fx", "fy", "width", "height", "transform", "gradientUnits",
    "gradientTransform", "offset", "stop-opacity", "opacity", "fill-opacity", "stroke-opacity",
    "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "fill-rule",
    "clip-rule", "preserveAspectRatio",
}
PAINT_ATTRIBUTES = {"fill", "stroke", "stop-color"}
ELEMENTS = {"svg", "g", "path", "circle", "ellipse", "rect", "polyline", "polygon",
            "line", "defs", "linearGradient", "radialGradient", "stop"}
MOTION = {"x": ("x", -550, 550), "y": ("y", -700, 700), "rotate": ("rotation", -720, 720),
          "scale": ("scale", 0.15, 3), "opacity": ("opacity", 0, 1)}


def number(value, lower, upper):
    return type(value) in (float, int) and math.isfinite(value) and lower <= value <= upper


def text(value, limit):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and len(value) <= limit


def _validate_direction(plan, duration):
    if not text(plan["title"], 90) or not text(plan["premise"], 800):
        raise ValueError("title or premise length")
    if plan["voice_size"] not in ("82M", "0.6B", "1.7B") or plan["speaker"] not in SPEAKERS or not text(plan["delivery"], 240):
        raise ValueError("voice settings")
    engine = plan.get("speech_engine", "kokoro" if plan["voice_size"] == "82M" else "qwen3")
    if engine not in ("kokoro", "qwen3") or (engine == "kokoro") != (plan["voice_size"] == "82M"):
        raise ValueError("inconsistent speech engine and model size")
    if any(not HEX.fullmatch(plan[name]) for name in ("background", "text_color", "accent", "caption_background")):
        raise ValueError("palette must use six-digit hex colors")
    music = plan["music"]
    if (music["tone"] not in TONES or not number(music["bpm"], 45, 160)
            or not number(music["gain"], 0, .12)
            or not 3 <= len(music["notes"]) <= 8 or any(not number(note, 36, 84) for note in music["notes"])):
        raise ValueError("invalid music settings")
    scenes = plan["scenes"]
    if not 3 <= len(scenes) <= 10:
        raise ValueError("expected three to ten scenes")
    if any(type(s["seconds"]) is not int or not 3 <= s["seconds"] <= 15 for s in scenes):
        raise ValueError("scene timing outside 3–15 seconds")
    actual_duration = sum(s["seconds"] for s in scenes)
    if actual_duration != duration:
        raise ValueError(f"scene durations sum to {actual_duration}; must be {duration}")
    for s in scenes:
        if (not text(s["label"], 44) or not isinstance(s["line"], str) or len(s["line"]) > 100
                or len(s["line"].split()) > 2 * s["seconds"] or not text(s["art_direction"], 380)
                or s["effect"] not in EFFECTS):
            raise ValueError("scene label, narration budget, art direction or sound effect is invalid")
        if s.get("voice", plan["speaker"]) not in SPEAKERS or not text(s.get("delivery", plan["delivery"]), 240):
            raise ValueError("scene voice settings")
    if not any(s["line"].strip() for s in scenes):
        raise ValueError("expected some narration")


def _validate_visual(visual, prefix=""):
    raw = visual["svg"].strip()
    if not raw or len(raw) > 16000 or "<!" in raw or "<?" in raw:
        raise ValueError("SVG must be a bounded document without a declaration")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as error:
        raise ValueError(f"SVG must use valid XML: {error}") from error
    elements = list(root.iter())
    if not 5 <= len(elements) <= 190:
        raise ValueError("expected five to 190 SVG elements")
    ids = set()
    paint_refs = []
    for element in elements:
        name = element.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if name not in ELEMENTS or (name == "svg" and element is not root):
            raise ValueError(f"unsupported SVG element {name}")
        element.tag = name
        if (element.text or "").strip() or (element.tail or "").strip():
            raise ValueError("SVG lettering belongs in the scene label")
        for key, value in element.attrib.copy().items():
            if key == "id":
                if not ID.fullmatch(value) or value in ids:
                    raise ValueError(f"invalid or duplicate SVG ID {value}")
                ids.add(value)
                element.set(key, prefix + value)
            elif key in PAINT_ATTRIBUTES and PAINT.fullmatch(value):
                if value.startswith("url("):
                    paint_refs.append(value[5:-1])
                    element.set(key, f"url(#{prefix}{value[5:-1]})")
            elif key not in ATTRIBUTES or not GEOMETRY.fullmatch(value):
                raise ValueError(f"unsupported SVG attribute or value {key}")
    if root.tag != "svg" or root.get("viewBox", "").replace(",", " ").split() != ["0", "0", "600", "850"]:
        raise ValueError("SVG must use a 0 0 600 850 viewBox")
    if not set(paint_refs) <= ids:
        raise ValueError("SVG paint reference has no local definition")
    motions = visual["motions"]
    if not 1 <= len(motions) <= 5:
        raise ValueError("expected one to five model-authored movements")
    for motion in motions:
        prop = motion["property"]
        if motion["id"] not in ids or prop not in MOTION or motion["style"] not in ("once", "sway", "pulse"):
            raise ValueError("motion target or motion type is invalid")
        _, lower, upper = MOTION[prop]
        if (not number(motion["start"], lower, upper) or not number(motion["end"], lower, upper)
                or motion["start"] == motion["end"]):
            raise ValueError("motion endpoints are outside their range or produce no movement")
    root.set("class", "model-art")
    root.set("xmlns", "http://www.w3.org/2000/svg")
    return ET.tostring(root, encoding="unicode")


def composition(story, timings, audio_lengths, mixed_audio):
    direction = story["direction"]
    sections, commands, tracks = [], [], []
    elapsed = 0.0
    for i, (scene, duration, length) in enumerate(zip(story["scenes"], timings, audio_lengths)):
        prefix = f"model-{i}-"
        svg = validate_visual(scene["visual"], prefix)
        caption = f'<div class="caption">{html.escape(scene["line"])}</div>' if scene["line"] else ""
        sections.append(f'<section class="scene" id="s{i}"><h2>{html.escape(scene["label"])}</h2>'
                        f'{svg}{caption}</section>')
        commands.extend((f'tl.set("#s{i}", {{visibility:"visible"}}, {elapsed});',
                         f'tl.set("#s{i}", {{visibility:"hidden"}}, {elapsed + duration});'))
        for motion in scene["visual"]["motions"]:
            prop = MOTION[motion["property"]][0]
            cycles = {"once": 1, "sway": 2, "pulse": 4}[motion["style"]]
            source = {prop: motion["start"], "transformOrigin": "50% 50%"}
            end = {prop: motion["end"], "duration": duration / cycles, "repeat": cycles - 1,
                   "yoyo": cycles > 1, "ease": "sine.inOut"}
            commands.append(f'tl.fromTo("#{prefix}{motion["id"]}", {json.dumps(source)}, {json.dumps(end)}, {elapsed});')
        if length and not mixed_audio:
            tracks.append(f'<audio id="a{i}" class="clip" src="voice{i}.wav" data-start="{elapsed + .22}" '
                          f'data-duration="{length}" data-track-index="1"></audio>')
        elapsed += duration
    elapsed = round(elapsed, 6)
    if mixed_audio:
        tracks.append(f'<audio id="soundtrack" class="clip" src="mix.wav" data-start="0" '
                      f'data-duration="{elapsed}" data-track-index="1"></audio>')
    template = TEMPLATE.read_text().replace("</style>", f'''
body{{background:{direction["background"]};color:{direction["text_color"]}}}
.scene h2{{position:absolute;top:6%;left:8%;width:84%;font-size:58px;margin:0;line-height:1.04}}
.model-art{{position:absolute;inset:15% 0 auto;width:100%;height:62%}}
.caption{{top:80%;background:{direction["caption_background"]};color:{direction["text_color"]};font-size:55px}}
</style>''')
    replacements = {"TITLE": html.escape(story["title"]), "DURATION": str(elapsed),
                    "SCENES": "".join(sections), "AUDIO": "".join(tracks),
                    "TIMELINE": "\n".join(commands), "ACCENT": direction["accent"]}
    return re.sub(r"%%([A-Z]+)%%", lambda item: replacements[item[1]], template)


def validate_direction(plan, duration):
    try:
        _validate_direction(plan, duration)
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed direction: {error}") from error


def validate_visual(visual, prefix=""):
    try:
        return _validate_visual(visual, prefix)
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed visual: {error}") from error
