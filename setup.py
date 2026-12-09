"""Host setup: probe before installing, isolate conflicting upstream dependencies."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import venv
from hardware import probe, select, ROOT

def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)

def install_voice(name):
    paths = {"qwen3":"qwen3-tts", "chatterbox":"chatterbox", "kokoro":"kokoro"}
    folder = ROOT / ".venvs" / name
    venv.EnvBuilder(with_pip=True).create(folder)
    py = str(folder / "bin/python")
    run(py, "-m", "pip", "install", str(ROOT / "third_party" / paths[name]), "soundfile")
    return py

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true", help="Install selected dependencies")
    p.add_argument("--all-voices", action="store_true", help="Install all eligible backends")
    args = p.parse_args()
    plan = select(probe())
    print(json.dumps(plan, indent=2))
    if not args.apply:
        return
    missing = [x for x in ("node","bun","ffmpeg","ollama") if not shutil.which(x)]
    if missing:
        raise SystemExit("Install prerequisites first: " + ", ".join(missing))
    run("git", "submodule", "update", "--init", "--recursive")
    run(sys.executable, "-m", "pip", "install", "-r", "requirements.txt")
    selected = list(dict.fromkeys(v["engine"] for v in plan["voices"]))
    if not args.all_voices:
        selected = list(dict.fromkeys([selected[0], "kokoro"]))
    plan["installed_voices"] = []
    for name in selected:
        try:
            install_voice(name)
            plan["installed_voices"].append(name)
        except subprocess.CalledProcessError:
            print("Installation failed:", name, file=sys.stderr)
    if not plan["installed_voices"]:
        raise RuntimeError("No speech engine installed")
    run("bun", "install", "--frozen-lockfile", cwd=ROOT / "third_party/hyperframes")
    run("bun", "run", "build", cwd=ROOT / "third_party/hyperframes")
    run("npm", "install")
    run("ollama", "pull", plan["llm"])
    (ROOT / "hardware-plan.json").write_text(json.dumps(plan, indent=2)+"\n")

if __name__ == "__main__":
    main()
