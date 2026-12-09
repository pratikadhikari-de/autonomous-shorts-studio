# Model evaluation plan

The local workstation has 62.46 GiB usable RAM and an RTX 4070 Laptop GPU with about 8 GiB VRAM. Quality is preferred to latency, with serial model loading.

| Candidate | Role | Evidence |
| --- | --- | --- |
| Qwen3 8B Q4_K_M | Writing baseline | Local structured joke trials passed; raw SVG trial failed |
| [Qwen3.8 27B](https://ollama.com/library/qwen3.8) | Scene and vision review candidate | Local short writing trials passed with partial offload; scene and vision quality untested |
| [Qwen3-Coder 30B](https://ollama.com/library/qwen3-coder) | SVG or typed scene generation candidate | Installed; 19 GB Q4_K_M, MoE 3.3B active; visual task untested |
| [Qwen3.5 9B](https://ollama.com/library/qwen3.5) | Smaller multimodal challenger | Not benchmarked locally |
| [Gemma 4](https://ollama.com/library/gemma4) E4B | Smaller vision challenger | Not benchmarked locally |
| Qwen3-TTS 1.7B | Expressive voice baseline | Local CUDA inference passed, peak reserved VRAM 4.13 GiB; subjective quality ranking pending |

Model capabilities and sizes are from upstream Ollama listings inspected 9 December 2026. A published coding benchmark is not proof of SVG or comedy quality. No additional weights are automatically downloaded.

The cached Qwen3.8 27B is the first vision reviewer candidate. The Apache-2.0 model card documents image support, which must also be verified on the installed quantized Ollama digest. The cached Qwen3-Coder 30B is an Apache-2.0 code model suitable for the visual contract comparison. [Qwen3.8 model card](https://huggingface.co/Qwen/Qwen3.8-27B) · [Qwen3-Coder model card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct)

Gemma 4 E4B offers a smaller Apache-2.0 alternative if review fails on the cached Qwen. Ministral 3 14B Instruct offers a distinct Apache-2.0 family for comparative writing and review. Qwen4 35B-A3B has an Apache-2.0 multimodal release, with local quantization and runtime compatibility still unverified. Evaluate these only in response to a measured failure or resource constraint on the cached candidates. [Gemma model card](https://huggingface.co/google/gemma-4-E4B-it) · [Ministral model card](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512) · [Qwen4 model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)

## Acceptance experiment

Run ten diverse scene briefs (characters, objects, physical reactions, environments) using each installed eligible candidate, same prompts, context and retry budget. Record schema validity, first-attempt success, rendered visual fidelity, repair rate, wall time, peak RAM/VRAM and confirmed unload. Compare a typed scene contract against raw SVG before changing the production renderer. Separately test vision on known-good and intentionally broken frame sets and use human listening to compare speech. The existing writing benchmark is too narrow to establish optimality.

A role ranking file at output/benchmarks/model-policy.json may be supplied by the operator after measurements. Each role contains rows with model, digest, trials, passed and quality (0–100). The selector accepts a row only when its digest matches the installed model and at least ten trials all passed. This is a trust boundary: the operator must substantiate the scores. No measured ranking is committed.

## Approved Docker benchmark implementation

Run `bash docker/benchmark-scenes.sh` after building images and preparing weights as documented in [Docker production](docker-gpu.md). The default candidates are Qwen3 8B, Qwen3.8 27B and Qwen3-Coder 30B. There are ten fixed briefs, two scene contracts, identical 8,192-token context and 3,200-token output cap, and a three-attempt maximum per trial. Each valid scene is rendered in HyperFrames as a 3-second 1080 × 1920 clip at 12 FPS. HyperFrames passed the same workstation fixture that timed out in Lemo's capture command. FFprobe verifies dimensions and frame count, FFmpeg decodes the clip, and sampled luma checks flag blank or nearly static frames. Lemo's contact-sheet tool assembles the three frame samples. MP4s, prompts and streamed responses, timing and sampled memory are saved under `output/benchmarks/scenes/`.

Review summary.json and fill the human_quality_0_to_100 column in scorecard.csv after viewing the clips. Select a model/contract on first-attempt and total rendered success, semantic fidelity, motion, visual quality and resource usage; only then write the digest-bound role ranking. No score or winner is fabricated. A separate vision-review benchmark remains pending.

## API-first pivot

The owner stopped local LLM testing. The 60-trial local comparison is not a requirement for the next milestone. OmniRoute discovers and routes among eligible free API models using role-aware aliases. Test actual selected models on the same visual briefs, record reported provider/model and successful rendering, and review human visual quality before declaring a winner. Do not treat free access or parameter count as proof of creative quality. See [API-first guide](omniroute.md). Live API comparisons are pending.
