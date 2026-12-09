FROM node:24.21.0-bookworm-slim AS node

FROM python:3.12.16-slim-bookworm AS renderer
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STUDIO_TOOLS_PYTHON=/usr/local/bin/python \
    HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium \
    PLAYWRIGHT_CHROME=/usr/bin/chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium ffmpeg fonts-dejavu-core procps util-linux \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY requirements-verify.txt /tmp/requirements-verify.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements-verify.txt
WORKDIR /studio

FROM pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime AS speech
ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STUDIO_VENVS=/opt/studio-venvs
COPY third_party/qwen3-tts /build/qwen3-tts
# Qwen's CLI UI is optional here. The studio calls its inference module directly.
RUN python -m pip install --no-cache-dir \
        transformers==4.57.3 accelerate==1.12.0 librosa soundfile sox onnxruntime einops \
    && (python -c 'import torchaudio' || python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cu128 torchaudio==2.8.0+cu128) \
    && python -m pip install --no-cache-dir --no-deps /build/qwen3-tts \
    && mkdir -p /opt/studio-venvs/qwen3/bin \
    && ln -s "$(command -v python)" /opt/studio-venvs/qwen3/bin/python
WORKDIR /studio
