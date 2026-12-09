"""Glue code only: upstream Shortube, Kokoro and HyperFrames."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import os
import urllib.request
from hardware import probe, select

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
ACTIONS = {"talk", "jump", "shock", "think"}
DEMO = {"title": "The office robot", "scenes": [
    {"speaker": "human", "action": "talk", "line": "Can you make my job easier?"},
    {"speaker": "robot", "action": "think", "line": "Certainly. I have deleted your calendar."},
    {"speaker": "human", "action": "shock", "line": "I meant my workload!"},
    {"speaker": "robot", "action": "jump", "line": "Great news. I deleted that too."}]}


def validate(story):
    if not isinstance(story, dict) or set(story) != {"title", "scenes"}:
        raise ValueError("Invalid story fields")
    if not isinstance(story["title"], str) or not 1 <= len(story["title"]) <= 90:
        raise ValueError("Invalid title")
    scenes = story["scenes"]
    if not isinstance(scenes, list) or not 3 <= len(scenes) <= 6:
        raise ValueError("Expected 3-6 scenes")
    for s in scenes:
        if not isinstance(s, dict) or set(s) != {"speaker", "action", "line"}:
            raise ValueError("Invalid scene")
        if s["speaker"] not in ("human", "robot") or s["action"] not in ACTIONS:
            raise ValueError("Unknown animation capability")
        if not isinstance(s["line"], str) or not 1 <= len(s["line"]) <= 100:
            raise ValueError("Invalid dialogue")
    return story


def generate(model):
    sys.path.insert(0, str(ROOT / "third_party/shortube"))
    from shortube.llm import create_llm
    recent = []
    for path in sorted(OUT.glob("*/story.json"), key=lambda p: p.stat().st_mtime)[-20:]:
        recent.append(json.loads(path.read_text())["title"])
    return validate(create_llm(provider="ollama", model=model).generate_json(
        "Write original English visual comedy. Output JSON only. No real people. "
        "Fields: title, scenes (3-6 objects with speaker human or robot, action "
        "talk/jump/shock/think, line <=100 characters). Strong final punchline.",
        "Invent an original short. Avoid these previous titles: " + json.dumps(recent),
        max_tokens=1200))


def legacy_speech(scene, path, pipeline):
    import numpy as np
    import soundfile as sf
    voice = "af_heart" if scene["speaker"] == "human" else "am_michael"
    chunks = [a.numpy() if hasattr(a, "numpy") else a
              for _, _, a in pipeline(scene["line"], voice=voice)]
    if not chunks:
        raise RuntimeError("Empty narration")
    audio = np.concatenate(chunks)
    sf.write(path, audio, 24000)
    return len(audio) / 24000


def compile_html(story, durations, audio):
    sections, commands, tracks = [], [], []
    t = 0.0
    for i, (s, d) in enumerate(zip(story["scenes"], durations)):
        who, act = s["speaker"], s["action"]
        sections.append(f'<section id="s{i}" class="scene"><div class="setting">THE OFFICE</div>'
                        '<div class="floor"></div>'
                        f'<div class="cast"><div class="person {"active" if who=="human" else ""}">:)</div>'
                        f'<div class="robot {"active" if who=="robot" else ""}">[••]</div></div>'
                        f'<div class="caption">{html.escape(s["line"])}</div></section>')
        commands += [f'tl.set("#s{i}", {{opacity:1}}, {t});',
                     f'tl.set("#s{i}", {{opacity:0}}, {t+d});']
        y, rot = (-180, 0) if act == "jump" else (0, 12 if act=="shock" else -5)
        target = f"#s{i} ." + ("person" if who=="human" else "robot")
        commands.append(f'tl.to("{target}", {{y:{y},rotation:{rot},duration:0.35,yoyo:true,repeat:3}}, {t});')
        if audio:
            tracks.append(f'<audio id="a{i}" class="clip" src="voice{i}.wav" data-start="{t}" '
                          f'data-duration="{d-0.65}" data-track-index="1"></audio>')
        t += d
    template = (ROOT / "templates/episode.html").read_text()
    for k, v in {"TITLE":html.escape(story["title"]), "DURATION":str(t),
                 "SCENES":"".join(sections), "AUDIO":"".join(tracks),
                 "TIMELINE":"\n".join(commands)}.items():
        template = template.replace("%%"+k+"%%", v)
    return template


def unload_llm(model):
    # The local Ollama API releases the model before speech inference.
    from shortube.config import get_settings
    url = get_settings().ollama_base_url.rstrip("/") + "/api/generate"
    req = urllib.request.Request(url, data=json.dumps(
        {"model":model, "keep_alive":0}).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=60) as response:
        response.read()


def generate_and_unload(model):
    try:
        return generate(model)
    finally:
        unload_llm(model)


def render_speech(path, plan):
    errors = []
    for voice in plan["voices"]:
        engine = voice["engine"]
        py = ROOT / ".venvs" / engine / "bin/python"
        if not py.exists():
            continue
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = str(voice["gpu"]) if voice["device"]=="cuda" else ""
        cmd = [str(py), str(ROOT / "voice_worker.py"), engine, voice["size"], voice["device"], str(path)]
        if (ROOT / "voices").is_dir():
            cmd += ["--reference-dir", str(ROOT / "voices")]
        try:
            subprocess.run(cmd, check=True, env=env, timeout=3600)
            durations = json.loads((path / "durations.json").read_text())
            (path / "voice-backend.json").write_text(json.dumps(voice, indent=2))
            return durations
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            errors.append(f"{engine}/{voice['size']}: {exc}")
            print(errors[-1], file=sys.stderr)
    raise RuntimeError("No eligible voice backend succeeded: " + "; ".join(errors))


def produce(story, prepare_only=False):
    validate(story)
    canonical = json.dumps(story, sort_keys=True, ensure_ascii=False)
    ident = hashlib.sha256(canonical.encode()).hexdigest()[:20]
    path = OUT / ident
    path.mkdir(parents=True, exist_ok=True)
    if (path / "publication.json").exists() and not prepare_only:
        print("Already rendered:", path)
        return
    (path / "story.json").write_text(canonical)
    durations = [4.0] * len(story["scenes"])
    if not prepare_only:
        durations = render_speech(path, select(probe()))
        shutil.copyfile(ROOT / "node_modules/gsap/dist/gsap.min.js", path / "gsap.min.js")
    (path / "index.html").write_text(compile_html(story, durations, not prepare_only))
    if prepare_only:
        print("Scene compiled:", path)
        return
    cli = ROOT / "third_party/hyperframes/packages/cli/bin/hyperframes.mjs"
    subprocess.run(["node", str(cli), "render", "--output", str(path / "short.mp4")],
                   cwd=path, check=True)
    if not (path / "short.mp4").stat().st_size:
        raise RuntimeError("Empty render")
    (path / "publication.json").write_text(json.dumps(
        {"title": story["title"], "status": "dry-run", "file": "short.mp4"}, indent=2))
    print(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["demo", "generate", "loop"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--interval", type=int, default=86400)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    if args.interval < 60:
        parser.error("interval must be at least 60 seconds")
    while True:
        try:
            model = args.model or (select(probe())["llm"] if args.mode != "demo" else None)
            produce(DEMO if args.mode=="demo" else generate_and_unload(model), args.prepare_only)
        except Exception as exc:
            if args.mode != "loop":
                raise
            print(f"Episode failed: {exc}", file=sys.stderr)
        if args.mode != "loop":
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
