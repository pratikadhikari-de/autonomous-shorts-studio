# Autonomous Shorts Studio

A local production pipeline for procedural 2D comedy Shorts. Ollama develops storyboards, isolated speech workers voice them, and Chrome and FFmpeg render original vector animation. All six upstream repositories are pinned as submodules. Publishing is dry-run.

```bash
export STUDIO_OLLAMA_MODELS=/path/to/ollama/models
STUDIO_QWEN_SIZE=1.7B docker/produce.sh butterfly 45 qwen3:8b
```

Build and prepare the isolated speech and renderer images first. [Docker GPU production](docs/docker-gpu.md)


See the [installation and operator guide](docs/setup.md), [architecture](docs/architecture.md), and [verification matrix](docs/verification.md). The host profile assumes an installed local Ollama tag and uses workspace storage for model and build caches.
