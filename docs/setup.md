# Getting started

The host installer has been retired. Use the [Docker-only operator guide](docker-gpu.md). The earlier host measurements in [hardware](hardware.md) and the [development log](development-log.md) are historical evidence, not setup instructions.

## Prerequisites

Linux, Git, Bash and basic system utilities, Docker Engine with Compose (including include and CDI support), and a working NVIDIA driver/container GPU setup. Keep Docker storage and model caches on disks with adequate free space. Do not delete the previous host model cache or environments during migration.

```bash
bash docker/bootstrap.sh
bash docker/acquire.sh qwen3:8b qwen3.8:27b qwen3-coder:30b
bash docker/benchmark-scenes.sh
```

All Python commands below run inside Docker:

```bash
docker compose run --rm -T tools
docker compose run --rm -T tools python studio.py demo --prepare-only
docker compose run --rm -T tools python -m mkdocs build --strict -d /studio/output/site
docker compose up -d docs
```

Open http://localhost:8000 for MkDocs. Stop it with `docker compose stop docs`. Rebuild the tools image to see documentation changes.

Only the documentation port is published. Stop production wrappers with Ctrl+C; their cleanup stops their own Compose project. Never use `docker system prune` or remove existing model caches without reviewing the impact.

## Status

The workstation has built the Docker tools, renderer and Qwen speech images. Hardware access and model quality have separate checks in the [verification matrix](verification.md).
