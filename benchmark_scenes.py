"""Compare raw SVG and typed scene generation. Inference and rendering are separate jobs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from benchmark_llm import runner_rss
from creative import api, choose_model, request_json, unload, write_json
from director import ART
from generated_art import composition, validate_visual
from scene_contract import TYPED, GUIDANCE, compile_scene
from media import HYPERFRAMES, LEMO, browser_job, run_job

BRIEFS = (
    "An office robot panics as a coffee mug tips over beside a laptop.",
    "A banana slips on a banana peel and tries to look dignified.",
    "A toaster proudly launches a slice of toast into the air.",
    "A monarch butterfly opens its orange and black wings above a flower.",
    "A tiny astronaut bounces across a moon crater holding a flag.",
    "A surprised cat chases a rolling ball across a living room.",
    "A traffic light turns green as a little car starts moving.",
    "A clock grows hands and waves goodbye to a late employee.",
    "A frustrated chef flips a pancake high above a frying pan.",
    "A confused fish in a bowl watches a submarine cruise past the window.",
)
SVG_GUIDANCE = (
    "Return static SVG rooted in svg with viewBox='0 0 600 850', plus motions JSON. "
    "Use rect, circle, ellipse, path, polygon, polyline, line, g, linearGradient, radialGradient, stop, defs. "
    "No CSS, scripts, external resources, use, xlink or animateTransform. Use unique simple IDs. "
    "Use internal url(#id) paints only. Motion targets existing shapes/groups; use x/y/rotate/scale/opacity "
    "and once/sway/pulse, with distinct start and end."
)
CONTEXT = 8192
TOKENS = 3200
RETRIES = 3
FPS = 12
SECONDS = 3
SAMPLING = {"temperature": .6, "top_k": 20, "top_p": .95, "repeat_penalty": 1.0}
TIMEOUT = 900


def gpu_used_mib():
    try:
        rows = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True, timeout=3).splitlines()
        return [int(row) for row in rows]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def sample_call(model, prompt, schema, seed, response_path, measurements):
    start = time.monotonic()
    vram = allocated = rss = 0
    gpu_peak = gpu_used_mib()
    measurements["device_vram_before_mib"] = gpu_peak or None
    with (response_path.with_suffix(".ndjson").open("w", buffering=1) as stream,
          ThreadPoolExecutor(max_workers=1) as pool):
        future = pool.submit(request_json, model, prompt, schema, CONTEXT, seed, TOKENS,
                             sampling=SAMPLING, timeout=TIMEOUT,
                             record_chunk=lambda chunk: print(json.dumps(chunk), file=stream),
                             record_response=lambda response: write_json(response_path, response))
        while not future.done():
            try:
                for item in api("ps")["models"]:
                    if model in (item.get("name"), item.get("model")):
                        vram = max(vram, item.get("size_vram", 0))
                        allocated = max(allocated, item.get("size", 0))
                rss = max(rss, runner_rss())
            except (OSError, RuntimeError, ValueError):
                pass
            gpu = gpu_used_mib()
            if gpu:
                gpu_peak = list(map(max, zip(gpu_peak, gpu))) if gpu_peak else gpu
            time.sleep(.8)
        measurements.update(wall_seconds=round(time.monotonic()-start, 3),
                            sampled_runner_rss_mib=round(rss, 1) if rss else None,
                            sampled_device_peak_vram_mib=gpu_peak or None)
        try:
            data, metrics = future.result()
            measurements["ollama"] = metrics
            return data
        finally:
            if "ollama" not in measurements and response_path.is_file():
                raw = json.loads(response_path.read_text())
                measurements["ollama"] = {key: value for key, value in raw.items()
                                          if key.endswith(("_duration", "_count")) or key == "done_reason"}
            metrics = measurements.get("ollama", {})
            vram = max(vram, metrics.get("gpu_bytes", 0))
            allocated = max(allocated, metrics.get("model_bytes", 0))
            measurements.update(sampled_ollama_vram_bytes=vram,
                                sampled_ollama_allocation_bytes=allocated,
                                ollama_allocation_gpu_percent=round(100*vram/allocated, 1) if allocated else None)


def generate(root, models, briefs=BRIEFS, *, max_attempts=RETRIES):
    root.mkdir(parents=True, exist_ok=True)
    tags = {row["name"]:row for row in api("tags")["models"]}
    settings = {"models":models,"digests":{tag:tags.get(tag,{}).get("digest") for tag in models},
                "briefs":briefs,"context":CONTEXT,"tokens":TOKENS,"attempts":max_attempts,
                "ollama_version":api("version")["version"], "fps":FPS, "seconds":SECONDS,
                "sampling":SAMPLING, "timeout_seconds":TIMEOUT, "renderer":"hyperframes",
                "contracts":{"svg":ART,"typed":TYPED}, "guidance":{"svg":SVG_GUIDANCE,"typed":GUIDANCE}}
    config = root/"experiment.json"
    if config.exists() and json.loads(config.read_text()) != json.loads(json.dumps(settings)):
        raise ValueError("Benchmark configuration changed; use a new directory")
    write_json(config, settings)
    if api("ps")["models"]:
        raise RuntimeError("Benchmark needs an idle dedicated Ollama service")
    for model in models:
        folder = root/re.sub(r"[^a-zA-Z0-9._-]", "_", model)
        folder.mkdir(exist_ok=True)
        try:
            choose_model(model,CONTEXT,role="scene")
        except (OSError,RuntimeError,ValueError) as error:
            write_json(folder/"model.json",{"model":model,"status":"BLOCKED","reason":str(error)})
            continue
        model_report = {"model":model, "digest":tags[model].get("digest"), "status":"ELIGIBLE",
                        "details":api("show", {"model":model}).get("details", {})}
        write_json(folder/"model.json", model_report)
        try:
            for contract in ("svg","typed"):
                schema = TYPED if contract == "typed" else ART
                for i, brief in enumerate(briefs,1):
                    trial = folder/contract/f"{i:02d}"
                    trial.mkdir(parents=True,exist_ok=True)
                    report = trial/"result.json"
                    if report.exists():
                        continue
                    recorded = trial/"attempts.json"
                    attempts = json.loads(recorded.read_text()) if recorded.exists() else []
                    for attempt in range(len(attempts)+1,max_attempts+1):
                        if attempts and attempts[-1]["status"] == "VALID":
                            break
                        feedback = ("Previous response rejected: " + attempts[-1]["reason"]
                                    + ". Return a complete corrected result.") if attempts else ""
                        prompt = (f"Illustrate a three-second vertical comedy shot: {brief}. "
                                  "Use a specific foreground subject and environment; no words inside the picture. "
                                  "Animate a meaningful subject, not just the background. "
                                  + (GUIDANCE if contract=="typed" else SVG_GUIDANCE) + " " + feedback)
                        start = time.monotonic()
                        metrics = {}
                        evidence = trial / f"attempt-{attempt}-{time.time_ns()}"
                        evidence.mkdir()
                        seed = i*100+attempt
                        write_json(evidence/"request.json", {"prompt":prompt, "schema":schema, "seed":seed})
                        try:
                            data = sample_call(model,prompt,schema,seed,evidence/"response.json",metrics)
                            visual = compile_scene(data) if contract=="typed" else data
                            validate_visual(visual)
                            write_json(trial/"visual.json",visual)
                            attempts.append({"attempt":attempt,"status":"VALID","evidence":evidence.name,**metrics})
                            break
                        except (OSError,RuntimeError,ValueError,TypeError,KeyError,AttributeError) as error:
                            attempts.append({"attempt":attempt,"status":"REJECTED","reason":str(error),
                                             "evidence":evidence.name,
                                             "wall_seconds":round(time.monotonic()-start,3), **metrics})
                        finally:
                            write_json(recorded,attempts)
                    status = "VALID" if attempts[-1]["status"]=="VALID" else "FAIL"
                    write_json(report,{"model":model,"digest":tags[model].get("digest"),"contract":contract,
                                       "quantization":model_report["details"].get("quantization_level"),
                                       "brief":brief,"generation":status,"attempts":attempts,"render":"PENDING"})
                    print(model,contract,i,status,flush=True)
        finally:
            started = time.monotonic()
            try:
                unload(model)
                model_report.update(unload="PASS", runner_rss_after_mib=runner_rss(),
                                    device_vram_after_mib=gpu_used_mib() or None)
            except (OSError, RuntimeError, ValueError) as error:
                model_report.update(unload="FAIL", unload_error=str(error))
                raise
            finally:
                model_report["unload_seconds"] = round(time.monotonic() - started, 3)
                write_json(folder/"model.json", model_report)


def inspect_video(video, folder):
    raw = subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(video)],timeout=30)
    info = json.loads(raw)["streams"][0]
    if (info["width"],info["height"],info["avg_frame_rate"],int(info["nb_frames"]))!=(1080,1920,"12/1",FPS*SECONDS):
        raise ValueError("Unexpected frame count or geometry")
    run_job(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],folder/"decode.log",timeout=60)
    # Detect obvious blank/static output, not aesthetic quality or correct semantics.
    pixels = subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-vf",
               "fps=4,scale=96:170,format=gray","-f","rawvideo","-"],timeout=60)
    stride = 96*170
    frames = [pixels[i:i+stride] for i in range(0,len(pixels),stride) if len(pixels[i:i+stride])==stride]
    if len(frames)<2:
        raise ValueError("Insufficient decoded samples")
    contrast = max(max(frame)-min(frame) for frame in frames)
    movement = max(sum(abs(a-b) for a,b in zip(frames[0],frame))/stride for frame in frames[1:])
    if contrast < 12 or movement < .35:
        raise ValueError(f"Blank or nearly static shot: contrast={contrast}, movement={movement:.3f}")
    for i, t in enumerate((.3,1.5,2.7),1):
        run_job(["ffmpeg","-nostdin","-y","-v","error","-ss",str(t),"-i",str(video),"-frames:v","1",
                 "-threads","1",str(folder/f"frame-{i}.png")],folder/f"frame-{i}.log",timeout=30)
    run_job([sys.executable, str(LEMO/"core/render/sheet.py"), str(folder/"contact-sheet.jpg"),
             *(str(folder/f"frame-{i}.png") for i in range(1,4)), "--cols", "3", "--w", "260"],
            folder/"contact-sheet.log", timeout=30)
    return {"frames":FPS*SECONDS,"contrast":contrast,"sampled_luma_motion":round(movement,3)}


def render(root):
    for report in sorted(root.glob("*/*/*/result.json")):
        result = json.loads(report.read_text())
        folder = report.parent
        if result["generation"]!="VALID" or result.get("render")=="PASS":
            continue
        try:
            visual = json.loads((folder/"visual.json").read_text())
            story = {"title":"Scene benchmark","direction":{"background":"#192033","text_color":"#ffffff",
                     "accent":"#ffaa55","caption_background":"#192033"},
                     "scenes":[{"label":"","line":"","visual":visual}]}
            (folder/"index.html").write_text(composition(story,[float(SECONDS)],[0],False))
            shutil.copyfile(Path("node_modules/gsap/dist/gsap.min.js"),folder/"gsap.min.js")
            video = folder/"shot.mp4"
            stats = browser_job(["node", str(HYPERFRAMES), "render", "--output", str(video.resolve()),
                                 "--fps", str(FPS), "--workers", "1", "--no-browser-gpu", "--no-best-effort"],
                                folder/"render.log", cwd=folder.resolve(), timeout=180)
            result.update(render="PASS", renderer="hyperframes",
                          media=inspect_video(video,folder), render_metrics=stats)
        except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError) as error:
            result.update(render="FAIL",render_error=str(error))
        write_json(report,result)
        print(folder,result["render"],flush=True)
    summarize(root)


def summarize(root):
    settings = json.loads((root/"experiment.json").read_text())
    rows = []
    with (root/"scorecard.csv").open("w",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["model","contract","brief","generation","attempts","render","shot","human_quality_0_to_100"])
        for model in settings["models"]:
            folder=root/re.sub(r"[^a-zA-Z0-9._-]","_",model)
            status=json.loads((folder/"model.json").read_text()) if (folder/"model.json").exists() else {}
            for contract in ("svg","typed"):
                reports=[json.loads(p.read_text()) for p in sorted((folder/contract).glob("*/result.json"))]
                rows.append({"model":model,"contract":contract,"trials":len(reports),
                             "first_attempt_valid":sum(r["generation"]=="VALID" and len(r["attempts"])==1 for r in reports),
                             "valid":sum(r["generation"]=="VALID" for r in reports),
                             "rendered":sum(r["render"]=="PASS" for r in reports),
                             "status":status.get("status","PENDING")})
                for report in sorted((folder/contract).glob("*/result.json")):
                    r=json.loads(report.read_text())
                    writer.writerow([model,contract,r["brief"],r["generation"],len(r["attempts"]),r["render"],
                                     str(report.parent/"shot.mp4") if r["render"]=="PASS" else "",""])
    write_json(root/"summary.json",rows)
    print(json.dumps(rows,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=["generate","render","summarize"])
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--models",nargs="+",default=["qwen3:8b","qwen3.8:27b","qwen3-coder:30b"])
    p.add_argument("--briefs",type=int,choices=range(1,len(BRIEFS)+1),default=len(BRIEFS))
    p.add_argument("--attempts",type=int,choices=range(1,RETRIES+1),default=RETRIES)
    a=p.parse_args()
    if a.stage=="generate":
        generate(a.output,a.models,BRIEFS[:a.briefs],max_attempts=a.attempts)
    elif a.stage=="render":
        render(a.output)
    else:
        summarize(a.output)
