# Hardware and models

## This workstation

| Component | 9 December 2026 Docker migration preflight |
| --- | --- |
| Host | Ubuntu 22.04.5 LTS, x86-64, Intel Core i7-13650HX, 14 physical cores, 20 threads |
| System memory | 62.46 GiB total, about 47 GiB available before the builds, 31 GiB swap with about 1 MiB used |
| GPU | RTX 4070 Laptop GPU, NVIDIA driver 595.112.07, 8,188 MiB total and 7,794 MiB free before inference. The offline hardware container independently reported the device through CDI. |
| Docker | Rootless Docker 29.10.0, cgroups v2, overlayfs. The daemon reports no CPU quota or cpuset support. |
| Root filesystem | NVMe ext4 with about 51 GiB free before the builds. Docker uses `/home/pratik/.local/share/docker` on this filesystem. |
| Workspace filesystem | Separate NVMe ext4, about 612 GiB free. Persistent data and scratch stay here. |
| Existing weights | 44 GiB of Ollama blobs and manifests on the workspace SSD, 7.6 GiB in the Hugging Face cache, and about 605 MiB in the separate Whisper Base and Small directories. |
| Existing Docker storage | The daemon reported 127.5 GB of images, 3.559 GB of containers, 32.07 GB of volumes and 30.35 GB of build cache. These categories may share layers. |

The current capture is under `output/local-verification-20261209/`. `host-during-benchmark.json` records CPU, host RAM, mounts, available disk and live NVIDIA readings. `docker-storage.json` records the daemon configuration, with host and model-cache inventories beside it. `output/hardware-container.json` records the resources visible inside the container.

## Earlier host baseline

The machine-readable report is stored at `output/hardware-capabilities.json`. The workspace is on an ext4 NVMe volume. The host preflight measured 62.46 GiB total RAM, 19.42 GiB available at baseline, and 657.24 GiB free on the workspace volume. The 32 GiB swapfile already held about 19.7 GiB. Free RAM fluctuated with other host applications. The root filesystem had about 1 GiB free, so asset caches and renderer scratch use the workspace.

| Component | Observed |
| --- | --- |
| Operating system | Ubuntu 22.04.5 LTS, x86-64 |
| CPU | Intel Core i7-13650HX, 14 physical cores, 20 threads |
| GPU | GeForce RTX 4070 Laptop GPU. Driver module 595.99.02 and NVML 595.112 did not match. NVML could not read live VRAM. |
| CUDA | System toolkit 11.5. GPU inference remains blocked by the driver mismatch. |
| Runtime | Python 3.10.12 shell, Python 3.11 isolated workers, Node 24.21.0, workspace Bun 1.4.4, FFmpeg 4.4.2, Ollama 0.40.13 |
| Docker | Rootless Docker 29.10, runc, no NVIDIA runtime. Verified 512 MiB memory, 64 PID limit and no external network. The daemon rejected CPU quota. |

## LLM trials

The fixed prompt requested a two-line lost-and-found joke as JSON. Quantizations below come from Ollama's installed model metadata. Each completed run used a 4,096-token context and CPU execution, with explicit unload verified using the process API. Measurement files are in `output/benchmarks/`.

| Model | Quantization | Result |
| --- | --- | --- |
| Qwen3 8B | Q4_K_M | Two valid joke objects, 78.0 s and 64.7 s on a busy host. Selected for the demo storyboards. |
| Llama 3.2 3B | Q4_K_M | Two valid joke objects, 34.8 s and 32.5 s. One punchline worked as a character gag and one lacked a clear payoff. Available by explicit model choice. |
| Qwen3.8 27B | Q4_K_M | The first run was blocked by the 24.0 GiB RAM headroom requirement. |
| Qwen3-Coder 30B | Q4_K_M | The first run was blocked by a 24.9 GiB requirement. The coding focus gives it lower priority for this evaluation. |

Qwen3 8B produced the first evaluated storyboard in approximately 9.8 minutes when the host was busy. The Ollama process table reported a 5.9 GB CPU allocation. The initial benchmark missed the external `llama-server` process by name. A subsequent process inspection measured about 5.71 GiB RSS for that process. The benchmark helper now matches both runner executable names.

Alternative instruction-focused candidates include [Ministral 3 8B Q4_K_M](https://ollama.com/library/ministral-3%3A8b), [Mistral Small 3.2 24B Q4_K_M](https://ollama.com/library/mistral-small3.2/tags) and [Gemma 4 E4B](https://ollama.com/library/gemma4/tags). Larger contexts and higher precision increase the memory budget. The selected 4,096-token context covers the current storyboard schema, scoring and limited recent history.

## Speech

Kokoro 82M CPU ran twice on the baseline script. Worker peak RSS was 1,045 MiB and 1,018 MiB. Loading took 19.0 s and 17.5 s on the busy host. Four lines took 33.8 s and 20.2 s. The studio records the worker's exit and WAV checksums before video compilation. Kokoro uses two built-in presets and action-specific delivery speed.

```bash
python benchmark_llm.py qwen3:8b llama3.2:3b
python benchmark_llm.py --context 2048 qwen3:8b ministral-3:8b
python benchmark_voices.py kokoro qwen-small qwen-large qwen-design nano turbo
```

The listening benchmark uses ten shared lines with randomized labels. Keep `answer-key.json` closed while judging naturalness, emotion, pronunciation, character consistency and comic timing. Each take records loading, inference, peak worker RAM, peak allocated VRAM and worker release. No subjective listening score has been assigned by the project owner.

## Role-specific model policy

The inference service memory limit is sized on the host before Docker startup; the HTTP client limit is not the LLM limit. Installed tags are checked against an estimated RAM budget, and reviewers must advertise vision. The writing baseline remains Qwen3 8B; larger scene and review candidates are hypotheses until evaluated. A local ranking file may override the candidate order only for matching installed model digests with at least ten successful trials. See [model evaluation](model-evaluation.md).

## Container-only revision

The host shell now performs only Docker and capacity preflight; model and media runtimes are baked into images. Existing model weights may be reused as data. The container hardware report is output/hardware-container.json and describes its own cgroup view, not a new independent measurement of the host. The historical benchmark numbers above are unchanged. See [Docker production](docker-gpu.md) for current commands.

## API-first resource policy

Local LLM fit no longer restricts the default creative intelligence. The gateway is capped at 2 GiB and the writer at 1 GiB, with serial media workers sized by the API preflight. These are configured caps, not measured usage. Kokoro 82M and CPU rendering avoid CUDA and heavyweight speech images by default; optional Qwen3-TTS needs a compatible GPU. See [API-first guide](omniroute.md).
