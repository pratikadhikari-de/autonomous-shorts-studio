"""Audio timing, renderer adapters and independent media checks."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import wave

from animation import SPEECH_OFFSET
from creative import write_json
from hardware import ROOT, probe

LEMO = ROOT / "third_party/lemo-opuscar"
HYPERFRAMES = ROOT / "third_party/hyperframes/packages/cli/bin/hyperframes.mjs"
TOOLS = Path(os.environ.get("STUDIO_TOOLS_PYTHON", ROOT / ".venvs/tools/bin/python"))
FPS = 30


def runtime_env():
    cache = ROOT / ".cache"
    temp = cache / "tmp"
    temp.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("HF_HOME", str(cache / "huggingface"))
    env.setdefault("TMPDIR", str(temp))
    env.setdefault("HYPERFRAMES_CONFIG_DIR", str(cache / "hyperframes"))
    env.setdefault("HYPERFRAMES_NO_TELEMETRY", "1")
    env.setdefault("LEMO_ANGLE", "swiftshader")
    env.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    env["OMP_NUM_THREADS"] = "4"
    env["OPENBLAS_NUM_THREADS"] = "4"
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome:
        env.setdefault("HYPERFRAMES_BROWSER_PATH", chrome)
        env.setdefault("PLAYWRIGHT_CHROME", chrome)
    return env


def process_rss(pid):
    children = {}
    memory = {}
    for path in Path("/proc").glob("[0-9]*/status"):
        try:
            data = dict(line.split(":", 1) for line in path.read_text().splitlines() if ":" in line)
            process = int(data["Pid"])
            parent = int(data["PPid"])
            rss = int(data.get("VmRSS", "0").split()[0])
        except (OSError, KeyError, ValueError):
            continue
        children.setdefault(parent, []).append(process)
        memory[process] = rss
    active, total = [pid], 0
    while active:
        process = active.pop()
        total += memory.get(process, 0)
        active.extend(children.get(process, []))
    return total / 1024


def run_job(command, log, *, timeout=1200, env=None, cwd=None, allowed=(0,), measure=False):
    """Runs a child in a new process group so interruption reaches its workers."""
    start = time.monotonic()
    peak_rss = 0
    with log.open("w") as stream:
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True, env=env or runtime_env(), cwd=cwd)
        try:
            if not measure:
                code = process.wait(timeout=timeout)
            else:
                while True:
                    remaining = timeout - (time.monotonic() - start)
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    try:
                        code = process.wait(timeout=min(1, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        peak_rss = max(peak_rss, process_rss(process.pid))
                        if probe(quick=True)["ram_available_gib"] < 4:
                            raise RuntimeError("Host headroom dropped below 4 GiB during processing")
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            except ProcessLookupError:
                process.wait()
            raise
    if code not in allowed:
        raise RuntimeError(f"{Path(command[0]).name} exited with status {code}. See {log}")
    return {"exit_code": code, "seconds": round(time.monotonic() - start, 3),
            **({"peak_sampled_process_tree_rss_mib": round(peak_rss, 1) if peak_rss else None}
               if measure else {})}


def browser_job(command, log, *, cwd=None, timeout=1200, allowed=(0,)):
    env = runtime_env()
    # Chrome's SingletonSocket must fit Linux's Unix-socket path limit.
    # A short alias keeps both the browser profile and render scratch on the SSD.
    with tempfile.TemporaryDirectory(prefix="studio-", dir="/tmp") as alias:
        scratch = Path(alias) / "tmp"
        scratch.symlink_to(env["TMPDIR"], target_is_directory=True)
        env["TMPDIR"] = str(scratch)
        cpus = ",".join(str(cpu) for cpu in sorted(os.sched_getaffinity(0))[:8])
        return run_job(["taskset", "-c", cpus, *command], log, cwd=cwd,
                       env=env, timeout=timeout, allowed=allowed, measure=True)


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def wav_seconds(path):
    with wave.open(str(path), "rb") as wav:
        frames, rate = wav.getnframes(), wav.getframerate()
        if not frames or rate < 8000 or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError(f"Invalid mono PCM speech: {path}")
        audio = wav.readframes(frames)
        if len(audio) != frames * 2 or not any(audio):
            raise ValueError(f"Truncated or silent speech: {path}")
        return frames / rate


def audio_lengths(story, directory):
    return [wav_seconds(directory / f"voice{i}.wav") if scene["line"] else 0
            for i, scene in enumerate(story["scenes"])]


def timeline(story, lengths, target_seconds=None, *, redistribute_holds=False):
    times = []
    for scene, length in zip(story["scenes"], lengths):
        read_time = len("".join(scene["line"].split())) / 15 + 0.6
        times.append(max(2.4, read_time, length + SPEECH_OFFSET + 0.48))
    if story.get("style") == "generated":
        planned = [scene["seconds"] for scene in story["scenes"]]
        if target_seconds is not None and sum(planned) != target_seconds:
            raise ValueError("The local director's timeline differs from the requested duration")
        if any(minimum > hold for minimum, hold in zip(times, planned)):
            if not redistribute_holds:
                raise ValueError("Narration or captions exceed the local director's assigned scene times")
            minimum_frames = [math.ceil(max(3, seconds) * FPS) for seconds in times]
            remaining = sum(planned) * FPS - sum(minimum_frames)
            if remaining < 0:
                raise ValueError("Narration or captions exceed the total available running time")
            frames = minimum_frames.copy()
            for index, hold in enumerate(planned):
                extra = min(remaining, max(0, hold * FPS - frames[index]))
                frames[index] += extra
                remaining -= extra
            return [count / FPS for count in frames]
        return planned
    if target_seconds is not None:
        frames = [math.ceil(duration * FPS) for duration in times]
        extra = target_seconds * FPS - sum(frames)
        if extra < 0:
            raise ValueError(f"Narration and captions need {sum(frames) / FPS:.2f} seconds "
                             f"and cannot fit in {target_seconds} seconds")
        shares, remainder = divmod(extra, len(frames))
        return [(count + shares + (index < remainder)) / FPS for index, count in enumerate(frames)]
    if sum(times) < 15:
        extra = (15 - sum(times)) / len(times)
        times = [duration + extra for duration in times]
    times = [math.ceil(duration * FPS) / FPS for duration in times]
    if sum(times) > 45:
        raise ValueError("Measured dialogue and subtitle timing exceeds 45 seconds")
    return times


def speech_tempo(story, lengths, target_seconds, *, redistribute_holds=False):
    """Keep normal speech unless the requested running time needs a small speed adjustment."""
    for speed in (1, 1.04, 1.08, 1.12, 1.16, 1.20):
        adjusted = [length / speed + (0.03 if length and speed > 1 else 0) for length in lengths]
        try:
            timeline(story, adjusted, target_seconds, redistribute_holds=redistribute_holds)
            return speed
        except ValueError:
            if target_seconds is None or speed == 1.20:
                raise


def retime_voice(source, destination, speed, log):
    run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(source),
             "-af", f"atempo={speed}", "-c:a", "pcm_s16le", str(destination)], log, timeout=30)


def render(directory, renderer, workers, name="short.mp4", target_seconds=None):
    if probe(quick=True)["ram_available_gib"] < 6:
        raise RuntimeError("Rendering requires at least 6 GiB host RAM available")
    if not 1 <= workers <= 3:
        raise ValueError("Renderer workers must be between 1 and 3")
    result = directory / name
    pending = directory / (result.stem + ".pending.mp4")
    if renderer == "lemo":
        video = directory / "lemo-picture.mp4"
        stats = browser_job(["node", str(LEMO / "core/render/video.mjs"), str(directory),
                         "--fps", str(FPS), "--workers", str(workers), "--size", "1080x1920",
                         "--out", str(video)], directory / "render-lemo.log")
        run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(video),
                 "-i", str(directory / "mix.wav"), "-map", "0:v:0", "-map", "1:a:0",
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                 str(pending)], directory / "mux-lemo.log")
    else:
        encoder = ["--gpu"] if os.environ.get("STUDIO_GPU_ENCODING") == "1" else []
        stats = browser_job(["node", str(HYPERFRAMES), "render", "--output", str(pending),
                             "--fps", str(FPS), "--workers", str(workers), "--no-browser-gpu",
                             "--no-best-effort", *encoder],
                        directory / "render-hyperframes.log", cwd=directory)
    if not pending.is_file() or not pending.stat().st_size:
        raise RuntimeError("Renderer produced no playable file")
    if target_seconds is not None:
        exact = directory / (result.stem + ".exact.mp4")
        # Preserve the encoded picture and mux the original PCM to eliminate AAC padding.
        run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(pending),
                 "-i", str(directory / "mix.wav"), "-map", "0:v:0", "-map", "1:a:0",
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", str(target_seconds),
                 "-movflags", "+faststart", str(exact)], directory / "mux-exact.log", timeout=180)
        exact.replace(pending)
    pending.replace(result)
    return {"renderer": renderer, "workers": workers, **stats}


def verify(directory, times, video="short.mp4", target_seconds=None):
    path = directory / video
    result = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                             "-of", "json", str(path)], check=True, text=True,
                            capture_output=True, timeout=30)
    info = json.loads(result.stdout)
    picture = next((stream for stream in info["streams"] if stream["codec_type"] == "video"), {})
    sound = next((stream for stream in info["streams"] if stream["codec_type"] == "audio"), {})
    duration = float(info["format"]["duration"])
    if (picture.get("width"), picture.get("height"), picture.get("avg_frame_rate")) != (1080, 1920, "30/1"):
        raise ValueError("Unexpected video dimensions or frame rate")
    if not sound or abs(float(sound["duration"]) - float(picture["duration"])) > 0.15:
        raise ValueError("Missing or mistimed audio stream")
    if abs(duration - sum(times)) > 0.15 or not 15 <= duration <= 45.15:
        raise ValueError("Rendered duration differs from approved timeline")
    if target_seconds is not None:
        if int(picture.get("nb_frames", "0")) != target_seconds * FPS:
            raise ValueError(f"Expected exactly {target_seconds * FPS} video frames")
        if abs(duration - target_seconds) > 0.001:
            raise ValueError(f"Expected container duration {target_seconds}.000 seconds, found {duration}")
    run_job(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "4", "-i", str(path),
             "-map", "0:v", "-map", "0:a", "-f", "null", "-"], directory / "decode.log", timeout=180)
    for n, fraction in enumerate((0.08, 0.45, 0.82), 1):
        run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", str(duration * fraction),
                 "-i", str(path), "-frames:v", "1", "-threads", "1",
                 str(directory / f"frame-{n}.png")], directory / f"frame-{n}.log", timeout=30)
    write_json(directory / "ffprobe.json", info)
    return {"duration_seconds": duration, "video_frames": int(picture.get("nb_frames", "0")),
            "sha256": digest(path), "decoded": True}


def verify_asr(directory, story):
    model = os.environ.get("WHISPER_MODEL")
    if not model:
        return {"status": "BLOCKED", "reason": "Set WHISPER_MODEL to a local faster-whisper model directory"}
    # Read each intended dialogue window from the muxed MP4 so the check can detect placement errors.
    times = json.loads((directory / "timeline.json").read_text())
    actual = directory / "asr-audio"
    actual.mkdir(exist_ok=True)
    lines = []
    elapsed = 0.0
    for i, (scene, duration) in enumerate(zip(story["scenes"], times)):
        if scene["line"]:
            line = scene["line"]
            normalized = re.sub(r"\b([A-Za-z]+)-(\d{3,})\b", r"\1\2", line)
            lines.append({"id": f"voice{i}", "text": line, "asr": normalized})
            run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", str(elapsed),
                     "-i", str(directory / "short.mp4"), "-t", str(duration),
                     "-ac", "1", "-ar", "24000", str(actual / f"voice{i}.wav")],
                    actual / f"extract-{i}.log", timeout=30)
        elapsed += duration
    write_json(actual / "lines.json", lines)
    stats = run_job([str(TOOLS if TOOLS.exists() else sys.executable),
                     str(LEMO / "core/tts/asr_check.py"), str(actual / "lines.json"),
                     str(actual), "--model", model, "--lang", "en"],
                    directory / "asr.log", timeout=360, allowed=(0, 1, 2))
    return {"status": {0: "PASS", 1: "PARTIAL", 2: "BLOCKED"}[stats["exit_code"]], **stats}


def mix(directory):
    run_job([str(TOOLS if TOOLS.exists() else sys.executable), str(ROOT / "soundtrack.py"),
             str(directory)], directory / "mix.log", timeout=120)


def export_captions(directory, story, times):
    cues = []
    elapsed = 0.0
    for scene, duration in zip(story["scenes"], times):
        if scene["line"]:
            cues.append({"t0": elapsed, "t1": elapsed + duration, "text": scene["line"]})
        elapsed += duration
    write_json(directory / "captions.json", cues)
    run_job([sys.executable, str(LEMO / "core/render/srt.py"), str(directory / "captions.json"),
             str(directory / "captions.srt")], directory / "captions.log", timeout=30)


def review_board(directory, times):
    elapsed = 0.0
    thumbs = directory / "review-frames"
    thumbs.mkdir(exist_ok=True)
    for stale in thumbs.glob("*.jpg"):
        stale.unlink()
    for i, duration in enumerate(times):
        for j, fraction in enumerate((.15, .5, .85)):
            n = i * 3 + j
            run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", str(elapsed + duration * fraction),
                     "-i", str(directory / "short.mp4"), "-vf", "scale=180:320", "-frames:v", "1",
                     "-update", "1", str(thumbs / f"{n:02}.jpg")], thumbs / f"{n:02}.log", timeout=30)
        elapsed += duration
    rows = len(times)
    run_job(["ffmpeg", "-nostdin", "-y", "-v", "error", "-framerate", "1",
             "-i", str(thumbs / "%02d.jpg"), "-vf", f"tile=3x{rows}", "-frames:v", "1",
             "-update", "1", str(directory / "review-board.jpg")], directory / "review-board.log", timeout=30)


def verify_readability(directory):
    stats = browser_job(["node", str(LEMO / "core/render/readcheck.mjs"), str(directory),
                         "--size", "1080x1920", "--step", ".1", "--pad", ".45"],
                        directory / "readability.log", allowed=(0, 1, 2), timeout=180)
    return {"status": {0: "PASS", 1: "FAIL", 2: "BLOCKED"}[stats["exit_code"]], **stats}


def verify_sync(directory):
    log = directory / "sync.log"
    stats = run_job([str(TOOLS if TOOLS.exists() else sys.executable), str(ROOT / "soundtrack.py"),
                     str(directory), "--sync"], log, timeout=120, allowed=(0, 1))
    return {"status": {0: "PASS", 1: "FAIL"}[stats["exit_code"]], **stats,
            "lines": json.loads(log.read_text())}
