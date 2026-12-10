# Development log

## 9 December 2026 — current decision

**No-go for autonomous production. Development is stopped.** The acceptance criterion was a complete video from a topic and duration, with the local models making the editorial and visual decisions and reviewing the finished result. The workstation ran GPU inference, speech synthesis and rendering successfully in isolation. The topic-only workflow failed before it could render its first scene.

## Workstation and verified limits

| Component | Measured configuration and implications |
| --- | --- |
| Operating system | Ubuntu 22.04.5 LTS, x86-64, kernel `6.8.0-149-generic`. |
| CPU | Intel Core i7-13650HX, 14 physical cores, 20 logical CPUs. Chromium captures the vector scenes on the CPU. |
| System RAM | 62.46 GiB usable. The early baseline had 19.42 GiB available with about 19.7 GiB already in swap. The closeout snapshot had approximately 53 GiB available and no swap in use. These are point-in-time figures. |
| GPU | NVIDIA GeForce RTX 4070 Laptop GPU. `nvidia-smi` reported 8,188 MiB total and 7,794 MiB free during the successful Docker probe. The GPU budget supports one measured inference stage at a time. |
| Driver and CUDA | NVIDIA kernel module and NVML both on `595.112.07` after reboot. PyTorch `2.8.0+cu128` verified a CUDA tensor calculation inside Docker. FFmpeg verified NVIDIA H.264 encoding through NVENC. |
| Storage | ext4 NVMe workspace with about 640 GiB free at closeout. The root filesystem and `/tmp` had about 20 GiB free. Keep model weights, outputs and render scratch on the workspace volume when possible. |
| Isolation | Rootless Docker 29.10, runc and NVIDIA CDI. The offline verifier confirmed its 512 MiB memory cap, 64-process cap and isolated network. The daemon rejected the configured CPU quota. |

### GPU incident and recovery

1. A December 7 driver update installed `595.112.07` while the running kernel still used `595.99.02`. Both host NVML and the NVIDIA container toolkit failed. Rebooting loaded the matching module and restored the host GPU probe.
2. Rootless Docker then selected a stale per-user CDI file pointing to driver `595.71.05`. Moving that file aside let Docker use the regenerated system CDI specification. The same offline container probe passed. The old file was preserved as `~/.config/cdi/nvidia.yaml.pre-driver-refresh.bak`.

The earlier hardware capture is in `output/hardware-capabilities.json`. The user-facing incident log is `~/Desktop/studio-gpu-troubleshooting.log`.

## Model trials and selection

The writing benchmark used the same short structured prompt twice per model, with a 4,096-token context and model unloading between trials. Wall time includes loading and varies with the cache and host load. GPU allocation is reported by Ollama. Runner RSS describes system RAM and can include file-backed model pages.

| Model | Observed on this machine | Why it was used |
| --- | --- | --- |
| Qwen3 8B, Q4_K_M | 5.20 GiB fully offloaded. Trials took 109.3 s and 4.8 s. Peak runner RSS was about 5.25 GiB. | Chosen for the storyboard and director tests because it fit entirely on the GPU and completed the structured writing benchmark. |
| Llama 3.2 3B, Q4_K_M | 2.39 GiB fully offloaded. Trials took 8.7 s and 4.2 s. Peak runner RSS was about 2.28 GiB. | Fastest tested writing candidate. The measured task was short structured writing. Visual generation was outside its test. |
| Qwen3.8 27B, Q4_K_M | 5.56 GiB GPU allocation out of 17.13 GiB reported allocation. Trials took 173.5 s and 81.5 s. Peak runner RSS was about 16.1 GiB. | Tested whether heavier local inference was feasible. Its measured run used partial offload. It was configured as the prospective visual reviewer in the autonomous test, which ended before review. |
| Kokoro 82M | CPU baseline. Peak worker RSS was 1,018–1,045 MiB. | Established that local speech and timing worked before GPU inference was available. |
| Qwen3-TTS CustomVoice 0.6B | CUDA. Two shared sample lines took 18.2 s including loading. Peak reserved VRAM was 2.19 GiB. | Compared as the lower-memory speech option. |
| Qwen3-TTS CustomVoice 1.7B | CUDA. The same two lines took 23.6 s. The eight-line supervised narration took 77.9 s and peaked at 4.13 GiB reserved VRAM. | Chosen for the supervised demo because it fit on the GPU and supports delivery instructions. The comparison measured feasibility and speed. |
| Faster Whisper Base and Small English | Local transcript checks on the final MP4. Small matched seven lines exactly. Base matched the final line and disagreed on two phrases Small matched. | Used to cross-check speech intelligibility. The strict single-model transcript gate remained partial. |

Qwen3-Coder 30B was installed. Its early CPU check stopped at the memory-headroom gate. There is no measured result here for its scene-generation quality. Visual-generation, voice-quality and autonomous success are separate metrics from the short writing benchmark. Raw measurements are in `output/benchmarks/docker-gpu/`.

## Production evidence and failure analysis

**Supervised Docker demo.** Episode `output/14d6a44030a286b454e5/` contains a 45.000-second, 1080 × 1920 clip at 30 FPS. Qwen3 wrote the narration against an assistant-supplied brief. The assistant chose the models, authored the butterfly illustrations and motion, and handled final timing and export. Local speech, offline rendering, NVENC, decode, caption readability and audio alignment passed. This establishes that the execution pipeline can run the relevant stages on this workstation.

**Topic-only autonomous test.** The input was “Life cycle of a butterfly, from birth to death” and a duration of 45 seconds. Qwen3 8B produced a plan. The first shot then failed the allowed vector contract on three successive attempts.

| Attempt | Exact blocker |
| --- | --- |
| 1 | The model emitted SVG `animateTransform`. The renderer contract allowed static SVG plus separately described motion. |
| 2 | The generated SVG used an unbound `xlink` prefix and failed XML parsing. |
| 3 | The retry again emitted unsupported `animateTransform`. |

The GPU allocation in the failed test was the same 5.20 GiB full offload measured in the benchmark. The logged model calls took about 101 seconds. Ollama unloaded afterward and the test containers stopped. The run reached planning and vector generation. Speech, rendering and the final visual review remained untested for this run. The observed blocker was the reliability of the model-to-renderer interface within the allowed retries. This experiment provides no autonomous result to ship.

Local evidence is preserved at `output/creative/local-director-butterfly-45/`, including `plan-1.json`, all three rejected scene files and `inference.json`.

## What could be evaluated if the project is reopened

- **Test a typed scene interface before a full video.** Let the model choose geometry, palette, composition, timing and motion through bounded JSON fields. Compile that data into renderer artifacts. Require several different topic-only shots to render within a fixed retry budget before spending time on narration or a long export.
- **Compare that path with a wider, safe SVG contract.** Evaluate whether accepting vetted SVG animation primitives would remove the observed blocker. Keep network references, scripts and unrestricted browser execution out of model-authored assets.
- **Compare models on scene correctness.** Repeat the same prompts across the tested 8B and 27B choices and an eligible coding model. Score parse success, motion validity, fidelity to the brief, repair rate, wall time and peak VRAM. The 27B model's partial offload raises latency. Larger models are worth keeping only if the visual task demonstrates a reliability gain.
- **Use a firm end-to-end gate.** Freeze the renderer and retry budget before a topic-only run. Require a playable clip with local-model-authored visuals and narration, independent media checks, and a recorded local visual-review decision based on rendered frames. Treat manual scene substitution or repair as a supervised test. Keep development paused if the agreed gate fails.

These are design options and acceptance criteria for a future decision. The project remains stopped.

## Corrective branch update

The remote review fixes the software defects without changing any upstream pins. No new workstation trial has been performed. See [model evaluation](model-evaluation.md) for role-specific candidates and [verification](verification.md) for the regression evidence. The no-go decision is not overturned.

## Approved container-only corrective experiment

The owner approved the ten-scene comparison and required container-only application execution. The branch now builds all dependencies in Docker, uses an official pinned Ollama image rather than host binary/library mounts, isolates speech backends, retires the host installer and adds a bounded typed scene compiler alongside raw SVG. Benchmark inference and rendering run in distinct serial phases. Prior caches and failed evidence are retained. Offline container CI passed 25 tests at a04187ae; subsequent changes add further regression coverage. No new workstation benchmark or heavyweight GPU build has been executed by the remote reviewer. Production remains no-go pending local acceptance.

Follow-up CI at c7a68c71 passed 26/26 offline tests and strict MkDocs in Docker (run 48319682155). All six upstream gitlinks and main are unchanged. GPU acceptance remains pending.

## API-first corrective branch

The owner supplied clean remote c462ce4 and approved stopping heavyweight local LLM execution. Added OmniRoute v3.8.55 as the seventh pinned submodule and an independent gateway service with Redis, strict free policy checks, role-specific routes, structured JSON validation and a CPU-only default media path. Original local models, evidence, and six upstream pins are retained. The API adapter and mocked tests are implemented; account onboarding, real free inference, vision review and complete production still require workstation validation.


## Provider check failure follow-up

Remote review of workstation commit 31406f6 found an already documented bridge HTTPS timeout and disabled Docker NAT/firewalling. The pinned gateway is still the latest stable version. Kept all seven upstream pins and added bounded, credential-free egress checks before onboarding and production plus a targeted rootless Docker repair procedure. The shared daemon is not restarted or edited remotely; preserve all account data and verify the local repair. Live credentials remain untested.

## 10 December 2026 — rootless Docker bridge repair

The owner approved the shared daemon restart after the gateway timed out on all seven official provider hosts and the host-network control reached each one. The workstation backup retains the original service unit and drop-in. Removing the explicit `--iptables=false` startup flag restored bridge masquerading and HTTPS to all seven hosts on OmniRoute v3.8.55. The gateway still has zero stored provider connections and the strict studio allowlist remains closed. See the [verification results](verification.md#provider-transport-repair-on-10-december-2026).

## One-file headless onboarding

The remote follow-up to 8e02448 consolidates the seven initial provider credentials in .env, stages them only through the trusted operator, and adds a guarded native Groq import/allowlist workflow plus fresh quota sampling. The dated provider research explains the limitations of OmniRoute 3.8.55 and the remaining account-specific verification. Existing local credentials, volumes, native connections and the direct OpenRouter backend are preserved. No new workstation inference was performed by the remote implementation.
