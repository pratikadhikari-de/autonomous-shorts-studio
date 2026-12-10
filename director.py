"""Local director. The model creates and reviews a topic-independent production brief."""
import argparse
import base64
import json
from pathlib import Path
import time
import os

from creative import (CRITERIA, TEXT, api, array, choose_model, fields, history, repeated,
                      request_json, unload, write_json)
from hardware import ROOT
import omniroute_client as gateway

SPEAKERS = ("Ryan", "Aiden", "Vivian", "Serena")
EFFECTS = ("none", "click", "creak", "pop", "whoosh", "thump")
TONES = ("none", "sine", "soft", "chime")
NUMBER = {"type": "number"}
COLOR = {**TEXT, "pattern": "^#[0-9a-fA-F]{6}$"}
PLAN = fields(
    title=TEXT, premise=TEXT, voice_size={"enum": ["82M", "0.6B", "1.7B"]},
    speaker={"enum": list(SPEAKERS)}, delivery=TEXT,
    background=COLOR, text_color=COLOR, accent=COLOR, caption_background=COLOR,
    music=fields(tone={"enum": list(TONES)}, bpm={"type": "integer"},
                 notes=array({"type": "integer"}, 3, 8), gain=NUMBER),
    scenes=array(fields(label=TEXT, line=TEXT, seconds={"type": "integer"},
                        voice={"enum": list(SPEAKERS)}, delivery=TEXT,
                        art_direction=TEXT, effect={"enum": list(EFFECTS)}), 3, 10))
ART = fields(svg=TEXT, motions=array(fields(id=TEXT, property={"enum": ["x", "y", "rotate", "scale", "opacity"]},
                                           start=NUMBER, end=NUMBER,
                                           style={"enum": ["once", "sway", "pulse"]}), 1, 5))
REVIEW = fields(ready={"type": "boolean"}, reason=TEXT, changes=array(TEXT, 0, 5))
PITCHES = array(fields(title=TEXT, premise=TEXT), 3, 3)
PITCH_REVIEW = array(fields(index={"type": "integer", "minimum": 0, "maximum": 2},
                            reason=TEXT, duplicate={"type": "boolean"},
                            **{key: {"type": "integer", "minimum": 1, "maximum": 10}
                               for key in CRITERIA}), 3, 3)


def fit_scene_times(plan, duration):
    scenes = plan["scenes"]
    weights = [max(0, scene["seconds"] - 3) for scene in scenes]
    if not any(weights):
        weights = [1] * len(scenes)
    remaining = duration - 3 * len(scenes)
    if remaining < 0:
        raise ValueError("too many scenes for the requested duration")
    shares = [divmod(remaining * weight, sum(weights)) for weight in weights]
    credits = remaining - sum(whole for whole, _ in shares)
    extra = set(sorted(range(len(scenes)), key=lambda index: -shares[index][1])[:credits])
    return {**plan, "scenes": [{**scene, "seconds": 3 + shares[index][0] + (index in extra)}
                              for index, scene in enumerate(scenes)]}


def voice_size():
    if gateway.backend() != "ollama":
        engine = os.environ.get("STUDIO_LOCAL_VOICE", "kokoro")
        if engine == "kokoro":
            return "82M"
        requested = os.environ.get("STUDIO_QWEN_SIZE", "1.7B")
        if engine != "qwen3" or requested not in ("0.6B", "1.7B"):
            raise ValueError("Choose kokoro or an explicit Qwen speech size in API mode")
        return requested  # The isolated speech worker checks actual GPU fit.
    from hardware import probe
    hw = probe()
    free = max((gpu["free_gib"] for gpu in hw["gpus"]), default=0)
    requested = os.environ.get("STUDIO_QWEN_SIZE", "auto")
    candidates = ("1.7B", "0.6B") if requested == "auto" else (requested,)
    for size in candidates:
        if size in ("1.7B", "0.6B") and free >= {"1.7B": 6, "0.6B": 3.5}[size]:
            return size
    raise RuntimeError("No requested Qwen speech profile fits the GPU")


def make_plan(model, topic, duration, directory, feedback=None, scene_model=None, comedy=False):
    from generated_art import validate_direction, validate_visual
    directory.mkdir(parents=True, exist_ok=True)
    scene_model = scene_model or model
    size = voice_size()
    visual_contract = os.environ.get("STUDIO_SCENE_CONTRACT", "svg")
    if visual_contract not in ("svg", "typed"):
        raise ValueError("Unknown scene contract")
    configuration = {"model": model, "scene_model": scene_model, "topic": topic,
                     "duration": duration, "feedback": feedback, "voice_size": size,
                     "contract": 4, "visual_contract": visual_contract, "comedy": comedy}
    if gateway.backend() != "ollama":
        configuration.update(backend=gateway.backend(), contract=5, approved_patterns=gateway.check_policy(),
                             speech_engine=os.environ.get("STUDIO_LOCAL_VOICE", "kokoro"),
                             json_mode=os.environ.get("STUDIO_OMNIROUTE_JSON_MODE", "prompt"))
    else:
        installed = {item["name"]: item["digest"] for item in api("tags")["models"]}
        configuration["digests"] = {tag: installed[tag] for tag in {model, scene_model}}
    if gateway.backend() == "hub-pilot":
        configuration["max_output"] = gateway.hub_output_cap()
    request = directory / "request.json"
    if request.exists() and json.loads(request.read_text()) != configuration:
        raise ValueError("Checkpoint configuration differs; use a new directory")
    write_json(request, configuration)
    evidence_path = directory / "inference.json"
    evidence = json.loads(evidence_path.read_text()) if evidence_path.exists() else {"calls": {}}
    evidence.update(configuration)
    evidence["unloaded"] = False
    active = None
    pilot = gateway.backend() == "hub-pilot"
    request_limit = None
    if pilot and "STUDIO_HUB_MAX_REQUESTS" in os.environ:
        request_limit = int(os.environ["STUDIO_HUB_MAX_REQUESTS"])
        if request_limit < 2:
            raise ValueError("Hub request budget must include a final review")

    def call(tag, prompt, schema, key, max_tokens, context=4096, *, json_mode=None):
        nonlocal active
        if active and active != tag:
            unload(active)
            active = None
        active = tag
        if gateway.backend() == "hub-pilot":
            max_tokens = min(max_tokens, gateway.hub_output_cap())
        elif gateway.backend() != "ollama":
            max_tokens = 6000 if tag == gateway.ROUTES["scene"] else max(3000, max_tokens)
        if pilot:
            if request_limit is not None and len(evidence["calls"]) >= request_limit - 1:
                raise gateway.GatewayUnavailable("Episode request budget reserves the last call for vision")
            if key in evidence["calls"]:
                key = f"{key}_{time.time_ns()}"
            evidence["calls"][key] = {"status": "started", "requested_route": tag,
                                      "max_output": max_tokens}
            if json_mode:
                evidence["calls"][key]["response_format"] = json_mode
            write_json(evidence_path, evidence)
        try:
            options = {"json_mode":json_mode} if json_mode else {}
            value, metrics = request_json(tag, prompt, schema, context=context, max_tokens=max_tokens, **options)
        except gateway.GatewayUnavailable as exc:
            if pilot:
                evidence["calls"][key].update(getattr(exc, "metrics", {}), status="blocked",
                                              error=str(exc))
                write_json(evidence_path, evidence)
            raise
        if pilot:
            evidence["calls"][key].update(metrics, status="schema_valid")
        else:
            evidence["calls"][key] = metrics
        write_json(evidence_path, evidence)
        return value

    def cached_call(name, prompt, schema):
        path = directory / f"{name}.json"
        if path.is_file():
            return json.loads(path.read_text())
        value = call(model, prompt, schema, name, 1100)
        write_json(path, value)
        return value

    guidance = f"Fix these issues from the previous local review: {json.dumps(feedback)}." if feedback else ""
    try:
        pitch = ""
        previous = history(ROOT / "output") if comedy else []
        if comedy:
            recent = [{key: story[key] for key in ("title", "premise")} for story in previous[:12]]
            pitches = cached_call(
                "concepts",
                f"Pitch three different original {duration}-second visual comedies for {topic!r}. "
                f"Each needs a hook, setup, escalation and payoff. Avoid these earlier ideas: {json.dumps(recent)}. "
                f"{guidance}", PITCHES)
            scores = cached_call(
                "concept-reviews",
                f"Score each numbered pitch from 1 to 10 on all criteria. Flag paraphrased setups and payoffs "
                f"as duplicates. Earlier ideas: {json.dumps(recent)}. Candidates: {json.dumps(pitches)}.",
                PITCH_REVIEW)
            if sorted(score["index"] for score in scores) != [0, 1, 2] or len(pitches) != 3:
                raise ValueError("Concept review must score each of three pitches once")
            qualified = [score for score in scores if score["duplicate"] is False]
            if not qualified:
                raise ValueError("Every locally pitched concept duplicated an earlier idea")
            choice = max(qualified, key=lambda score: sum(score[key] for key in CRITERIA))["index"]
            pitch = f"Develop this local director's selected pitch: {json.dumps(pitches[choice])}."
            write_json(directory / "selected-concept.json", pitches[choice])
        accepted = directory / "plan-accepted.json"
        if accepted.is_file():
            plan = json.loads(accepted.read_text())
            validate_direction(plan, duration)
        else:
            retry_reason = ""
            scene_limit = min(10, duration // 3)
            if request_limit is not None:
                scene_limit = min(scene_limit, request_limit - len(evidence["calls"]) - 2)
                if scene_limit < 3:
                    raise gateway.GatewayUnavailable("Episode budget cannot cover the storyboard, three scenes and vision")
            strict_storyboard = pilot and model in {"groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"}
            plan_schema = PLAN
            if strict_storyboard:
                properties = PLAN["properties"]
                plan_schema = {**PLAN, "properties":{**properties,
                    "scenes":{**properties["scenes"], "maxItems":scene_limit}}}
            for attempt in range(1, 4):
                prompt = (
                    f"Create a {duration}-second vertical animated video. Brief: {json.dumps(topic)}. "
                    f"{pitch} {guidance} {retry_reason} Decide facts, tone, timing, layout, palette, voice casting, music and scenes. "
                    "Create a clear arc. Assign holds in whole seconds; renderer scales holds to fit. "
                    f"Use no more than {scene_limit} scenes. "
                    "Use complete sentences, 1–1.5 words per second, under 100 characters per line. "
                    "Choose a consistent voice per speaking character and describe the delivery of each line. "
                    "Use a different voice for each speaker in dialogue. A silent beat has an empty line. "
                    "Describe concrete objects and movements per scene. Palette uses six-digit hex. "
                    f"Use voice_size {size}; the hardware has already selected it. "
                    "Music bpm 45–160, MIDI notes 36–84, gain 0–0.12."
                )
                try:
                    plan = call(model, prompt, plan_schema, f"plan_{time.time_ns()}", 1900,
                                json_mode="json_schema" if strict_storyboard else None)
                    if len(plan["scenes"]) > scene_limit:
                        raise ValueError("Storyboard exceeds the scene budget")
                    write_json(directory / f"plan-attempt-{time.time_ns()}.json", plan)
                    plan["voice_size"] = size
                    plan = fit_scene_times(plan, duration)
                    validate_direction(plan, duration)
                    if comedy and repeated(plan, previous):
                        raise ValueError("Storyboard duplicates an earlier episode")
                    write_json(accepted, plan)
                    break
                except (ValueError, KeyError, TypeError, AttributeError) as exc:
                    if gateway.backend() == "hub-pilot":
                        raise
                    retry_reason = f"Last plan rejected: {exc}. Correct it."
            else:
                raise RuntimeError(retry_reason)

        def scene_brief(index, continuity):
            scene = plan["scenes"][index]
            return (
                f"Create one original vector scene for {json.dumps(topic)}. "
                f"Shot {index+1}/{len(plan['scenes'])}: {json.dumps(scene['label'])}. "
                f"Narration: {json.dumps(scene['line'])}. Direction: {json.dumps(scene['art_direction'])}. "
                f"Palette: {plan['background']}, {plan['accent']}, {plan['text_color']}. "
                f"Continuity: {continuity}. "
            )

        compact = pilot and visual_contract == "typed" and scene_model in {
            "groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b"}
        if compact:
            from scene_contract import COMPACT_GUIDANCE, COMPACT_SCENE, compile_compact_scene

        def save_scene(index, raw, compiler):
            write_json(directory / f"scene-{index+1:02d}-attempt-{time.time_ns()}.json", raw)
            visual = compiler(raw)
            validate_visual(visual)
            write_json(directory / f"scene-{index+1:02d}-accepted.json", visual)
            return visual

        if request_limit is not None:
            missing = [i for i in range(len(plan["scenes"]))
                       if not (directory / f"scene-{i+1:02d}-accepted.json").is_file()]
            remaining = request_limit - len(evidence["calls"]) - 1
            if len(missing) > remaining:
                if not compact or len(missing) != remaining + 1 or remaining < 1:
                    raise gateway.GatewayUnavailable("Episode budget cannot cover the remaining scenes and vision")
                first, second = missing[:2]
                prompt = (
                    "Create both numbered shots in order. Return exactly two scene objects. "
                    + scene_brief(first, plan["scenes"][first-1]["art_direction"] if first else "")
                    + scene_brief(second, plan["scenes"][first]["art_direction"])
                    + COMPACT_GUIDANCE
                )
                pair = call(scene_model, prompt, array(COMPACT_SCENE,2,2), f"scenes_{first}_{second}",
                            2048, 8192, json_mode="json_schema")
                for index, raw in zip((first, second), pair, strict=True):
                    save_scene(index, raw, compile_compact_scene)

        scenes = []
        continuity = ""
        for index, scene in enumerate(plan["scenes"]):
            checkpoint = directory / f"scene-{index+1:02d}-accepted.json"
            if checkpoint.is_file():
                visual = json.loads(checkpoint.read_text())
                validate_visual(visual)
            else:
                error = ""
                for attempt in range(1, 4):
                    prompt = scene_brief(index, continuity) + error + " " + (
                        "Return static SVG rooted in svg with viewBox='0 0 600 850'. "
                        "Draw the literal subject using rect, circle, ellipse, path, polygon, polyline, line, g, "
                        "linearGradient, radialGradient, stop and defs. No animate, animateTransform, use, xlink, "
                        "scripts, CSS, external resources or text. Give moving shapes simple unique IDs. "
                        "Use only internal url(#id) paint references. Motion belongs exclusively in the motions JSON array. "
                        "Use one to five motions targeting actual IDs, with property x, y, rotate, scale or opacity."
                    )
                    try:
                        if compact:
                            raw = call(scene_model, scene_brief(index, continuity) + COMPACT_GUIDANCE,
                                       COMPACT_SCENE, f"scene_{index}_{time.time_ns()}", 2048, 8192,
                                       json_mode="json_schema")
                            visual = save_scene(index, raw, compile_compact_scene)
                        elif visual_contract == "typed":
                            from scene_contract import TYPED, GUIDANCE, compile_scene
                            prompt = prompt.split("Return static SVG",1)[0] + GUIDANCE
                            raw = call(scene_model, prompt, TYPED, f"scene_{index}_{time.time_ns()}", 3200, 8192)
                            visual = save_scene(index, raw, compile_scene)
                        else:
                            raw = call(scene_model, prompt, ART, f"scene_{index}_{time.time_ns()}", 3200, 8192)
                            visual = save_scene(index, raw, lambda value: value)
                        break
                    except (ValueError, KeyError, TypeError, AttributeError) as exc:
                        if gateway.backend() == "hub-pilot":
                            raise
                        error = f"Previous output rejected: {exc}. Return a complete corrected visualization."
                else:
                    raise RuntimeError(f"Scene {index+1} did not compile. {error}")
            scenes.append({"speaker": "human", "action": "talk", **scene, "visual": visual})
            continuity = scene["art_direction"]
        story = {"title": plan["title"], "premise": plan["premise"], "style": "generated",
                 "direction": {key: value for key, value in plan.items() if key not in ("title", "premise", "scenes")},
                 "scenes": scenes}
        if gateway.backend() != "ollama":
            story["direction"]["speech_engine"] = configuration["speech_engine"]
        write_json(directory / "selected.json", story)
    finally:
        try:
            if active:
                unload(active)
            evidence["unloaded"] = True
            if gateway.backend() != "ollama":
                evidence["local_model_loaded"] = False
        finally:
            write_json(evidence_path, evidence)
    return directory / "selected.json"


def technical_failures(report):
    failures = []
    if report.get("media", {}).get("decoded") is not True:
        failures.append("Media decode not verified")
    for gate in ("asr", "readability", "sync"):
        if report.get(gate, {}).get("status") != "PASS":
            failures.append(f"{gate} must PASS")
    return failures


def review(model, topic, episode):
    verification = json.loads((episode / "verification.json").read_text())
    story = json.loads((episode / "story.json").read_text())
    failures = technical_failures(verification)
    if failures:
        verdict = {"ready": False, "reason": "Mandatory technical gates failed", "changes": failures}
        write_json(episode / "director-review.json", {**verdict, "model": None})
        return verdict
    frames = episode / "review-board.jpg"
    images = [base64.b64encode(frames.read_bytes()).decode()]
    prompt = (
        f"You are the local video reviewer. The entire brief is {json.dumps(topic)}. "
        f"Storyboard: {json.dumps([{k: s[k] for k in ('label', 'line', 'seconds')} for s in story['scenes']])}. "
        f"Technical and transcript checks: {json.dumps(verification)}. "
        "The image is a chronological contact sheet with three samples per shot. "
        "Static samples cannot establish motion smoothness, comic timing or voice quality; flag uncertainty. "
        "Assess that the rendered art illustrates the topic in order, is legible and matches the storyboard. "
        "Evaluate narration using the technical evidence. Decide whether this is suitable for the user to watch. "
        "Reject serious defects and describe only changes needed to meet the brief."
    )
    try:
        cap = 1200 if gateway.backend() != "ollama" else 380
        if gateway.backend() == "hub-pilot":
            cap = min(cap, gateway.hub_output_cap())
        verdict, metrics = request_json(model, prompt, REVIEW, context=8192, max_tokens=cap, images=images)
        if (not isinstance(verdict, dict) or type(verdict.get("ready")) is not bool
                or not isinstance(verdict.get("reason"), str) or not isinstance(verdict.get("changes"), list)
                or not all(isinstance(item, str) for item in verdict["changes"])):
            raise ValueError("Malformed reviewer verdict")
        write_json(episode / "director-review.json", {**verdict, "model": model, "metrics": metrics})
        return verdict
    except gateway.GatewayUnavailable as exc:
        if gateway.backend() == "hub-pilot":
            write_json(episode / "director-review.json", {"ready": False, "status": "blocked",
                       "reason": str(exc), "changes": [], "model": model,
                       "metrics": getattr(exc, "metrics", {})})
        raise
    finally:
        unload(model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("plan", "review"))
    parser.add_argument("--topic", required=True)
    parser.add_argument("--duration", type=int, default=45, choices=range(15, 46), metavar="15–45")
    parser.add_argument("--model")
    parser.add_argument("--scene-model")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--feedback", type=Path)
    parser.add_argument("--comedy", action="store_true")
    args = parser.parse_args()
    model = choose_model(args.model, context=8192 if args.stage == "review" else 4096,
                         role="review" if args.stage == "review" else "writer")
    if args.stage == "plan":
        directory = args.directory or Path("output/creative") / f"local-director-{time.time_ns()}"
        feedback = json.loads(args.feedback.read_text()) if args.feedback else None
        scene_model = choose_model(args.scene_model, context=8192, role="scene")
        print(make_plan(model, args.topic, args.duration, directory, feedback, scene_model, args.comedy), flush=True)
    else:
        if not args.directory:
            parser.error("review needs --directory")
        verdict = review(model, args.topic, args.directory)
        print(json.dumps(verdict), flush=True)
        if not verdict["ready"]:
            raise SystemExit(4)


if __name__ == "__main__":
    main()
