"""Repeat the same structured comedy prompt and measure this host's Ollama runner."""
import argparse
import concurrent.futures
import os
from pathlib import Path
import time

from creative import api, choose_model, fields, request_json, unload, write_json
from hardware import probe


def runner_rss():
    total = 0
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            args = entry.read_bytes().split(b"\0")
            executable = args[0].rsplit(b"/", 1)[-1]
            if (executable == b"llama-server"
                    or (len(args) > 1 and executable == b"ollama" and args[1] == b"runner")):
                status = entry.with_name("status").read_text()
                total += next(int(line.split()[1]) for line in status.splitlines()
                              if line.startswith("VmRSS:"))
        except (OSError, StopIteration):
            continue
    return total / 1024


def benchmark(model, context, repeats):
    choose_model(model, context)
    if api("ps")["models"]:
        raise RuntimeError("Wait for the current Ollama inference session to finish")
    prompt = ("Write an original two-line joke about a robot working at a lost-and-found. "
              "Use one concrete visual detail and a punchline that changes the meaning of the setup.")
    schema = fields(setup={"type": "string"}, punchline={"type": "string"})
    for run in range(repeats):
        start = time.monotonic()
        peak_rss = peak_vram = peak_size = 0
        low_ram = probe(quick=True)["ram_available_gib"]
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                job = pool.submit(request_json, model, prompt, schema, context, run + 400)
                while not job.done():
                    peak_rss = max(peak_rss, runner_rss())
                    running = api("ps")["models"]
                    peak_vram = max(peak_vram, *(item["size_vram"] for item in running), 0)
                    peak_size = max(peak_size, *(item["size"] for item in running), 0)
                    low_ram = min(low_ram, probe(quick=True)["ram_available_gib"])
                    time.sleep(0.35)
                result, metrics = job.result()
                peak_rss = max(peak_rss, runner_rss())
        finally:
            unload(model)
        yield {"run": run + 1, "seconds": time.monotonic() - start, "peak_runner_rss_mib": peak_rss or None,
               "peak_ollama_allocation_bytes": peak_size,
               "peak_ollama_vram_bytes": peak_vram, "lowest_available_ram_gib": low_ram,
               "runner_rss_after_mib": runner_rss(), "unloaded": True, "output": result, "ollama": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+")
    parser.add_argument("--context", type=int, default=4096)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("output/benchmarks"))
    args = parser.parse_args()
    folder = args.output
    folder.mkdir(parents=True, exist_ok=True)
    for model in args.models:
        result = {"model": model, "context": args.context, "runs": [],
                  "require_gpu": os.environ.get("STUDIO_REQUIRE_GPU") == "1",
                  "installed": api("show", {"model": model}).get("details", {})}
        path = folder / f"{model.replace(':', '-')}-{args.context}.json"
        try:
            for run in benchmark(model, args.context, args.repeats):
                result["runs"].append(run)
                write_json(path, result)
        except (OSError, RuntimeError, ValueError) as error:
            result["error"] = str(error)
        write_json(path, result)
        print(path, flush=True)
