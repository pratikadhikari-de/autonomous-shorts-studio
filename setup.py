"""Install the measured host profile and optional speech environments."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from hardware import ROOT, probe, select

CPU_INDEX = "https://download.pytorch.org/whl/cpu"
SPACY_EN = ("https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/"
            "en_core_web_sm-3.8.0-py3-none-any.whl")
VOICES = {"kokoro": ("kokoro", "2.8.0"), "qwen3": ("qwen3-tts", "2.8.0"),
          "chatterbox": ("chatterbox", "2.6.0")}


def run(*args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def install_python(env, name, python, packages, index=None):
    command = ["uv", "pip", "install", "--python", str(python)]
    if index:
        command += ["--index-url", index]
    run(*command, *packages, env=env)
    print(f"{name} tools installed", flush=True)


def venv(name, env):
    folder = ROOT / ".venvs" / name
    python = folder / "bin/python"
    if not python.exists():
        version = shutil.which("python3.11") or sys.executable
        run("uv", "venv", "--python", version, str(folder), env=env)
    return python


def install_voice(name, env):
    upstream, torch = VOICES[name]
    python = venv(name, env)
    runtime = [f"torch=={torch}+cpu"]
    if name != "kokoro":
        runtime.append(f"torchaudio=={torch}+cpu")
    install_python(env, name, python, runtime, CPU_INDEX)
    packages = [str(ROOT / "third_party" / upstream), "soundfile"]
    if name == "kokoro":
        packages.append(SPACY_EN)
    install_python(env, name, python, packages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--voice", action="append", choices=VOICES, help="Install only the requested voice environments")
    parser.add_argument("--all-voices", action="store_true")
    parser.add_argument("--renderer", choices=["hyperframes", "lemo"], default="hyperframes")
    parser.add_argument("--pull-model", help="Explicit Ollama tag to download after preflight")
    args = parser.parse_args()
    plan = select(probe())
    print(json.dumps(plan, indent=2), flush=True)
    if not args.apply:
        return
    required = ("uv", "node", "npm", "ffmpeg", "ffprobe", "ollama")
    missing = [binary for binary in required if not shutil.which(binary)]
    if missing:
        parser.error("Missing host tools: " + ", ".join(missing))
    cache = ROOT / ".cache"
    temporary = cache / "tmp"
    temporary.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TMPDIR=str(temporary), UV_CACHE_DIR=str(cache / "uv"),
               BUN_INSTALL_CACHE_DIR=str(cache / "bun-cache"), PUPPETEER_SKIP_DOWNLOAD="1",
               HYPERFRAMES_NO_TELEMETRY="1")
    run("git", "submodule", "update", "--init", "--recursive", env=env)
    selected = list(VOICES) if args.all_voices else args.voice or ["kokoro"]
    for voice in selected:
        install_voice(voice, env)
    if args.voice:
        return
    tools = venv("tools", env)
    install_python(env, "studio", tools, ["-r", "requirements-docs.txt", "-r", "requirements-verify.txt"])
    npm_cache = str(cache / "npm")
    run("npm", "ci", "--cache", npm_cache, "--no-audit", "--no-fund", env=env)
    run("npm", "ci", "--cache", npm_cache, "--no-audit", "--no-fund",
        cwd=ROOT / "third_party/lemo-opuscar", env=env)
    if args.renderer == "hyperframes":
        bun = shutil.which("bun")
        if not bun:
            bundle = cache / "bun"
            run("npm", "install", "--prefix", str(bundle), "--cache", npm_cache,
                "--no-audit", "--no-fund", "bun@1.4.4", env=env)
            bun = str(bundle / "node_modules/.bin/bun")
        env["PATH"] = str(Path(bun).parent) + os.pathsep + env["PATH"]
        run(bun, "install", "--frozen-lockfile", cwd=ROOT / "third_party/hyperframes", env=env)
        run(bun, "run", "build", cwd=ROOT / "third_party/hyperframes", env=env)
    if args.pull_model:
        run("ollama", "pull", args.pull_model, env=env)


if __name__ == "__main__":
    main()
