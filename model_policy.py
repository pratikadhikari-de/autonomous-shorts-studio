"""Role-specific candidate selection. Feasibility is not a quality benchmark."""
import json
import math
import os
from pathlib import Path

GIB = 1024**3
# Writing baseline has measured evidence. Scene/review priorities are hypotheses.
CANDIDATES = {
    "writer": ("qwen3:8b", "qwen3.5:9b", "qwen3.8:27b", "gemma4:e4b", "llama3.2:3b"),
    "scene": ("qwen3.8:27b", "qwen3-coder:30b", "qwen3.5:9b", "qwen3:8b", "gemma4:e4b"),
    "review": ("qwen3.8:27b", "qwen3.5:9b", "gemma4:e4b", "qwen3-vl:8b"),
}


def model_ram_budget(probe):
    # The GPU writer is a lightweight HTTP client, not the inference process.
    if os.environ.get("STUDIO_REQUIRE_GPU") == "1" and os.environ.get("STUDIO_OLLAMA_MEM_BYTES"):
        limit = int(os.environ["STUDIO_OLLAMA_MEM_BYTES"]) / GIB
        if not math.isfinite(limit) or limit < 6:
            raise RuntimeError("Invalid Ollama service RAM budget")
        return limit
    return probe()["ram_available_gib"]


def required_ram(size_bytes, context):
    return max(6, 4 + size_bytes / GIB * 1.15 + context / 4096)


def rank_models(installed, role, benchmark_file):
    """Use a task benchmark only if it identifies the installed digest and has evidence."""
    ranking = []
    if benchmark_file and Path(benchmark_file).is_file():
        try:
            rows = json.loads(Path(benchmark_file).read_text()).get(role, [])
            qualified = []
            for row in rows:
                tag = row["model"]
                if (tag in installed and installed[tag].get("digest")
                        and row["digest"] == installed[tag]["digest"]
                        and type(row["trials"]) is int and row["trials"] >= 10
                        and row["passed"] == row["trials"]
                        and 0 <= row["quality"] <= 100):
                    qualified.append(row)
            ranking = [r["model"] for r in sorted(qualified, key=lambda x: -x["quality"])]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            ranking = []
    return list(dict.fromkeys(ranking + list(CANDIDATES[role])))


def pick(installed, role, budget, context, show, preferred=None, benchmark_file=None):
    if role not in CANDIDATES:
        raise ValueError("Unknown model role")
    tags = [preferred] if preferred else rank_models(installed, role, benchmark_file)
    reasons = []
    for tag in tags:
        item = installed.get(tag)
        if not item:
            reasons.append(f"{tag}: not installed")
            continue
        required = required_ram(item["size"], context)
        if budget < required:
            reasons.append(f"{tag}: estimated {required:.1f} GiB exceeds {budget:.1f} GiB budget")
            continue
        if role == "review" and "vision" not in show(tag).get("capabilities", []):
            reasons.append(f"{tag}: no vision capability")
            continue
        return tag
    raise RuntimeError(f"No eligible {role} model: " + "; ".join(reasons))
