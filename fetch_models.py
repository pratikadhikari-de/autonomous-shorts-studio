"""Explicit online acquisition inside a container; runtime remains offline."""
import argparse
import os
from pathlib import Path

REPOS = {
    "qwen3": ("Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"),
    "qwen-design": ("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign",),
    "kokoro": ("hexgrad/Kokoro-82M",),
    "chatterbox": ("ResembleAI/chatterbox-turbo", "ResembleAI/chatterbox-nano"),
    "whisper": ("Systran/faster-whisper-base.en",),
}


def acquire(group):
    from huggingface_hub import snapshot_download
    for repo in REPOS[group]:
        options = {}
        if group == "whisper":
            options["local_dir"] = str(Path("/studio/.cache/whisper-base.en"))
        if group == "kokoro":
            options["allow_patterns"] = ["config.json", "*.pth", "voices/*.pt"]
        if group == "chatterbox":
            options["allow_patterns"] = ["*.safetensors", "*.json", "*.txt", "*.pt", "*.model"]
        print(repo, snapshot_download(repo_id=repo, **options), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=REPOS)
    a = p.parse_args()
    if os.environ.get("HF_HUB_OFFLINE") == "1":
        p.error("Use an explicit acquisition container")
    acquire(a.group)
