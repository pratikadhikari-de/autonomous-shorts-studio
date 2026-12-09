"""Local director. The model creates and reviews a topic-independent production brief."""
import argparse
import base64
import json
from pathlib import Path
import time

from creative import TEXT, array, choose_model, fields, request_json, unload, write_json

SPEAKERS = ("Ryan", "Aiden", "Vivian", "Serena")
EFFECTS = ("none", "click", "creak", "pop", "whoosh", "thump")
TONES = ("none", "sine", "soft", "chime")
NUMBER = {"type": "number"}
COLOR = {**TEXT, "pattern": "^#[0-9a-fA-F]{6}$"}
PLAN = fields(
    title=TEXT, premise=TEXT, voice_size={"enum": ["0.6B", "1.7B"]},
    speaker={"enum": list(SPEAKERS)}, delivery=TEXT,
    background=COLOR, text_color=COLOR, accent=COLOR, caption_background=COLOR,
    music=fields(tone={"enum": list(TONES)}, bpm={"type": "integer"},
                 notes=array({"type": "integer"}, 3, 8), gain=NUMBER),
    scenes=array(fields(label=TEXT, line=TEXT, seconds={"type": "integer"},
                        art_direction=TEXT, effect={"enum": list(EFFECTS)}), 3, 10))
ART = fields(svg=TEXT, motions=array(fields(id=TEXT, property={"enum": ["x", "y", "rotate", "scale", "opacity"]},
                                           start=NUMBER, end=NUMBER,
                                           style={"enum": ["once", "sway", "pulse"]}), 1, 5))
REVIEW = fields(ready={"type": "boolean"}, reason=TEXT, changes=array(TEXT, 0, 5))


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


def make_plan(model, topic, duration, directory, feedback=None):
    from generated_art import validate_direction, validate_visual
    directory.mkdir(parents=True, exist_ok=True)
    evidence = {"model": model, "topic": topic, "target_seconds": duration, "calls": {}}
    guidance = f"Fix these issues from the previous local review: {json.dumps(feedback)}." if feedback else ""
    try:
        retry_reason = ""
        for attempt in range(1, 4):
            prompt = (
                f"You are the only creative decision-maker for a {duration}-second vertical animated video. "
                f"The complete user brief is {json.dumps(topic)}. {guidance} {retry_reason} "
                "Decide the format, facts, tone, timing, layout, palette, narrator, music, and all scenes yourself. "
                "Create a clear arc. Assign each scene a desired hold in whole seconds. "
                "The renderer scales the holds proportionally to fit the requested duration. "
                "Use complete, informative spoken sentences, about one to one and a half words per second, "
                "with room for pauses. Keep each spoken line under 100 characters. "
                "For each scene describe a specific composition and how it should move with a clear subject. "
                "Palette fields are literal RRGGBB hex values such as #345ABC, with no prose. "
                "Music bpm range is 45–160, MIDI notes 36–84, gain 0–0.12. "
                "Use one of the listed Qwen voices. The 1.7B option supports delivery instructions. "
                "You are writing production instructions, so art_direction must describe visible objects and animation."
            )
            plan, metrics = request_json(model, prompt, PLAN, max_tokens=1900)
            evidence["calls"][f"plan_{attempt}"] = metrics
            write_json(directory / f"plan-{attempt}.json", plan)
            try:
                plan = fit_scene_times(plan, duration)
                validate_direction(plan, duration)
                break
            except ValueError as error:
                retry_reason = f"The last plan failed validation: {error}. Give a corrected plan."
        else:
            raise RuntimeError(retry_reason)

        scenes = []
        continuity = ""
        for index, scene in enumerate(plan["scenes"]):
            error = ""
            for attempt in range(1, 4):
                prompt = (
                    f"Create one original vector scene for {json.dumps(topic)}. "
                    f"Scene {index + 1} of {len(plan['scenes'])}, identified by {json.dumps(scene['label'])}. "
                    f"Narration: {json.dumps(scene['line'])}. Direction: {json.dumps(scene['art_direction'])}. "
                    f"Project palette: {plan['background']}, {plan['accent']}, {plan['text_color']}. "
                    f"Continuity from previous scene: {continuity}. {error} "
                    "Return valid SVG markup rooted in svg with viewBox='0 0 600 850'. "
                    "Fill the frame with a detailed illustration. Draw the literal subject yourself with paths and shapes, "
                    "layer foreground and background, and design a strong silhouette. No captions or headings inside SVG. "
                    "Use rect, circle, ellipse, path, polygon, polyline, line, g, linearGradient, radialGradient, stop and defs. "
                    "Use double-quoted XML attributes, unique simple IDs and only internal url(#id) paint references. "
                    "No scripts, CSS, external resources or use elements. Make at least one substantive subject move, "
                    "and attach each motion to the ID of an existing SVG group or shape. Units are SVG pixels, degrees, "
                    "or a scale/opacity factor. Sway means oscillate once, pulse repeats, once moves across the shot. "
                    "Compose a full shot, not a diagram placeholder."
                )
                try:
                    visual, metrics = request_json(model, prompt, ART, max_tokens=2800)
                    evidence["calls"][f"scene_{index}_{attempt}"] = metrics
                    write_json(directory / f"scene-{index + 1:02d}-{attempt}.json", visual)
                    validate_visual(visual)
                    break
                except ValueError as exc:
                    error = f"The prior output was rejected: {exc}. Return a complete corrected visualization."
            else:
                raise RuntimeError(f"Scene {index + 1} did not compile. {error}")
            scenes.append({"speaker": "human", "action": "talk", **scene, "visual": visual})
            continuity = scene["art_direction"]
        story = {"title": plan["title"], "premise": plan["premise"], "style": "generated",
                 "direction": {key: value for key, value in plan.items() if key not in ("title", "premise", "scenes")},
                 "scenes": scenes}
        write_json(directory / "selected.json", story)
    finally:
        try:
            unload(model)
            evidence["unloaded"] = True
        finally:
            write_json(directory / "inference.json", evidence)
    return directory / "selected.json"


def review(model, topic, episode):
    verification = json.loads((episode / "verification.json").read_text())
    story = json.loads((episode / "story.json").read_text())
    frames = episode / "review-board.jpg"
    images = [base64.b64encode(frames.read_bytes()).decode()]
    prompt = (
        f"You are the local video reviewer. The entire brief is {json.dumps(topic)}. "
        f"Storyboard: {json.dumps([{k: s[k] for k in ('label', 'line', 'seconds')} for s in story['scenes']])}. "
        f"Technical and transcript checks: {json.dumps(verification)}. "
        "The image is a chronological contact sheet of the actual rendered video. "
        "Assess that the rendered art illustrates the topic in order, is legible and matches the storyboard. "
        "Evaluate narration using the technical evidence. Decide whether this is suitable for the user to watch. "
        "Reject serious defects and describe only changes needed to meet the brief."
    )
    try:
        verdict, metrics = request_json(model, prompt, REVIEW, max_tokens=380, images=images)
        write_json(episode / "director-review.json", {**verdict, "model": model, "metrics": metrics})
        return verdict
    finally:
        unload(model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("plan", "review"))
    parser.add_argument("--topic", required=True)
    parser.add_argument("--duration", type=int, default=45, choices=range(15, 46), metavar="15–45")
    parser.add_argument("--model")
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--feedback", type=Path)
    args = parser.parse_args()
    model = choose_model(args.model)
    if args.stage == "plan":
        directory = args.directory or Path("output/creative") / f"local-director-{time.time_ns()}"
        feedback = json.loads(args.feedback.read_text()) if args.feedback else None
        print(make_plan(model, args.topic, args.duration, directory, feedback), flush=True)
    else:
        if not args.directory:
            parser.error("review needs --directory")
        verdict = review(model, args.topic, args.directory)
        print(json.dumps(verdict), flush=True)
        if not verdict["ready"]:
            raise SystemExit(4)


if __name__ == "__main__":
    main()
