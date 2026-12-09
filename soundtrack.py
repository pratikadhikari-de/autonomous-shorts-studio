"""Mix the voice tracks with synthesized Lemo effects and an original music cue."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import soundfile as sf
from scipy import signal

from animation import ACTION_OFFSET, SPEECH_OFFSET
from media import LEMO

sys.path.insert(0, str(LEMO / "core/audio"))
import sfx


def make_mix(folder):
    story = json.loads((folder / "story.json").read_text())
    times = json.loads((folder / "timeline.json").read_text())
    total = sum(times)
    mix = np.zeros((round(total * sfx.SR), 2), dtype=np.float32)
    effects = {"talk": sfx.click, "think": sfx.creak, "shock": sfx.pop,
               "jump": sfx.whoosh, "fall": sfx.thump, "spin": sfx.whoosh, "dodge": sfx.whoosh}
    nature = story.get("style") == "butterfly"
    notes = {"dialogue": (55, 62, 67, 65), "slapstick": (48, 55, 51, 58),
             "objects": (58, 65, 69, 72), "butterfly": (55, 62, 67, 69, 71, 69, 64, 62)}
    direction = story.get("direction")
    music = direction["music"] if direction else None
    pattern = music["notes"] if music else notes[story.get("style", "dialogue")]
    interval = 60 / music["bpm"] if music else .45
    length = min(.60, interval * .94)
    clock = sfx.t_(length)
    harmonics = {"sine": 0, "soft": .19, "chime": .36}
    for beat in range(int(total / interval)) if not music or music["tone"] != "none" else ():
        note = pattern[beat % len(pattern)] - (12 if beat % 4 == 0 else 0)
        frequency = 440 * 2 ** ((note - 69) / 12)
        harmonic = harmonics[music["tone"]] if music else .19
        tone = (np.sin(2 * np.pi * frequency * clock)
                + harmonic * np.sin(2 * np.pi * 3 * frequency * clock))
        envelope = np.exp(-clock * 8) * np.minimum(clock / .018, 1) * (1 - clock / length)
        gain = music["gain"] if music else (.037 if nature else .075)
        sfx.add(mix, tone * envelope, beat * interval, gain=gain)
    elapsed = 0.0
    for i, (scene, duration) in enumerate(zip(story["scenes"], times)):
        if scene["line"]:
            voice = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(folder / f"voice{i}.wav"),
                                    "-ar", str(sfx.SR), "-ac", "1", "-f", "f32le", "-"],
                                   check=True, capture_output=True, timeout=30)
            samples = np.frombuffer(voice.stdout, dtype="<f4")
            gain = min(3, .73 / max(float(np.max(np.abs(samples))), .01))
            sfx.add(mix, samples, elapsed + SPEECH_OFFSET, gain=gain)
        action = scene["action"]
        cue = ACTION_OFFSET + (.44 if action == "fall" else 0)
        if direction:
            effect = scene["effect"]
            if effect != "none":
                sfx.add(mix, getattr(sfx, effect)(), elapsed + cue, gain=.08)
        elif nature:
            if action in ("hatch", "emerge", "adult"):
                effect = sfx.pop if action == "hatch" else sfx.whoosh
                sfx.add(mix, effect(), elapsed + cue, gain=.045)
        else:
            sfx.add(mix, effects[action](), elapsed + cue, gain=.12 if action == "talk" else .25)
        elapsed += duration
    sf.write(folder / "mix.wav", np.clip(mix, -.95, .95), sfx.SR, subtype="PCM_16")


def check_sync(folder):
    def decode(file):
        decoded = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(file),
                                  "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
                                 check=True, capture_output=True, timeout=30)
        return np.frombuffer(decoded.stdout, dtype="<f4")

    times = json.loads((folder / "timeline.json").read_text())
    scenes = json.loads((folder / "story.json").read_text())["scenes"]
    mixed = decode(folder / "short.mp4")
    reports = []
    elapsed = 0.0
    for i, (scene, duration) in enumerate(zip(scenes, times)):
        if scene["line"]:
            voice = decode(folder / f"voice{i}.wav")
            expected = round((elapsed + SPEECH_OFFSET) * 16000)
            origin = max(0, expected - 3200)
            search = mixed[origin:expected + 3200 + len(voice)]
            centered = voice - voice.mean()
            peaks = signal.correlate(search, centered, "valid", method="fft")
            best = int(np.argmax(peaks))
            found = search[best:best + len(voice)]
            score = float(peaks[best] / max(np.linalg.norm(centered) *
                                         np.linalg.norm(found - found.mean()), 1e-10))
            offset = (origin + best - expected) / 16000
            reports.append({"scene": i, "offset_ms": round(offset * 1000, 2),
                            "correlation": round(score, 4), "pass": abs(offset) <= .08 and score >= .70})
        elapsed += duration
    print(json.dumps(reports, indent=2))
    return all(report["pass"] for report in reports)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    if sys.argv[2:] == ["--sync"]:
        sys.exit(0 if check_sync(directory) else 1)
    make_mix(directory)
