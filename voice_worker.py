"""One isolated process per episode; exits before video rendering."""
import argparse
import json
import os
from pathlib import Path
import resource
import time

def run(engine, size, device, folder, reference_dir=None):
    import numpy as np
    import soundfile as sf
    import torch
    torch.set_num_threads(4)
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in this environment")
    started = time.monotonic()
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    story = json.loads((folder / "story.json").read_text())
    if engine == "qwen3":
        from qwen_tts import Qwen3TTSModel
        checkpoint = "1.7B-VoiceDesign" if size == "design" else f"{size}-CustomVoice"
        repository = f"Qwen/Qwen3-TTS-12Hz-{checkpoint}"
        if os.environ.get("HF_HUB_OFFLINE") == "1":
            from huggingface_hub import snapshot_download
            # The pinned processor can query Hub metadata when given a repository ID.
            repository = snapshot_download(repository, local_files_only=True)
        dtype = torch.float32
        if device == "cuda":
            dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        model = Qwen3TTSModel.from_pretrained(
            repository,
            device_map="cuda:0" if device=="cuda" else "cpu",
            dtype=dtype,
            attn_implementation="sdpa")
    elif engine == "chatterbox":
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        model = ChatterboxTurboTTS.from_pretrained(device=device, nano=size=="nano")
    elif engine == "kokoro":
        from kokoro import KPipeline
        model = KPipeline(lang_code="a", device=device, repo_id="hexgrad/Kokoro-82M")
    else:
        raise ValueError("Unknown speech backend")
    loaded = time.monotonic()
    durations, line_times = [], []
    instructions = {"talk":"Conversational and natural.", "think":"Thoughtful with a dry comedic tone.",
                    "shock":"Surprised and incredulous.", "jump":"Excited and energetic.",
                    "fall":"Angry and indignant.", "spin":"Confused and amused.",
                    "dodge":"Nervous, with awkward pauses."}
    for i, scene in enumerate(story["scenes"]):
        human = scene["speaker"] == "human"
        text = scene["line"]
        if not text:
            durations.append(0)
            line_times.append(0)
            continue
        line_start = time.monotonic()
        if engine == "qwen3":
            direction = story.get("direction", {})
            kw = {"text":text,"language":"English",
                  "speaker":scene.get("voice", direction.get("speaker", "Ryan" if human else "Aiden")),
                  "max_new_tokens": 200}
            if size == "design":
                persona = "A lively woman with a warm low voice." if human else "A dry, even male voice."
                wavs, sr = model.generate_voice_design(
                    text=text, language="English", instruct=persona + " " + instructions[scene["action"]])
            elif size == "1.7B":
                default_delivery = instructions.get(scene["action"], "Warm, clear documentary narration.")
                kw["instruct"] = scene.get("delivery", direction.get("delivery", default_delivery))
                wavs, sr = model.generate_custom_voice(**kw)
            else:
                wavs, sr = model.generate_custom_voice(**kw)
            wav = wavs[0]
        elif engine == "chatterbox":
            kw = {}
            if reference_dir:
                ref = reference_dir / (scene["speaker"] + ".wav")
                if ref.exists():
                    kw["audio_prompt_path"] = str(ref)
            # Built-in conditioning may exist upstream; never clone unapproved audio.
            wav = model.generate(text, **kw).detach().cpu().numpy().reshape(-1)
            sr = model.sr
        else:
            speed = {"think": .94, "shock": 1.05, "jump": 1.08, "fall": .96,
                     "spin": 1.03, "dodge": .94}.get(scene["action"], 1.0)
            cast = {"Vivian":"af_heart", "Serena":"af_sarah", "Ryan":"am_michael", "Aiden":"am_adam"}
            voice = cast.get(scene.get("voice", story.get("direction", {}).get("speaker")),
                             "af_heart" if human else "am_michael")
            chunks = [a.detach().cpu().numpy() if hasattr(a,"detach") else a
                      for _,_,a in model(text, voice=voice, speed=speed)]
            wav, sr = np.concatenate(chunks), 24000
        wav = np.asarray(wav).reshape(-1)
        if not len(wav) or not np.isfinite(wav).all() or np.max(np.abs(wav)) < 1e-5:
            raise RuntimeError("Invalid generated audio")
        sf.write(folder / f"voice{i}.wav", wav, sr, subtype="PCM_16")
        durations.append(len(wav)/sr)
        line_times.append(time.monotonic() - line_start)
    (folder / "durations.json").write_text(json.dumps(durations))
    (folder / "speech-metrics.json").write_text(json.dumps({
        "pid": os.getpid(), "load_seconds": loaded - started, "line_seconds": line_times,
        "inference_seconds": sum(line_times), "total_seconds": time.monotonic() - started,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "peak_vram_bytes": torch.cuda.max_memory_reserved() if device == "cuda" else 0,
        "peak_vram_allocated_bytes": torch.cuda.max_memory_allocated() if device == "cuda" else 0,
        "model_revision": Path(repository).name if engine == "qwen3" and Path(repository).is_dir() else None,
        "device": device,
    }, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("engine")
    p.add_argument("size")
    p.add_argument("device")
    p.add_argument("folder", type=Path)
    p.add_argument("--reference-dir", type=Path)
    a = p.parse_args()
    run(a.engine, a.size, a.device, a.folder, a.reference_dir)
