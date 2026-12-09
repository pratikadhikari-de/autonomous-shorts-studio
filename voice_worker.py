"""One isolated process per episode; exits before video rendering."""
import argparse
import json
from pathlib import Path

def run(engine, size, device, folder, reference_dir=None):
    import numpy as np
    import soundfile as sf
    import torch
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in this environment")
    story = json.loads((folder / "story.json").read_text())
    if engine == "qwen3":
        from qwen_tts import Qwen3TTSModel
        model = Qwen3TTSModel.from_pretrained(
            f"Qwen/Qwen3-TTS-12Hz-{size}-CustomVoice",
            device_map="cuda:0" if device=="cuda" else "cpu",
            dtype=torch.float16 if device=="cuda" else torch.float32,
            attn_implementation="sdpa")
    elif engine == "chatterbox":
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        model = ChatterboxTurboTTS.from_pretrained(device=device, nano=size=="nano")
    elif engine == "kokoro":
        from kokoro import KPipeline
        model = KPipeline(lang_code="a", device=device)
    else:
        raise ValueError("Unknown speech backend")
    durations = []
    instructions = {"talk":"Conversational and natural.", "think":"Thoughtful with a dry comedic tone.",
                    "shock":"Surprised and incredulous.", "jump":"Excited and energetic."}
    for i, scene in enumerate(story["scenes"]):
        human = scene["speaker"] == "human"
        text = scene["line"]
        if engine == "qwen3":
            kw = {"text":text,"language":"English","speaker":"Ryan" if human else "Aiden"}
            if size == "1.7B":
                kw["instruct"] = instructions[scene["action"]]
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
            chunks = [a.detach().cpu().numpy() if hasattr(a,"detach") else a
                      for _,_,a in model(text, voice="af_heart" if human else "am_michael")]
            wav, sr = np.concatenate(chunks), 24000
        wav = np.asarray(wav).reshape(-1)
        if not len(wav) or not np.isfinite(wav).all() or np.max(np.abs(wav)) < 1e-5:
            raise RuntimeError("Invalid generated audio")
        sf.write(folder / f"voice{i}.wav", wav, sr)
        durations.append(len(wav)/sr + 0.65)
    (folder / "durations.json").write_text(json.dumps(durations))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("engine")
    p.add_argument("size")
    p.add_argument("device")
    p.add_argument("folder", type=Path)
    p.add_argument("--reference-dir", type=Path)
    a = p.parse_args()
    run(a.engine, a.size, a.device, a.folder, a.reference_dir)
