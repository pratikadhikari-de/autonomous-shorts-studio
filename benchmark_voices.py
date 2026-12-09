"""Produce repeatable, blinded listening sets for installed voice backends."""
import argparse
import os
from pathlib import Path
import json
import secrets
import sys

from creative import write_json
from hardware import ROOT, probe
from media import audio_lengths, run_job, runtime_env

SCRIPTS = [
    ("human", "think", "Oh, perfect. Your printer is out of apologies again."),
    ("robot", "shock", "Wait, the emergency exit leads to another staff meeting?"),
    ("human", "fall", "I said shred the receipt! That was my winning lottery ticket!"),
    ("robot", "spin", "Do I water the cloud, or does the cloud water itself?"),
    ("human", "jump", "We did it! The microwave finally thinks we are adults!"),
    ("robot", "talk", "Ha ha! Even the coffee machine laughed at my password."),
    ("human", "dodge", "I, uh... borrowed your time machine. I'll return it yesterday."),
    ("robot", "think", "Technically, the doorbell has tenure. You can knock, though."),
    ("human", "shock", "Was that the toaster, or did the dog just get promoted?"),
    ("robot", "jump", "Surprise! We are on the moon! Your parking meter's still running."),
]
CANDIDATES = {"kokoro": ("kokoro", "82M", 6), "qwen-small": ("qwen3", "0.6B", 12),
              "qwen-large": ("qwen3", "1.7B", 15), "qwen-design": ("qwen3", "design", 15),
              "nano": ("chatterbox", "nano", 8), "turbo": ("chatterbox", "turbo", 10)}


def benchmark(candidates, output, repeats, device="cpu"):
    output.mkdir(parents=True, exist_ok=True)
    story = {"title": "Voice listening comparison",
             "scenes": [{"speaker": speaker, "action": action, "line": line}
                        for speaker, action, line in SCRIPTS]}
    write_json(output / "scripts.json", story)
    key_path = output / "answer-key.json"
    if key_path.exists():
        mapping = json.loads(key_path.read_text())
        if sorted(mapping.values()) != sorted(CANDIDATES):
            raise ValueError("Listening set uses a different candidate pool; choose a fresh output directory")
    else:
        order = list(CANDIDATES)
        secrets.SystemRandom().shuffle(order)
        mapping = {f"voice-{index:02}": name for index, name in enumerate(order, 1)}
        write_json(key_path, mapping)
    for label, name in mapping.items():
        if name not in candidates:
            continue
        engine, size, minimum = CANDIDATES[name]
        py = Path(os.environ.get("STUDIO_VENVS", ROOT / ".venvs")) / engine / "bin/python"
        for repeat in range(1, repeats + 1):
            attempt = output / label / f"take-{repeat}"
            attempt.mkdir(parents=True, exist_ok=True)
            write_json(attempt / "story.json", story)
            hw = probe()
            gpu = max(hw["gpus"], key=lambda g: g["free_gib"], default=None)
            # Worker caps differ from host capacity; GPU feasibility measured separately.
            required_ram = min(minimum, 8) if device == "cuda" else minimum
            required_vram = {"0.6B":3.5, "1.7B":6, "design":6, "turbo":5, "nano":3, "82M":2}[size]
            if (not py.exists() or hw["ram_available_gib"] < required_ram or
                    (device == "cuda" and (not gpu or gpu["free_gib"] < required_vram))):
                write_json(attempt / "result.json", {"status": "BLOCKED", "reason": "Environment or RAM"})
                continue
            env = runtime_env()
            env["CUDA_VISIBLE_DEVICES"] = str(gpu["index"]) if device == "cuda" else ""
            try:
                stats = run_job([str(py), str(ROOT / "voice_worker.py"), engine, size, device, str(attempt)],
                                attempt / "worker.log", env=env, timeout=1800, measure=True)
                lengths = audio_lengths(story, attempt)
                write_json(attempt / "result.json", {"status": "PASS", "worker_exited": True,
                                                     "clip_seconds": lengths, "metrics": json.loads((attempt / "speech-metrics.json").read_text()), **stats})
            except (OSError, RuntimeError, ValueError) as error:
                write_json(attempt / "result.json", {"status": "FAIL", "reason": str(error)})
                print(error, file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", nargs="+", choices=CANDIDATES)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("output/benchmarks/voices"))
    args = parser.parse_args()
    benchmark(args.candidates, args.output, args.repeats, args.device)
