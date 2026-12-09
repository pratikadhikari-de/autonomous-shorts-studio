# Autonomous Shorts Studio

A local, code-rendered 2D production pipeline. Docker is the supported runtime and build environment; no host Python, Node.js, Bun, Ollama or FFmpeg installation is required. All six upstream repositories remain pinned as Git submodules. Publishing is disabled.

```bash
git submodule update --init --recursive
bash docker/bootstrap.sh
bash docker/acquire.sh qwen3:8b qwen3.8:27b qwen3-coder:30b
bash docker/benchmark-scenes.sh
```

If you already have model weights, see the [Docker migration and operator guide](docs/docker-gpu.md) before downloading duplicates. Build again after source changes; production containers use the code baked into their images. See [model evaluation](docs/model-evaluation.md) and [verification](docs/verification.md).

The new container-only GPU build and the model benchmark must still be executed on the target workstation. Offline CI does not establish autonomous video quality.
