"""Machine-readable record of the host and installed local runtimes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess

from hardware import ROOT, probe


def command(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=12)
        return {"ok": result.returncode == 0, "output": (result.stdout or result.stderr).strip()}
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": False, "output": str(error)}


def report():
    hardware = probe()
    cpu = command("lscpu", "--json")
    if cpu["ok"]:
        hardware["cpu"] = {field["field"].rstrip(":"): field["data"]
                           for field in json.loads(cpu["output"])["lscpu"]
                           if field["field"].rstrip(":") in
                           ("Architecture", "Model name", "CPU(s)", "Core(s) per socket", "Socket(s)")}
    for filename, key in (("/etc/os-release", "os"), ("/proc/swaps", "swap"),
                          ("/proc/driver/nvidia/version", "nvidia_kernel_driver"),
                          ("/proc/self/cgroup", "cgroup")):
        path = Path(filename)
        hardware[key] = path.read_text().strip() if path.exists() else None
    hardware["gpu_pci"] = [line for line in command("lspci", "-nnk")["output"].splitlines()
                           if any(category in line for category in ("VGA", "3D controller", "Display"))]
    hardware["nvidia_pci_inventory"] = [next((line for line in file.read_text().splitlines()
                                               if line.startswith("Model:")), "")
                                         for file in Path("/proc/driver/nvidia/gpus").glob("*/information")]
    hardware["nvidia_runtime"] = command("nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free",
                                        "--format=csv")
    hardware["cuda_toolkit"] = command("nvcc", "--version")
    hardware["rocm_tool"] = shutil.which("rocminfo")
    hardware["workspace_mount"] = command("findmnt", "--json", "--target", str(ROOT),
                                          "--output", "SOURCE,FSTYPE,TARGET")
    hardware["disks"] = command("lsblk", "--json", "--nodeps", "--output", "NAME,ROTA,SIZE,TRAN")
    hardware["tmp_free_bytes"] = shutil.disk_usage("/tmp").free
    hardware["cache_free_bytes"] = shutil.disk_usage(ROOT / ".cache").free if (ROOT / ".cache").is_dir() else None
    hardware["scope"] = "container" if Path("/.dockerenv").exists() else "host"
    hardware["versions"] = {name: command(name, flag) for name, flag in
                            (("python", "--version"), ("python3.11", "--version"),
                             ("node", "--version"), ("bun", "--version"), ("ffmpeg", "-version"),
                             ("ollama", "--version"), ("docker", "--version"), ("google-chrome", "--version"))}
    hardware["local_models"] = command("ollama", "list")
    hardware["loaded_models"] = command("ollama", "ps")
    hardware["docker_runtimes"] = command("docker", "info", "--format", "{{range $key,$value := .Runtimes}}{{$key}} {{end}}")
    return {"captured_utc": datetime.now(timezone.utc).isoformat(), "hardware": hardware}
