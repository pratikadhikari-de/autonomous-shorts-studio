"""Serial local production and recovery from validated episode artifacts."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import sys
import time

from animation import render_html
from creative import ACTIONS, MODES, MONARCH_STAGES, api, choose_model, develop, write_json
from hardware import ROOT, probe, select
import omniroute_client as gateway
from media import (audio_lengths, digest, export_captions, mix, render, retime_voice, review_board,
                   run_job, runtime_env, speech_tempo, timeline, verify, verify_asr, verify_readability,
                   verify_sync)

OUT = ROOT / "output"
DEMO = {"title": "The office robot", "scenes": [
    {"speaker": "human", "action": "talk", "line": "Can you make my job easier?"},
    {"speaker": "robot", "action": "think", "line": "Certainly. I have deleted your calendar."},
    {"speaker": "human", "action": "shock", "line": "I meant my workload!"},
    {"speaker": "robot", "action": "jump", "line": "Great news. I deleted that too."}]}


def _validate(story):
    if (not isinstance(story, dict) or not {"title", "scenes"} <= story.keys()
            or story.keys() - {"title", "scenes", "style", "premise", "direction"}):
        raise ValueError("Invalid story fields")
    if not isinstance(story["title"], str) or not story["title"].strip() or len(story["title"]) > 90:
        raise ValueError("Invalid title")
    if story.get("style", "dialogue") not in (*MODES, "generated"):
        raise ValueError("Unknown animation style")
    if "premise" in story and (not isinstance(story["premise"], str) or len(story["premise"]) > 1200):
        raise ValueError("Invalid premise")
    scenes = story["scenes"]
    if not isinstance(scenes, list) or not 3 <= len(scenes) <= 10:
        raise ValueError("Expected 3–10 scenes")
    if story.get("style") == "generated":
        from generated_art import validate_direction, validate_visual
        validate_direction({**story["direction"], "title": story["title"],
                            "premise": story["premise"], "scenes": scenes},
                           sum(scene["seconds"] for scene in scenes))
        for scene in scenes:
            validate_visual(scene["visual"])
        return story
    butterfly = story.get("style") == "butterfly"
    for s in scenes:
        if not isinstance(s, dict) or set(s) != {"speaker", "action", "line"}:
            raise ValueError("Invalid scene")
        if s["speaker"] not in ("human", "robot") or s["action"] not in (MONARCH_STAGES if butterfly else ACTIONS):
            raise ValueError("Unknown animation capability")
        if not isinstance(s["line"], str) or len(s["line"]) > 100 or (s["line"] and not s["line"].strip()):
            raise ValueError("Invalid dialogue")
    if not any(scene["line"] for scene in scenes):
        raise ValueError("Expected at least one spoken line")
    if butterfly and (tuple(scene["action"] for scene in scenes) != MONARCH_STAGES
                      or any(scene["speaker"] != "human" or not scene["line"] for scene in scenes)):
        raise ValueError("The monarch storyboard requires the eight life stages in order with one narrator")
    return story



def validate(story):
    try:
        return _validate(story)
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed storyboard: {error}") from error


def compile_html(story, durations, audio):
    validate(story)
    if (len(durations) != len(story["scenes"])
            or any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0.65
                   for value in durations)):
        raise ValueError("Invalid scene durations")
    lengths = [duration - .65 if audio and scene["line"] else 0
               for scene, duration in zip(story["scenes"], durations)]
    return render_html(story, [float(duration) for duration in durations], lengths)


@contextmanager
def production_lock():
    OUT.mkdir(exist_ok=True)
    with (OUT / ".production.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another studio production process is active") from error
        yield


def voice_candidates(requested):
    if os.environ.get("STUDIO_REQUIRE_GPU") == "1":
        hardware = probe()
        gpu = max(hardware["gpus"], key=lambda item: item["free_gib"], default=None)
        if requested not in ("qwen3", "kokoro", "chatterbox"):
            raise RuntimeError("Choose an explicit voice engine for its isolated GPU container")
        if requested == "chatterbox":
            size = os.environ.get("STUDIO_CHATTERBOX_SIZE", "auto")
            if size == "auto":
                size = "turbo" if gpu and gpu["free_gib"] >= 5 else "nano"
        else:
            size = os.environ.get("STUDIO_QWEN_SIZE", "auto") if requested == "qwen3" else "82M"
            if size == "auto":
                size = "1.7B" if gpu and gpu["free_gib"] >= 6 else "0.6B"
        required_gib = {"0.6B": 3.5, "1.7B": 6, "82M": 2, "turbo": 5, "nano": 3}.get(size)
        if required_gib is None or gpu is None or gpu["free_gib"] < required_gib:
            raise RuntimeError(f"No GPU with sufficient memory for {requested} {size}")
        return [{"engine": requested, "size": size, "device": "cuda", "gpu": gpu["index"]}]
    if requested == "kokoro":
        return [{"engine": "kokoro", "size": "82M", "device": "cpu"}]
    plan = select(probe())
    available = plan["voices"]
    if requested == "auto":
        return available
    match = [voice for voice in available if voice["engine"] == requested]
    if not match:
        raise RuntimeError(f"No {requested} speech profile fits the current hardware")
    return match


def render_speech(story, path, requested):
    render_only = os.environ.get("STUDIO_RENDER_ONLY") == "1"
    candidates = [] if render_only else voice_candidates(requested)
    checkpoint = path / "speech"
    marker = checkpoint / "voice-backend.json"
    if marker.is_file():
        try:
            voice = json.loads(marker.read_text())
            expected_size = os.environ.get("STUDIO_QWEN_SIZE", "auto")
            compatible = (voice.get("engine") == requested and
                          (requested != "qwen3" or expected_size == "auto" or voice.get("size") == expected_size))
            expected_files = {f"voice{i}.wav" for i, scene in enumerate(story["scenes"]) if scene["line"]}
            if ((compatible if render_only else any(all(voice.get(key) == candidate[key]
                    for key in ("engine", "size", "device")) for candidate in candidates))
                    and set(voice["sha256"]) == expected_files
                    and all(digest(checkpoint / filename) == expected
                        for filename, expected in voice["sha256"].items())):
                return checkpoint, audio_lengths(story, checkpoint)
        except (OSError, KeyError, TypeError, ValueError, EOFError):
            pass
    if render_only:
        raise RuntimeError("Renderer requires a compatible verified speech checkpoint; run the speech container first")
    errors = []
    for voice in candidates:
        engine = voice["engine"]
        py = Path(os.environ.get("STUDIO_VENVS", ROOT / ".venvs")) / engine / "bin/python"
        if not py.exists():
            errors.append({"voice": voice, "reason": "environment missing"})
            continue
        attempt = path / f".speech-{time.time_ns()}-{engine}"
        attempt.mkdir()
        shutil.copyfile(path / "story.json", attempt / "story.json")
        env = runtime_env()
        env["CUDA_VISIBLE_DEVICES"] = str(voice["gpu"]) if voice["device"] == "cuda" else ""
        cmd = [str(py), str(ROOT / "voice_worker.py"), engine, voice["size"], voice["device"], str(attempt)]
        if (ROOT / "voices").is_dir():
            cmd += ["--reference-dir", str(ROOT / "voices")]
        try:
            stats = run_job(cmd, attempt / "worker.log", env=env, timeout=1800, measure=True)
            measured = audio_lengths(story, attempt)
            claimed = json.loads((attempt / "durations.json").read_text())
            if (len(claimed) != len(measured) or any(
                    type(a) not in (int, float) or not math.isfinite(a) or abs(a - b) > .02
                    for a, b in zip(claimed, measured))):
                raise ValueError("Duration manifest disagrees with WAV files")
            metrics = json.loads((attempt / "speech-metrics.json").read_text())
            write_json(attempt / marker.name, {**voice, "fallbacks": errors, "worker_exited": True,
                                              "run": stats, "metrics": metrics,
                                              "sha256": {file.name: digest(file)
                                                         for file in attempt.glob("voice*.wav")}})
            if checkpoint.exists():
                checkpoint.rename(path / f".speech-previous-{time.time_ns()}")
            attempt.rename(checkpoint)
            return checkpoint, measured
        except (OSError, RuntimeError, ValueError, EOFError) as error:
            errors.append({"voice": voice, "reason": str(error)})
            write_json(path / "speech-failures.json", errors)
    raise RuntimeError(f"No speech backend succeeded: {errors}")


def manifest(path, story, checked, renderer, revision, channel=None, schedule=None):
    if channel and not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", channel):
        raise ValueError("Expected a YouTube channel ID beginning with UC")
    if schedule:
        when = datetime.fromisoformat(schedule.replace("Z", "+00:00"))
        if when.tzinfo is None or when <= datetime.now(timezone.utc):
            raise ValueError("Use a future ISO 8601 timestamp with timezone")
        if not channel:
            raise ValueError("A proposed schedule requires a channel ID")
        schedule = when.astimezone(timezone.utc).isoformat()
    write_json(path / "publication.json", {"status": "dry-run", "authorized": False,
               "title": story["title"], "description": story.get("premise", ""),
               "tags": ["animation", "comedy", "shorts"], "file": "short.mp4",
               "sha256": checked["sha256"], "privacy": "private", "publish_at": schedule,
               "channel_id": channel, "channel_verified": False,
               "renderer": renderer, "composition_revision": revision})


def produce(story, prepare_only=False, *, stage="render", speech="kokoro", renderer="hyperframes",
            workers=1, creative_session=None, target_seconds=None):
    validate(story)
    if story.get("style") == "generated":
        speech = story["direction"].get("speech_engine", "qwen3")
        if speech == "qwen3":
            os.environ["STUDIO_QWEN_SIZE"] = story["direction"]["voice_size"]
    identity = story if target_seconds is None else {"story": story, "target_seconds": target_seconds}
    canonical = json.dumps(identity, sort_keys=True, ensure_ascii=False)
    ident = hashlib.sha256(canonical.encode()).hexdigest()[:20]
    path = OUT / ident
    path.mkdir(parents=True, exist_ok=True)
    write_json(path / "story.json", story)
    if creative_session:
        write_json(path / "creative-session.json", {"directory": str(creative_session)})
    if prepare_only:
        preview = path / "preview"
        preview.mkdir(exist_ok=True)
        (preview / "index.html").write_text(compile_html(story, [4.0] * len(story["scenes"]), False))
        asset = ROOT / "node_modules/gsap/dist/gsap.min.js"
        if asset.is_file():
            shutil.copyfile(asset, preview / "gsap.min.js")
        print("Scene compiled:", preview, flush=True)
        return path
    if stage == "verify":
        times = json.loads((path / "timeline.json").read_text())
        report_file = path / "verification.json"
        report = json.loads(report_file.read_text()) if report_file.is_file() else {}
        report.update(media=verify(path, times, target_seconds=target_seconds), asr=verify_asr(path, story),
                      readability=verify_readability(path), sync=verify_sync(path))
        write_json(report_file, report)
        publication = path / "publication.json"
        if publication.is_file():
            saved = json.loads(publication.read_text())
            if saved.get("status") == "dry-run" and saved.get("authorized") is False:
                saved["sha256"] = report["media"]["sha256"]
                write_json(publication, saved)
        print(path, flush=True)
        return path
    publication = path / "publication.json"
    video = path / "short.mp4"
    revision = [digest(ROOT / name) for name in ("animation.py", "monarch.py", "generated_art.py", "soundtrack.py",
                                               "templates/episode.html")]
    if stage == "render" and publication.is_file() and video.is_file():
        try:
            published = json.loads(publication.read_text())
            backend = json.loads((path / "speech/voice-backend.json").read_text())
            if ((story.get("style") != "generated" or (path / "review-board.jpg").is_file())
                    and published["sha256"] == digest(video) and published["renderer"] == renderer
                    and published.get("composition_revision") == revision
                    and (backend.get("engine") == speech
                         and (speech != "qwen3" or os.environ.get("STUDIO_QWEN_SIZE", "auto") in
                              ("auto", backend.get("size")))
                         if os.environ.get("STUDIO_RENDER_ONLY") == "1"
                         else any(all(backend.get(key) == voice[key] for key in ("engine", "size", "device"))
                                  for voice in voice_candidates(speech)))):
                print("Verified existing render:", path, flush=True)
                return path
        except (OSError, KeyError, ValueError):
            pass
    checkpoint, lengths = render_speech(story, path, speech)
    if stage == "speech":
        print(path, flush=True)
        return path
    redistribute_holds = False
    try:
        speed = speech_tempo(story, lengths, target_seconds)
    except ValueError:
        if story.get("style") != "generated" or target_seconds is None:
            raise
        redistribute_holds = True
        speed = speech_tempo(story, lengths, target_seconds, redistribute_holds=True)
    for i, size in enumerate(lengths):
        if size:
            source, destination = checkpoint / f"voice{i}.wav", path / f"voice{i}.wav"
            if speed == 1:
                shutil.copyfile(source, destination)
            else:
                retime_voice(source, destination, speed, path / f"retime-{i}.log")
    lengths = audio_lengths(story, path)
    times = timeline(story, lengths, target_seconds, redistribute_holds=redistribute_holds)
    write_json(path / "timeline.json", times)
    mix(path)
    export_captions(path, story, times)
    shutil.copyfile(ROOT / "node_modules/gsap/dist/gsap.min.js", path / "gsap.min.js")
    (path / "index.html").write_text(render_html(story, times, lengths, mixed_audio=True))
    if stage == "compile":
        print(path, flush=True)
        return path
    rendered = render(path, renderer, workers, target_seconds=target_seconds)
    checked = verify(path, times, target_seconds=target_seconds)
    report = {"render": rendered, "media": checked, "speech_tempo": speed, "asr": verify_asr(path, story),
              "readability": verify_readability(path), "sync": verify_sync(path)}
    write_json(path / "verification.json", report)
    if story.get("style") == "generated":
        review_board(path, times)
    manifest(path, story, checked, renderer, revision)
    print(path, flush=True)
    return path


def compare(story_file, renderer, workers):
    source = story_file.resolve().parent
    path = source / "comparison" / renderer
    path.mkdir(parents=True, exist_ok=True)
    for filename in ("index.html", "gsap.min.js", "mix.wav", "timeline.json"):
        shutil.copyfile(source / filename, path / filename)
    times = json.loads((path / "timeline.json").read_text())
    write_json(path / "verification.json", {"render": render(path, renderer, workers),
                                           "media": verify(path, times),
                                           "readability": verify_readability(path)})
    print(path, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["demo", "generate", "loop", "resume", "compare", "manifest", "health"])
    parser.add_argument("story", type=Path, nargs="?")
    parser.add_argument("--model")
    parser.add_argument("--duration", type=int, choices=range(15, 46), metavar="15–45",
                        help="Exact video length in whole seconds")
    parser.add_argument("--creative-dir", type=Path, help="Resume a saved concept or review checkpoint")
    parser.add_argument("--channel-id", help="Proposed channel for an offline publication manifest")
    parser.add_argument("--publish-at", help="Proposed ISO 8601 timestamp with timezone")
    parser.add_argument("--style", choices=[*MODES, "all"], default="dialogue")
    parser.add_argument("--speech", choices=["auto", "kokoro", "qwen3", "chatterbox"], default="kokoro")
    parser.add_argument("--renderer", choices=["hyperframes", "lemo"], default="hyperframes")
    parser.add_argument("--workers", type=int, choices=range(1, 4), default=1)
    parser.add_argument("--interval", type=int, default=86400)
    parser.add_argument("--stage", choices=["story", "speech", "compile", "render", "verify"], default="render")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    if args.interval < 60:
        parser.error("interval must be at least 60 seconds")
    if args.mode == "health":
        from inventory import report
        print(json.dumps(report(), indent=2))
        return
    if (args.mode in ("resume", "compare", "manifest")) != (args.story is not None):
        parser.error("resume, compare and manifest require a saved storyboard")
    if (args.channel_id or args.publish_at) and args.mode != "manifest":
        parser.error("Publication fields require manifest mode")
    if args.creative_dir and (args.mode != "generate" or args.style == "all"):
        parser.error("--creative-dir requires generate with one style")
    if args.mode == "compare":
        with production_lock():
            compare(args.story, args.renderer, args.workers)
        return
    if args.mode == "manifest":
        with production_lock():
            path = args.story.resolve().parent
            story = validate(json.loads(args.story.read_text()))
            current = json.loads((path / "publication.json").read_text())
            if digest(path / "short.mp4") != current["sha256"]:
                raise ValueError("The MP4 must match the verified render before scheduling a dry run")
            manifest(path, story, current, current["renderer"], current.get("composition_revision"),
                     args.channel_id, args.publish_at)
            print(path / "publication.json", flush=True)
        return
    while True:
        try:
            with production_lock():
                styles = (style for style in MODES if style != "butterfly") if args.style == "all" else (args.style,)
                for style in styles:
                    session = None
                    if args.mode == "demo":
                        story = DEMO
                    elif args.mode == "resume":
                        story = json.loads(args.story.read_text())
                        if args.story.name == "selected.json":
                            session = args.story.resolve().parent
                    else:
                        model = choose_model(args.model)
                        if gateway.backend() == "ollama" and api("ps")["models"]:
                            raise RuntimeError("Wait for the current Ollama inference session to finish")
                        story, session = develop(model, style, OUT, validate, session=args.creative_dir,
                                                 target_seconds=args.duration)
                    if args.stage == "story" and session:
                        print(session / "selected.json", flush=True)
                    else:
                        produce(story, args.prepare_only or args.stage == "story", stage=args.stage,
                                speech=args.speech, renderer=args.renderer, workers=args.workers,
                                creative_session=session, target_seconds=args.duration)
        except Exception as error:
            if args.mode != "loop":
                raise
            print(f"Episode failed: {error}", file=sys.stderr)
        if args.mode != "loop":
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    def interrupt(_signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130)
