# Hardware and models

## Planning policy

The current Linux probe reads /proc/meminfo, cgroup v2 memory limits, CPU affinity, disk free space and nvidia-smi. NVIDIA CUDA is the initial GPU target; unsupported accelerators fall back to CPU. The thresholds are conservative engineering heuristics, not certified model requirements.

Setup rejects less than 6 GiB available RAM or 15 GiB free disk. The LLM budget is the maximum of available RAM minus 4 GiB and free VRAM minus 2 GiB.

| LLM candidate | Estimated budget | Free disk |
| --- | ---: | ---: |
| Qwen3 32B | 24 GiB | 45 GiB |
| Qwen3 14B | 12 GiB | 30 GiB |
| Qwen3 8B | 7 GiB | 22 GiB |
| Qwen3 4B | 4 GiB | 15 GiB |
| Qwen3 1.7B | Lower | 15 GiB |

These are candidate tags, not an exhaustive model ranking or a guarantee of inference success. Context length, quantization and runtime memory overhead must be measured.

## Voice order

| Candidate | Eligibility |
| --- | --- |
| Qwen3-TTS 1.7B CUDA | VRAM >=10 GiB, RAM >=10 GiB, disk >=25 GiB |
| Chatterbox Turbo CUDA | VRAM >=5 GiB, RAM >=8 GiB, disk >=20 GiB |
| Qwen3-TTS 0.6B CPU | RAM >=12 GiB, disk >=22 GiB |
| Chatterbox Nano CPU | RAM >=8 GiB |
| Kokoro CPU | Fallback |

Available memory is checked again before speech. Only installed engines can run. Voice quality and actual fit need a listening and inference benchmark. Chatterbox is archived research, not a maintained production service.

## Operational limits

The recommended render-worker count is currently advisory; it is not passed to the renderer. There is no Docker Compose setup, adaptive LLM retry, or measured hardware calibration yet. Serial execution is deliberate to reduce peak memory.
