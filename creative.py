"""Generate and score concepts using the local Ollama server."""
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

from hardware import probe

MODES = {
    "dialogue": "A human and robot in an office. A specific misunderstanding escalates through dialogue.",
    "slapstick": "A human and robot on a rehearsal stage. A physical mistake gets worse through repeated action. Use fall, spin or dodge and include a silent beat.",
    "objects": "A toaster and a power plug are the characters in a kitchen. Tell a surprising story about their relationship with everyday technology.",
}
ACTIONS = ("talk", "jump", "shock", "think", "fall", "spin", "dodge")
CRITERIA = ("originality", "hook", "setup", "escalation", "punchline", "visual_humor", "feasibility")
TEXT = {"type": "string"}


def fields(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def array(items, minimum, maximum):
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


STORY_SCHEMA = fields(title={**TEXT, "minLength": 1, "maxLength": 90},
                      scenes=array(fields(speaker={"enum": ["human", "robot"]},
                                          action={"enum": list(ACTIONS)},
                                          line={**TEXT, "maxLength": 100}), 4, 6))


def api(endpoint, payload=None, timeout=20):
    base = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    if "://" not in base:
        base = "http://" + base
    request = urllib.request.Request(
        base + "/api/" + endpoint,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Ollama {endpoint} returned {error.code}: {error.read().decode()}") from error


def choose_model(preferred=None, context=4096):
    available = probe()["ram_available_gib"]
    installed = {item["name"]: item for item in api("tags")["models"] if item.get("size", 0) > 0}
    requested = preferred or os.environ.get("STUDIO_MODEL") or "qwen3:8b"
    if requested not in installed:
        raise RuntimeError(f"{requested} is not installed. Available local tags: {', '.join(installed)}")
    gib = installed[requested]["size"] / 1024**3
    minimum = max(6, 4 + gib * 1.15 + context / 4096)
    if available < minimum:
        raise RuntimeError(f"{requested} needs {minimum:.1f} GiB available for this CPU profile; "
                           f"{available:.1f} GiB available. Specify another installed model explicitly.")
    return requested


def request_json(model, prompt, schema, context=4096, seed=None):
    options = {"num_ctx": context, "num_gpu": 0, "num_thread": 6, "num_predict": 1000}
    if seed is not None:
        options["seed"] = seed
    settings = {"model": model, "prompt": prompt, "format": schema, "stream": False,
                "keep_alive": "2m", "options": options}
    if "thinking" in api("show", {"model": model}).get("capabilities", []):
        settings["think"] = False
    response = api("generate", settings, timeout=480)
    result = json.loads(response["response"])
    metrics = {key: value for key, value in response.items()
               if key.endswith("_duration") or key.endswith("_count") or key == "done_reason"}
    return result, metrics


def unload(model):
    api("generate", {"model": model, "keep_alive": 0, "stream": False}, timeout=60)
    for _ in range(30):
        running = api("ps")["models"]
        if not any(model in (item["model"], item["name"]) for item in running):
            return
        time.sleep(1)
    raise RuntimeError(f"Ollama still lists {model} as loaded")


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


def history(output):
    previous = []
    seen = set()
    paths = [*output.glob("*/story.json"), *output.glob("creative/*/selected.json")]
    for path in sorted(paths, key=lambda file: file.stat().st_mtime, reverse=True):
        try:
            story = json.loads(path.read_text())
            fingerprint = tuple(tokens(story["title"]))
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            previous.append({"title": story["title"], "premise": story.get("premise", ""),
                             "dialogue": " ".join(scene["line"] for scene in story["scenes"])})
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return previous


def repeated(story, previous):
    title = tokens(story["title"])
    text = tokens(" ".join(scene["line"] for scene in story["scenes"]))
    for old in previous:
        other = tokens(old["dialogue"])
        source, target = set(text), set(other)
        if title == tokens(old["title"]) or text == other:
            return True
        if source and len(source & target) / len(source | target) >= 0.72:
            return True
    return False


def write_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def develop(model, style, output, validate, context=4096, session=None):
    previous = history(output)
    recent = [{"title": item["title"], "premise": item["premise"]} for item in previous[:12]]
    session = session or output / "creative" / (f"{time.time_ns()}-{style}")
    session.mkdir(parents=True, exist_ok=True)
    request_path = session / "request.json"
    configuration = {"model": model, "style": style, "context": context}
    if request_path.is_file() and json.loads(request_path.read_text()) != configuration:
        raise ValueError("The creative checkpoint uses a different model, style or context")
    write_json(request_path, configuration)
    if (session / "selected.json").is_file() and (session / "inference.json").is_file():
        return validate(json.loads((session / "selected.json").read_text())), session
    metrics_path = session / "inference.json"
    metrics = json.loads(metrics_path.read_text()) if metrics_path.is_file() else {}
    metrics.pop("unloaded", None)
    def stage(name, prompt, schema):
        checkpoint = session / f"{name}.json"
        if checkpoint.is_file():
            return json.loads(checkpoint.read_text())
        data, metrics[name] = request_json(model, prompt, schema, context)
        write_json(checkpoint, data)
        write_json(metrics_path, {**configuration, **metrics})
        return data

    try:
        concepts = stage(
            "concepts",
            f"You are a comedy writer and creative director. Pitch three very different original short "
            f"comedies for this brief: {MODES[style]} Write each pitch in two short sentences. "
            f"Each needs a crisp setup, visible escalation "
            f"and a surprising final reversal. Avoid these earlier premises: {json.dumps(recent)}",
            array(fields(title={**TEXT, "maxLength": 90}, premise={**TEXT, "maxLength": 360}), 3, 3))
        review = stage(
            "review",
            f"You are the quality reviewer. Score each pitch from 1–10 on each dimension and "
            f"flag a duplicate if its setup and payoff are paraphrases of an earlier premise. "
            f"Reason in one sentence. Use indices 0, 1, 2 once each. Keep feasibility tied to these "
            f"available motions: {', '.join(ACTIONS)}. Brief: {MODES[style]} "
            f"History: {json.dumps(recent)} Pitches: {json.dumps(concepts)}",
            array(fields(index={"type": "integer", "minimum": 0, "maximum": 2},
                         reason=TEXT, duplicate={"type": "boolean"},
                         **{key: {"type": "integer", "minimum": 1, "maximum": 10}
                                        for key in CRITERIA}), 3, 3))
        if sorted(candidate["index"] for candidate in review) != list(range(len(concepts))):
            raise ValueError("The concept review must score each pitch once")
        for candidate in sorted(review, key=lambda score: sum(score[key] for key in CRITERIA), reverse=True):
            if candidate.get("duplicate", False):
                continue
            pitch = concepts[candidate["index"]]
            board = stage(
                f"board-{candidate['index']}",
                f"You are the storyboard, voice and animation director. Write five short beats "
                f"for a 15–45 second English animated short. Brief: {MODES[style]} "
                f"Approved pitch: {json.dumps(pitch)}. "
                f"Use the schema's human and robot speaker IDs even for kitchen characters "
                f"(human=toaster, robot=power plug). Use concrete visual actions "
                f"from {', '.join(ACTIONS)}. Write conversational lines of 5–14 words, "
                f"or an empty line for a deliberate silent beat. Land the punchline on the last beat.",
                STORY_SCHEMA)
            board.update(style=style, premise=pitch["premise"])
            write_json(session / f"board-{candidate['index']}.json", board)
            try:
                board = validate(board)
            except ValueError as error:
                write_json(session / f"rejected-{candidate['index']}.json", {"reason": str(error)})
                continue
            if not repeated(board, previous):
                write_json(session / "selected.json", board)
                return board, session
        raise RuntimeError("No valid, original storyboard survived review")
    finally:
        try:
            unload(model)
            metrics["unloaded"] = True
        finally:
            write_json(metrics_path, {**configuration, **metrics})
