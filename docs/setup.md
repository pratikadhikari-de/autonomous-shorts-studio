# Host setup reference

Use the [Docker GPU workflow](docker-gpu.md) for current production. This page preserves the host baseline and operator reference.

## Host setup

Use Linux with Python 3.11 or 3.12, uv, Node 22.19 or newer, npm, FFmpeg and FFprobe, Chrome or Chromium, and a local Ollama server. Bun is installed in the workspace by setup when needed for HyperFrames. Model and package acquisition uses the network. The production commands use the local runtime and cached weights.

```bash
git submodule update --init --recursive
python hardware.py --report --output output/hardware-capabilities.json
python setup.py
python setup.py --apply
```

Setup defaults to the CPU Kokoro worker and a HyperFrames build from the pinned source. `--renderer lemo` selects Lemo tooling and skips the HyperFrames build. `--pull-model qwen3:8b` explicitly requests an Ollama pull. Optional voices can be installed into isolated environments using `python setup.py --apply --voice qwen3` or `--voice chatterbox`.

Use an existing local Whisper checkpoint for speech verification. For example, set `WHISPER_MODEL` to the cached Faster Whisper Small snapshot containing `model.bin` and `tokenizer.json`. Kokoro weights are cached under `.cache/huggingface` by default.

## Operator commands

```bash
python studio.py health
python studio.py demo --prepare-only
python studio.py demo
python studio.py generate --model qwen3:8b --style all
python studio.py generate --style objects --stage story
python studio.py resume path/to/selected.json --stage speech
python studio.py resume path/to/selected.json --stage compile
python studio.py resume path/to/selected.json
python studio.py resume output/EPISODE/story.json --stage verify
python studio.py loop --model qwen3:8b --style dialogue --interval 86400
```

Stop the loop or an active production run with Ctrl+C. The studio releases its production lock and signals local subprocess groups during interruption. Use the same board with `resume` to recover an episode. `--speech auto` uses installed, eligible candidates and records each failure that preceded the selected voice. An explicit `--model` selects an already installed Ollama tag. The default CPU profile uses Qwen3 8B.

Each episode has the source board, mixed audio, captioned MP4 and verification artifacts. The dry-run manifest records the video hash. See [verification](verification.md) for completed and pending checks.

## Tests and documentation

```bash
python -m unittest discover -s tests -v
.venvs/tools/bin/python -m mkdocs build --strict
.venvs/tools/bin/python -m mkdocs serve -a 127.0.0.1:8000
```

## Docker

The host profile is the verified installation path. A later deployment can run the orchestrator and CPU verifier with a memory limit while reusing the host Ollama cache. Each speech backend requires its own Python environment or image. Docker GPU passthrough depends on repairing the host NVIDIA runtime and validating an NVIDIA container device mapping. Keep generated output and caches on the workspace SSD.

The separate verifier service runs the unit suite offline using the cached Python image. It has a 2 CPU quota, 512 MiB memory limit and read-only source mounts.

```bash
python setup.py
docker image inspect python:3.12.16-slim-bookworm
docker compose config -q
docker compose run --rm verifier
docker compose down
```
