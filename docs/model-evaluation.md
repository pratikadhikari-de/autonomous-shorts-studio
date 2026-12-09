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

## Acceptance experiment

Run ten diverse scene briefs (characters, objects, physical reactions, environments) using each installed eligible candidate, same prompts, context and retry budget. Record schema validity, first-attempt success, rendered visual fidelity, repair rate, wall time, peak RAM/VRAM and confirmed unload. Compare a typed scene contract against raw SVG before changing the production renderer. Separately test vision on known-good and intentionally broken frame sets and use human listening to compare speech. The existing writing benchmark is too narrow to establish optimality.

A role ranking file at output/benchmarks/model-policy.json may be supplied by the operator after measurements. Each role contains rows with model, digest, trials, passed and quality (0–100). The selector accepts a row only when its digest matches the installed model and at least ten trials all passed. This is a trust boundary: the operator must substantiate the scores. No measured ranking is committed.
