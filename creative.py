"""Generate and score concepts through the selected inference backend."""
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

from hardware import probe
import omniroute_client as gateway

MODES = {
    "dialogue": "A human and robot in an office. A specific misunderstanding escalates through dialogue.",
    "slapstick": "A human and robot on a rehearsal stage. A physical mistake gets worse through repeated action. Use fall, spin or dodge and include a silent beat.",
    "objects": "A toaster and a power plug are the characters in a kitchen. Tell a surprising story about their relationship with everyday technology.",
    "butterfly": (
        "Tell the complete life of one monarch butterfly for a general audience. Use a single calm "
        "narrator. A female lays an egg on milkweed. The egg hatches and the caterpillar eats "
        "milkweed and molts as it grows. It hangs from a silk pad and forms a green chrysalis. "
        "The adult emerges, expands its wings and waits for them to dry before flying. It drinks "
        "nectar, mates, and can lay eggs if female. The parent eventually dies, while its eggs "
        "continue the cycle. Adult lifespan varies with season. Avoid exact timelines and invented facts."
    ),
}
ACTIONS = ("talk", "jump", "shock", "think", "fall", "spin", "dodge")
MONARCH_STAGES = ("egg", "hatch", "larva", "chrysalis", "emerge", "adult", "lay", "death")
CRITERIA = ("originality", "hook", "setup", "escalation", "punchline", "visual_humor", "feasibility")
TEXT = {"type": "string"}


def fields(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def array(items, minimum, maximum):
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


def story_schema(target_seconds, style):
    if style == "butterfly":
        return fields(title={**TEXT, "minLength": 1, "maxLength": 90},
                      scenes=array(fields(speaker={"enum": ["human"]}, action={"enum": list(MONARCH_STAGES)},
                                          line={**TEXT, "minLength": 1, "maxLength": 100}),
                                   len(MONARCH_STAGES), len(MONARCH_STAGES)))
    minimum, maximum = (8, 9) if target_seconds and target_seconds >= 35 else (4, 6)
    return fields(title={**TEXT, "minLength": 1, "maxLength": 90},
                  scenes=array(fields(speaker={"enum": ["human", "robot"]},
                                      action={"enum": list(ACTIONS)},
                                      line={**TEXT, "maxLength": 100}), minimum, maximum))


def api(endpoint, payload=None, timeout=20, *, record_chunk=None):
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
            if record_chunk is None:
                return json.load(response)
            parts = []
            started = time.monotonic()
            for line in response:
                chunk = json.loads(line)
                record_chunk(chunk)
                if "error" in chunk:
                    raise RuntimeError(f"Ollama {endpoint} failed: {chunk['error']}")
                parts.append(chunk.get("response", ""))
                if chunk.get("done"):
                    return {**chunk, "response": "".join(parts)}
                if time.monotonic() - started > timeout:
                    raise TimeoutError(f"Ollama {endpoint} stream exceeded {timeout} seconds")
            raise RuntimeError(f"Ollama {endpoint} stream closed before completion")
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Ollama {endpoint} returned {error.code}: {error.read().decode()}") from error


def choose_model(preferred=None, context=4096, role="writer"):
    if gateway.backend() != "ollama":
        return gateway.route(role, preferred)
    from model_policy import model_ram_budget, pick
    installed = {item["name"]: item for item in api("tags")["models"] if item.get("size", 0) > 0}
    override = preferred or os.environ.get("STUDIO_" + role.upper() + "_MODEL")
    if role == "writer":
        override = override or os.environ.get("STUDIO_MODEL")
    return pick(installed, role, model_ram_budget(probe), context,
                lambda tag: api("show", {"model": tag}), override,
                Path(os.environ.get("STUDIO_MODEL_RANKING", "output/benchmarks/model-policy.json")))


def request_json(model, prompt, schema, context=4096, seed=None, max_tokens=1000, images=None,
                 *, record_response=None, record_chunk=None, sampling=None, timeout=480, json_mode=None):
    if gateway.backend() != "ollama":
        if record_chunk or record_response or sampling:
            raise ValueError("Local streaming/benchmark instrumentation requires the Ollama backend")
        return gateway.generate(model, prompt, schema, max_tokens=max_tokens, images=images,
                                seed=seed, timeout=timeout, json_mode=json_mode)
    require_gpu = os.environ.get("STUDIO_REQUIRE_GPU") == "1"
    options = {"num_ctx": context, "num_thread": 8 if require_gpu else 6, "num_predict": max_tokens}
    if not require_gpu:
        options["num_gpu"] = 0
    if seed is not None:
        options["seed"] = seed
    if sampling:
        options.update(sampling)
    settings = {"model": model, "prompt": prompt, "format": schema, "stream": record_chunk is not None,
                "keep_alive": "2m", "options": options}
    if images:
        settings["images"] = images
    if "thinking" in api("show", {"model": model}).get("capabilities", []):
        settings["think"] = False
    if record_chunk is None:
        response = api("generate", settings, timeout=timeout)
    else:
        response = api("generate", settings, timeout=timeout, record_chunk=record_chunk)
    if record_response:
        record_response(response)
    try:
        result = json.loads(response["response"])
    except json.JSONDecodeError as error:
        if response.get("done_reason") == "length":
            raise ValueError("Output token cap reached before completing structured JSON") from error
        raise
    metrics = {key: value for key, value in response.items()
               if key.endswith("_duration") or key.endswith("_count") or key == "done_reason"}
    if require_gpu:
        running = next((item for item in api("ps")["models"] if item.get("name") == model), {})
        if not running.get("size_vram"):
            raise RuntimeError(f"Ollama reported no GPU offload for {model}")
        metrics["gpu_bytes"] = running["size_vram"]
        metrics["model_bytes"] = running["size"]
    return result, metrics


def unload(model):
    if gateway.backend() != "ollama":
        return  # No local inference model was loaded.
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


def develop(model, style, output, validate, context=4096, session=None, target_seconds=None):
    previous = history(output)
    recent = [{"title": item["title"], "premise": item["premise"]} for item in previous[:12]]
    session = session or output / "creative" / (f"{time.time_ns()}-{style}")
    session.mkdir(parents=True, exist_ok=True)
    request_path = session / "request.json"
    configuration = {"model": model, "style": style, "context": context}
    if gateway.backend() != "ollama":
        configuration.update(backend=gateway.backend(), approved_patterns=gateway.check_policy())
    if target_seconds is not None:
        configuration["target_seconds"] = target_seconds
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
        if style == "butterfly":
            board = stage(
                "board",
                f"Write a {target_seconds or 45}-second natural history video. {MODES[style]} "
                f"Write exactly one visual scene in this exact order: {', '.join(MONARCH_STAGES)}. "
                "Use the action field to identify the stage and human for the narrator. "
                "Write one spoken sentence of 9–13 short words per scene. "
                "Use an engaging opening and a quiet, matter-of-fact ending. "
                "Say explicitly that the parent butterfly dies in the last scene.",
                story_schema(target_seconds, style))
            board.update(style=style)
            validate(board)
            write_json(session / "selected.json", board)
            return board, session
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
            long_story = target_seconds and target_seconds >= 35
            pacing = ("Write eight or nine beats of 8–12 spoken words each. Make every beat advance "
                      "the joke with a visible reaction, and use a deliberate pause before the payoff."
                      if long_story else "Write five short beats of 5–14 spoken words each. "
                      "An empty line marks a deliberate silent beat.")
            board = stage(
                f"board-{candidate['index']}",
                f"You are the storyboard, voice and animation director. {pacing} "
                f"The animated short is {target_seconds or '15–45'} seconds long. Brief: {MODES[style]} "
                f"Approved pitch: {json.dumps(pitch)}. "
                f"Use the schema's human and robot speaker IDs even for kitchen characters "
                f"(human=toaster, robot=power plug). Use concrete visual actions "
                f"from {', '.join(ACTIONS)}. Land the punchline on the last beat.",
                story_schema(target_seconds, style))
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
            if gateway.backend() != "ollama":
                metrics["local_model_loaded"] = False
        finally:
            write_json(metrics_path, {**configuration, **metrics})
