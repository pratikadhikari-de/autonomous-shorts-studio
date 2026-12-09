"""Conservative Linux host preflight. Estimates are not measured model limits."""
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
GIB = 1024**3


def probe(quick=False):
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        mem[key] = int(value.split()[0]) * 1024
    available = mem["MemAvailable"]
    limit = Path("/sys/fs/cgroup/memory.max")
    current = Path("/sys/fs/cgroup/memory.current")
    if limit.exists() and current.exists() and limit.read_text().strip() != "max":
        available = min(available, max(0, int(limit.read_text()) - int(current.read_text())))
    if quick:
        return {"ram_available_gib": available / GIB}
    gpus = []
    gpu_error = None
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.total,memory.free",
                                 "--format=csv,noheader,nounits"], capture_output=True,
                                text=True, check=True, timeout=10)
        for line in result.stdout.splitlines():
            index, name, total, free = [x.strip() for x in line.split(",")]
            gpus.append({"index": int(index), "name": name,
                         "total_gib": int(total)/1024, "free_gib": int(free)/1024})
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        gpu_error = getattr(error, "stderr", None) or str(error)
    return {"cpu_threads": len(os.sched_getaffinity(0)), "ram_total_gib": mem["MemTotal"]/GIB,
            "ram_available_gib": available/GIB, "gpus": gpus,
            "nvidia_probe_error": gpu_error,
            "disk_free_gib": shutil.disk_usage(ROOT).free/GIB,
            "tools": {name: shutil.which(name) for name in
                      ("python3", "node", "bun", "ffmpeg", "ollama", "docker")}}


def select(hw):
    ram = hw["ram_available_gib"]
    gpu = max(hw["gpus"], key=lambda g: g["free_gib"], default=None)
    vram = gpu["free_gib"] if gpu else 0
    # Reserve headroom for OS, context cache and inference activations.
    budget = max(0, ram - 4)
    if ram < 6:
        raise RuntimeError("Insufficient available RAM; free memory before continuing")
    if hw["disk_free_gib"] < 15:
        raise RuntimeError("At least 15 GiB free disk required for initial setup")
    # Prefer the largest candidate that fits a conservative GPU or CPU budget.
    # These are Ollama model tags, not an exhaustive global model ranking.
    effective = max(vram - 2, budget)
    llm = ("qwen3:32b" if effective >= 24 and hw["disk_free_gib"] >= 45 else
           "qwen3:14b" if effective >= 12 and hw["disk_free_gib"] >= 30 else
           "qwen3:8b" if effective >= 7 and hw["disk_free_gib"] >= 22 else
           "qwen3:4b" if effective >= 4 else "qwen3:1.7b")
    voices = []
    if vram >= 10 and ram >= 10 and hw["disk_free_gib"] >= 25:
        voices.append({"engine":"qwen3", "size":"1.7B", "device":"cuda", "gpu":gpu["index"]})
    if vram >= 5 and ram >= 8 and hw["disk_free_gib"] >= 20:
        voices.append({"engine":"chatterbox", "size":"turbo", "device":"cuda", "gpu":gpu["index"]})
    if ram >= 12 and hw["disk_free_gib"] >= 22:
        voices.append({"engine":"qwen3", "size":"0.6B", "device":"cpu"})
    if ram >= 8:
        voices.append({"engine":"chatterbox", "size":"nano", "device":"cpu"})
    voices.append({"engine":"kokoro", "size":"82M", "device":"cpu"})
    return {"execution":"serial", "llm":llm, "voices":voices,
            "render_workers": max(1,min(3, hw["cpu_threads"]//2, int(budget//2) or 1)),
            "hardware":hw, "policy":"estimated capacity; runtime smoke test required"}


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path)
    p.add_argument("--report", action="store_true", help="Collect detailed host inventory without selecting models")
    args = p.parse_args()
    if args.report:
        from inventory import report
        plan = report()
    else:
        plan = select(probe())
    data = json.dumps(plan, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data + "\n")
    print(data)
